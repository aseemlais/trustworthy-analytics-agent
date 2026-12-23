"""Offline development checks. Run from api with PYTHONPATH=.. and PostgreSQL on PATH."""

import argparse
import json
import os
import secrets
import subprocess
from collections import Counter
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

import evaluate
from app import agent, sql_guard
from app.metrics import metric_sql

DIMENSIONS = """
INSERT INTO regions VALUES (1,'South'),(2,'North');
INSERT INTO stores VALUES (1,1,'A','Pune','2024-01-01'),(2,2,'B','Agra','2024-01-01');
INSERT INTO customers VALUES (1,'Delhi',NULL,'2024-01-01'),(2,'Mumbai','Business','2024-01-01');
INSERT INTO products SELECT n,'Item '||n,'Home',20,4 FROM generate_series(1,6) n;
INSERT INTO promotions SELECT n,'Offer '||n,10,'2025-01-01','2026-11-30' FROM generate_series(1,4) n;
"""
FIXTURES = {
    "empty": "",
    "no_returns": """
INSERT INTO orders VALUES (1,1,1,'2026-04-01','completed',NULL);
INSERT INTO order_items VALUES (1,1,1,7,12);
""",
    "split_returns": """
INSERT INTO orders VALUES (1,1,1,'2026-11-01','completed',NULL);
INSERT INTO order_items VALUES (1,1,1,4,10),(2,1,1,4,10);
INSERT INTO returns VALUES (1,1,'2026-11-15',1,'Fit'),(2,1,'2026-11-16',1,'Fit');
""",
    "boundaries": """
INSERT INTO orders SELECT n,1,1,d,'completed',NULL FROM unnest(ARRAY[
'2025-01-01','2025-09-30','2025-10-01','2025-10-31','2025-11-01','2025-11-30',
'2025-12-01','2025-12-31','2026-01-01','2026-03-31','2026-04-01','2026-06-30',
'2026-07-01','2026-10-31','2026-11-01','2026-11-30']::date[]) WITH ORDINALITY t(d,n);
INSERT INTO order_items SELECT order_id,order_id,1,order_id,10 FROM orders;
INSERT INTO returns VALUES (1,8,'2026-01-01',1,'Fit');
""",
    "ties": """
INSERT INTO orders SELECT n,2,2,DATE '2026-11-01'+n,'completed',5-n FROM generate_series(1,4) n;
INSERT INTO orders VALUES (5,1,1,'2026-11-10','completed',NULL),(6,1,1,'2026-11-11','completed',NULL);
INSERT INTO order_items SELECT order_id,order_id,1,1,10 FROM orders;
""",
    "zero_sales": """
INSERT INTO orders VALUES (1,1,1,'2026-11-01','cancelled',NULL),(2,2,2,'2026-11-02','pending',NULL),
(3,2,2,'2026-11-30','completed',NULL);
INSERT INTO order_items VALUES (1,1,1,2,10),(2,2,1,2,10),(3,3,1,1,10);
INSERT INTO returns VALUES (1,3,'2026-11-30',1,'Fit');
""",
}


@contextmanager
def cluster():
    # No admin URL argument. Only initialize our own socket-only cluster.
    with TemporaryDirectory(dir="/tmp") as tmp:
        data = f"{tmp}/pg"
        password = secrets.token_hex(24)
        subprocess.run(
            [
                "initdb",
                "-D",
                data,
                "-U",
                "postgres",
                "--auth-local=scram-sha-256",
                "--auth-host=reject",
                "--pwfile=/dev/stdin",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            input=password + "\n",
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        ctl = ["pg_ctl", "-D", data]
        subprocess.run(
            [*ctl, "-l", f"{tmp}/log", "-o", f"-k {tmp} -h ''", "start"], check=True
        )
        try:
            yield {
                "host": tmp,
                "user": "postgres",
                "password": password,
                "dbname": "postgres",
            }
        finally:
            subprocess.run([*ctl, "stop"], check=True)


def presentation(run):
    """Independently check the summary cells and chart binding against returned data."""
    if not run.rows:
        return (
            run.answer == "No matching rows."
            and not run.columns
            and run.chart_spec is None
        )
    keys = list(run.rows[0])
    if run.columns != keys or any(list(row) != keys for row in run.rows):
        return False
    lines = [
        ", ".join(
            k.replace("_", " ") + " = " + ("unavailable" if v is None else str(v))
            for k, v in row.items()
        )
        for row in run.rows[:5]
    ]
    if len(run.rows) > 5:
        lines.append("See the result table for additional rows.")
    if run.assumptions:
        lines.append(" ".join(run.assumptions))
    chart = None
    if (
        len(keys) == 2
        and len(run.rows) > 1
        and all(type(row[keys[1]]) in (int, float, Decimal) for row in run.rows)
    ):
        chart = {"type": "bar", "x": keys[0], "y": keys[1]}
    return run.answer == "\n".join(lines) and run.chart_spec == chart


def execute(query):
    try:
        sql_guard.validate_sql(query, require_retail=True)
        rows = sql_guard.execute_sql(query)
        if len(rows) >= sql_guard.MAX_ROWS:
            return None, "row_cap"
        return rows, None
    except (
        sql_guard.UnsafeQuery,
        psycopg.ProgrammingError,
        psycopg.DataError,
        TimeoutError,
    ) as exc:
        return None, type(exc).__name__


def check(case, candidates):
    gold, error = execute(case["gold_sql"])
    result = {"reference": error or "executed"}
    for label, query in candidates.items():
        rows, failure = execute(query)
        if failure:
            result[label] = failure
            continue
        run = agent.Run(status="ok", rows=rows, sql=query)
        agent.summarize(run)
        result[label + "_display"] = (
            "consistent" if presentation(run) else "inconsistent"
        )
        result[label] = (
            "unscored"
            if error
            else ("match" if evaluate.score(case, run, gold) else "mismatch")
        )
    return result


def development(cases, inputs):
    selected = {
        c["id"]: c for c in cases if c["split"] == "dev" and c["type"] == "answerable"
    }
    for label, queries in inputs.items():
        if label not in {"saved", "manual"} or not queries.keys() <= selected.keys():
            raise ValueError("Expected only development SQL candidates")
    return selected


def fixture_url(admin, owner, name, password):
    db = "postgres"
    if name != "original":
        db = "fixture_" + name
        owner.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
        with psycopg.connect(**(admin | {"dbname": db})) as conn:
            conn.execute(
                (Path(__file__).resolve().parents[1] / "data/schema.sql").read_text()
            )
            conn.execute(DIMENSIONS + FIXTURES[name])
            conn.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO retail_reader")
    return make_conninfo(
        host=admin["host"], dbname=db, user="retail_reader", password=password
    )


def replay_pair(cases, saved):
    """Keep the original alongside its revised plan for an offline comparison."""
    from app.reliability import repair_arithmetic

    selected = development(cases, {"saved": saved})
    revised = {}
    for i, query in saved.items():
        sql_guard.validate_sql(query, require_retail=True)
        revised[i] = metric_sql(selected[i]["question"]) or repair_arithmetic(query)
    return {"saved": saved, "manual": revised}


def run(inputs):
    from data.load_neon import install

    cases = development(evaluate.approved_cases(), inputs)
    sources = {
        **inputs,
        "local": {i: q for i, c in cases.items() if (q := metric_sql(c["question"]))},
    }
    report = {}
    with cluster() as admin:
        password = secrets.token_hex(24)
        with psycopg.connect(**admin, autocommit=True) as owner:
            install(owner, password)
            for name in ["original", *FIXTURES]:
                url = fixture_url(admin, owner, name, password)
                with patch.dict(os.environ, {"RETAIL_READER_DATABASE_URL": url}):
                    results = {
                        i: check(
                            c,
                            {
                                label: queries[i]
                                for label, queries in sources.items()
                                if i in queries
                            },
                        )
                        for i, c in cases.items()
                    }
                report[name] = results
                print(
                    name,
                    {
                        k: dict(Counter(r[k] for r in results.values() if k in r))
                        for k in ["reference", *sources]
                    },
                    flush=True,
                )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument(
        "--replay-model",
        help="Compare original and revised SQL for a model in a private development export",
    )
    args = parser.parse_args()
    inputs = (
        json.loads(args.candidates.read_text(encoding="utf8"))
        if args.candidates
        else {}
    )
    if args.replay_model:
        if not inputs.get(args.replay_model):
            parser.error("Expected a model with saved development queries")
        inputs = replay_pair(evaluate.approved_cases(), inputs[args.replay_model])
    data = run(inputs)
    args.output.write_text(json.dumps(data, indent=2))
