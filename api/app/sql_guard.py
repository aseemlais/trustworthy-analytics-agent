"""Validate and execute model-generated retail queries on PostgreSQL."""

import os

import psycopg
from psycopg.rows import dict_row
from sqlglot import ErrorLevel, exp, parse
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope

MAX_ROWS = 500
COLUMNS = {
    "regions": "region_id name",
    "stores": "store_id region_id name city opened_on",
    "customers": "customer_id city segment signup_date",
    "products": "product_id name category list_price unit_cost",
    "promotions": "promotion_id name discount_pct start_date end_date",
    "orders": "order_id customer_id store_id order_date status promotion_id",
    "order_items": "order_item_id order_id product_id quantity unit_price",
    "returns": "return_id order_item_id return_date quantity reason",
}
SCHEMA = {
    table: dict.fromkeys(names.split(), "UNKNOWN") for table, names in COLUMNS.items()
}

# Allow known syntax throughout the tree, including inside CTEs and subqueries.
ALLOWED = frozenset(
    [
        "select",
        "from",
        "table",
        "tablealias",
        "identifier",
        "column",
        "alias",
        "star",
        "literal",
        "null",
        "boolean",
        "where",
        "join",
        "with",
        "cte",
        "subquery",
        "group",
        "having",
        "order",
        "ordered",
        "limit",
        "offset",
        "distinct",
        "and",
        "or",
        "not",
        "eq",
        "neq",
        "gt",
        "gte",
        "lt",
        "lte",
        "is",
        "in",
        "between",
        "like",
        "ilike",
        "exists",
        "paren",
        "add",
        "sub",
        "mul",
        "div",
        "mod",
        "neg",
        "case",
        "if",
        "coalesce",
        "nullif",
        "cast",
        "datatype",
        "var",
        "count",
        "sum",
        "avg",
        "min",
        "max",
        "round",
        "abs",
        "lower",
        "upper",
        "length",
        "timestamptrunc",
        "extract",
        "filter",
        "window",
        "rownumber",
        "rank",
        "denserank",
        "lag",
        "lead",
    ]
)


class UnsafeQuery(ValueError):
    """The query falls outside the supported retail SQL subset."""


def _check_tree(query: exp.Select) -> None:
    joins = 0
    for index, node in enumerate(query.walk()):
        if index >= 1200 or node.depth > 64:
            raise UnsafeQuery("Query complexity limit exceeded")
        if isinstance(node, exp.Join):
            joins += 1
            condition = node.args.get("on")
            if (
                joins > 12
                or node.kind == "CROSS"
                or not (
                    node.args.get("using") or (condition and condition.find(exp.Column))
                )
            ):
                raise UnsafeQuery("Use bounded, conditional joins")
        if node.key not in ALLOWED:
            raise UnsafeQuery(f"Unsupported SQL operation: {node.key}")
        # PostgreSQL truncates longer identifiers, potentially merging aliases.
        if isinstance(node, exp.Identifier) and len(node.name.encode()) > 63:
            raise UnsafeQuery("Identifier exceeds PostgreSQL's 63-byte limit")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise UnsafeQuery("Recursive queries are disabled")
        if isinstance(node, exp.Table) and (
            not isinstance(node.this, exp.Identifier)
            or node.catalog
            or node.db.lower() not in {"", "public"}
        ):
            raise UnsafeQuery("Only public retail tables are allowed")
        if isinstance(node, exp.Var) and node.name.upper() not in {
            "YEAR",
            "QUARTER",
            "MONTH",
            "WEEK",
            "DAY",
            "DOW",
            "ISODOW",
            "DOY",
        }:
            raise UnsafeQuery("Unsupported date part")
        if isinstance(node, exp.DataType) and node.this.value not in {
            "DATE",
            "TIMESTAMP",
            "INT",
            "BIGINT",
            "DECIMAL",
            "DOUBLE",
            "TEXT",
            "VARCHAR",
        }:
            raise UnsafeQuery("Unsupported cast")
        if isinstance(node, (exp.Limit, exp.Offset)) and not (
            isinstance(node.expression, exp.Literal)
            and node.expression.is_int
            and len(node.expression.this) <= 18
        ):
            raise UnsafeQuery("Expected an integer row bound")


def validate_sql(sql: str, *, require_retail: bool = False) -> str:
    """Return the only SQL text that may be passed to the reader connection."""
    if not isinstance(sql, str) or len(sql) > 16000 or "\x00" in sql:
        raise UnsafeQuery("Invalid SQL input")
    try:
        statements = parse(sql, read="postgres")
        if len(statements) != 1 or not isinstance(statements[0], exp.Select):
            raise UnsafeQuery("Expected one SELECT")
        query = statements[0]
        _check_tree(query)
        qualify(query, dialect="postgres", schema=SCHEMA)
        _check_tree(query)
        # dict_row would silently overwrite duplicate output names.
        if len(set(query.named_selects)) != len(query.expressions):
            raise UnsafeQuery("Use distinct output aliases")
        reads_retail = False
        for scope in traverse_scope(query):
            # A CTE or derived table resolves to a Scope, not a physical table.
            for _, source in scope.selected_sources.values():
                if isinstance(source, exp.Table):
                    if source.name not in SCHEMA:
                        raise UnsafeQuery("Unknown retail table")
                    reads_retail = True
                    source.set("db", exp.to_identifier("public", quoted=True))
        if require_retail and not reads_retail:
            raise UnsafeQuery("A retail answer must read a retail table")
        limit = query.args.get("limit")
        if limit is None or int(limit.expression.this) > MAX_ROWS:
            query.limit(MAX_ROWS, copy=False)
        return query.sql(
            dialect="postgres", comments=False, unsupported_level=ErrorLevel.RAISE
        )
    except (SqlglotError, RecursionError, OverflowError) as exc:
        raise UnsafeQuery("Invalid SQL or unknown column") from exc


def execute_sql(sql: str) -> list[dict]:
    """Use a fresh reader session. Never fall back to owner credentials."""
    guarded = validate_sql(sql)
    url = os.environ["RETAIL_READER_DATABASE_URL"].strip()
    if url.startswith("RETAIL_READER_DATABASE_URL="):
        url = url.split("=", 1)[1].strip()
    if url[:1] in ('"', "'") and url.endswith(url[0]):
        url = url[1:-1].strip()
    if not url:
        raise KeyError("RETAIL_READER_DATABASE_URL")
    with psycopg.connect(
        url,
        connect_timeout=8,
        row_factory=dict_row,
    ) as conn:
        conn.read_only = True
        conn.execute("SET LOCAL statement_timeout = '5s'")
        conn.execute("SET LOCAL search_path = pg_catalog")
        if (
            conn.execute("SELECT current_user AS role").fetchone()["role"]
            != "retail_reader"
        ):
            raise PermissionError("Expected the retail_reader database role")
        try:
            return conn.execute(guarded, prepare=True).fetchall()
        except psycopg.errors.QueryCanceled as exc:
            raise TimeoutError("Retail query canceled (5 second limit)") from exc
