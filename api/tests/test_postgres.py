"""Run with PostgreSQL binaries on PATH. No network or Neon credentials required."""

import asyncio
import os
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory

import psycopg
import pytest
from data.load_neon import READER, install, verify

from check_mcp import check


@pytest.mark.skipif(
    not shutil.which("initdb"), reason="PostgreSQL binaries unavailable"
)
def test_retail_reader(monkeypatch):
    with TemporaryDirectory(dir="/tmp") as tmp:
        cluster = f"{tmp}/pg"
        subprocess.run(
            [
                "initdb",
                "-D",
                cluster,
                "-U",
                "postgres",
                "--auth-local=scram-sha-256",
                "--auth-host=reject",
                "--pwfile=/dev/stdin",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            input=(admin_pw := secrets.token_hex(24)) + "\n",
            text=True,
            check=True,
        )
        ctl = ["pg_ctl", "-D", cluster]
        subprocess.run(
            [*ctl, "-l", f"{tmp}/pg.log", "-o", f"-k {tmp} -h ''", "start"], check=True
        )
        try:
            password = secrets.token_hex(24)
            with psycopg.connect(
                host=tmp, dbname="postgres", user="postgres", password=admin_pw
            ) as admin:
                expected = install(admin, password)
                with pytest.raises(ValueError, match="not empty"):
                    install(admin, password)
            with psycopg.connect(
                host=tmp, dbname="postgres", user=READER, password=password
            ) as reader:
                verify(reader, expected)
                assert expected["orders"] == 50000
            with psycopg.connect(
                host=tmp,
                dbname="postgres",
                user="postgres",
                password=admin_pw,
                autocommit=True,
            ) as admin:
                from app.sql_guard import execute_sql

                monkeypatch.setenv(
                    "RETAIL_READER_DATABASE_URL",
                    f"host={tmp} dbname=postgres user={READER} password={password}",
                )
                with psycopg.connect(
                    host=tmp, dbname="postgres", user=READER, password=password
                ) as reader:
                    check_benchmark(reader)
                from regression import check_rules

                with monkeypatch.context() as offline:
                    for key in ("GROQ_MODEL", "GROQ_API_KEY", "GEMINI_API_KEY"):
                        offline.delenv(key, raising=False)
                    check_rules()
                from app.memory import EXAMPLES
                from task291 import cases
                from task292 import CASES

                for _, sql in CASES.values():
                    check_rows = execute_sql(sql)
                    assert 0 < len(check_rows) < 500 and all(
                        None not in r.values() for r in check_rows
                    )

                for sql in [item[1] for item in EXAMPLES.values()] + [
                    item[2] for item in cases()
                ]:
                    rows = execute_sql(sql)
                    assert len(rows) == 1 and next(iter(rows[0].values())) is not None

                from app.agent import ask

                monkeypatch.delenv("GROQ_API_KEY", raising=False)
                run = ask("How many stores are there?")
                assert run.status == "ok" and run.rows == [
                    {"store_count": expected["stores"]}
                ]
                assert run.model is None and run.tokens == 0
                assert (
                    asyncio.run(
                        asyncio.wait_for(
                            check(os.environ["RETAIL_READER_DATABASE_URL"]), 45
                        )
                    )
                    == expected["orders"]
                )
                from ask_mcp import DEMO
                from ask_mcp import run as run_demo

                assert (
                    asyncio.run(
                        asyncio.wait_for(
                            run_demo(
                                os.environ["RETAIL_READER_DATABASE_URL"], DEMO, False
                            ),
                            45,
                        )
                    )
                    == 0
                )
                from task24 import demo

                assert (
                    asyncio.run(
                        asyncio.wait_for(
                            demo(os.environ["RETAIL_READER_DATABASE_URL"]), 45
                        )
                    )
                    == 0
                )
                from task24b import main as parallel_demo

                assert (
                    asyncio.run(
                        parallel_demo(
                            os.environ["RETAIL_READER_DATABASE_URL"], None, None
                        )
                    )
                    == 0
                )
                # A deterministic wait in the disposable cluster exercises server cancellation.
                with admin.transaction():
                    admin.execute("LOCK TABLE public.orders IN ACCESS EXCLUSIVE MODE")
                    with pytest.raises(TimeoutError):
                        execute_sql("SELECT count(*) AS n FROM orders")
                assert execute_sql("SELECT count(*) AS n FROM orders") == [{"n": 50000}]
                check_missing_returns(admin)
                check_diagnostics(admin, tmp, monkeypatch)
        finally:
            subprocess.run([*ctl, "stop"], check=True)


def check_diagnostics(admin, tmp, monkeypatch):
    from pathlib import Path
    from unittest.mock import Mock

    import httpx
    from fastapi.testclient import TestClient

    from app import diagnostics, llm, main

    admin.execute((Path(__file__).parents[1] / "migrations/009.sql").read_text())
    admin.execute((Path(__file__).parents[1] / "migrations/011.sql").read_text())
    admin.execute((Path(__file__).parents[1] / "migrations/029.sql").read_text())
    pw = secrets.token_hex(24)
    admin.execute(f"ALTER ROLE app_writer PASSWORD '{pw}'")
    monkeypatch.setenv(
        "APP_DATABASE_URL", f"host={tmp} dbname=postgres user=app_writer password={pw}"
    )
    reader_url = os.environ["RETAIL_READER_DATABASE_URL"]
    monkeypatch.delenv("RETAIL_READER_DATABASE_URL", raising=False)
    monkeypatch.setenv("GROQ_MODEL", "fixture")
    monkeypatch.setenv("GROQ_API_KEY", "fixture")
    monkeypatch.setattr(llm.time, "sleep", Mock())
    monkeypatch.setattr(
        llm.httpx,
        "post",
        Mock(
            return_value=httpx.Response(
                429, request=httpx.Request("POST", "https://example.org")
            )
        ),
    )
    assert diagnostics.check_writer() == "ok"
    assert not admin.execute("SELECT 1 FROM app.runs").fetchone()
    main._clients.clear()
    client = TestClient(main.app)

    def post(question):
        res = client.post("/ask", json={"question": question})
        assert res.headers["X-Run-Storage"] == "stored"
        return res.json()["run_id"]

    first = post("How many stores opened in 2025?")
    second = post("What were sales by region last month?")
    third = post("Delete orders gsk_hidden")
    main._runs.clear()
    path = "/runs/" + first
    assert set(client.get(path).json()) == {
        "run_id",
        "status",
        "model",
        "tokens",
        "latency_ms",
    }
    other = TestClient(main.app)
    assert other.get("/control-room").json() == []
    other.post("/ask", json={"question": "Sales?"})
    assert other.get(path).status_code == 404
    payload = {
        "run_id": first,
        "helpful": False,
        "category": "numbers",
        "comment": "Check totals",
    }
    assert other.post("/feedback", json=payload).status_code == 404
    for extra in [
        {"comment": "gsk_private"},
        {"category": None},
        {"decision": "confirmed"},
        {"comment": "x" * 401},
    ]:
        assert client.post("/feedback", json=payload | extra).status_code == 422
    assert client.post("/feedback", json=payload).json() == {"saved": True}
    assert client.post("/feedback", json=payload).status_code == 404
    assert admin.execute(
        "SELECT category,comment FROM app.feedback_queue"
    ).fetchone() == ("numbers", "Check totals")
    admin.execute(
        "UPDATE app.reviews SET decision='corrected',correction='Use completed orders',decided_at=now() WHERE run_id=%s",
        (first,),
    )
    assert not admin.execute("SELECT 1 FROM app.feedback_queue").fetchone()
    assert (
        client.post("/feedback", json={"run_id": second, "helpful": True}).status_code
        == 200
    )
    listing = client.get("/control-room")
    assert "no-store" in listing.headers["cache-control"]
    runs = listing.json()
    assert [r["run_id"] for r in runs] == [third, second, first]
    assert runs[0]["question"] == "[redacted]"
    assert "sql_text" not in runs[1] and "browser_hash" not in runs[1]
    assert runs[1]["steps"][-1]["outcome"] == "database_unavailable"
    assert runs[2]["retries"] == 2 and runs[2]["steps"][0]["stage"] == "route"
    assert len(other.get("/control-room?run_id=" + first).json()) == 1
    assert other.get("/control-room").json()[0]["question"] == "Sales?"
    assert admin.execute(
        "SELECT error_code,retries FROM app.runs WHERE run_id=%s", (first,)
    ).fetchone() == ("provider_http_429", 2)
    assert admin.execute(
        "SELECT error_code FROM app.runs WHERE run_id=%s", (second,)
    ).fetchone() == ("database_unavailable",)
    assert admin.execute(
        "SELECT question FROM app.runs WHERE run_id=%s", (third,)
    ).fetchone() == ("[redacted]",)
    assert (
        admin.execute(
            "SELECT count(*) FROM app.steps WHERE run_id=%s", (first,)
        ).fetchone()[0]
        >= 3
    )
    admin.execute(
        "UPDATE app.runs SET created_at=now()-interval '31 days' WHERE run_id=%s",
        (first,),
    )
    assert len(client.get("/control-room").json()) == 2
    post("Sales?")
    assert client.get(path).status_code == 404
    assert not admin.execute(
        "SELECT 1 FROM app.steps WHERE run_id=%s", (first,)
    ).fetchone()
    assert not admin.execute(
        "SELECT 1 FROM app.reviews WHERE run_id=%s", (first,)
    ).fetchone()
    # The owner switch activates only a curated example. Real reader, writer
    # and trace storage, with no external model calls or review content.
    from app import memory
    from task292 import CASES

    monkeypatch.setenv("RETAIL_READER_DATABASE_URL", reader_url)
    monkeypatch.setenv("ROUTER_FAST_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("ROUTER_STRONG_MODEL", "strong")
    monkeypatch.setenv("ROUTER_MEMORY", "return_delay_v1")
    question, reference = CASES["d3"]
    seen = []

    def respond(client, provider, model, key, system, prompt, **kwargs):
        seen.append(system)
        sql = memory.EXAMPLES["return_delay"][1].replace(">6", ">13")
        return llm.Plan(status="answerable", sql=sql), {"http": 200, "tokens": 111}

    monkeypatch.setattr(llm, "request_plan", respond)
    response = client.post("/ask", json={"question": question}).json()
    assert response["status"] == "ok"
    assert response["rows"] == [{"records": admin.execute(reference).fetchone()[0]}]
    assert memory.guidance("return_delay") in seen[0]
    assert "Check totals" not in seen[0]
    current = client.get("/control-room").json()[0]
    assert current["run_id"] == response["run_id"]
    assert "Return delay example" in [s["stage"] for s in current["steps"]]
    assert all(
        item["run_id"] != response["run_id"]
        for item in other.get("/control-room").json()
    )
    admin.execute("SET ROLE app_writer")
    for statement in [
        "SELECT question FROM app.runs",
        "SELECT * FROM app.feedback_queue",
        "UPDATE app.reviews SET decision='confirmed'",
        "DELETE FROM public.orders WHERE false",
        "SELECT * FROM app.steps",
    ]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            admin.execute(statement)
    admin.execute("RESET ROLE")
    admin.execute("SET ROLE retail_reader")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        admin.execute("SELECT * FROM app.recent_runs('absent')")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        admin.execute("SELECT * FROM app.runs")


def check_benchmark(reader):
    """Compare all rows with Neon and replay approved SQL as the isolated reader."""
    import json
    from datetime import date
    from decimal import Decimal
    from pathlib import Path

    from data.load_neon import TABLES

    import review_pack
    from app.sql_guard import execute_sql

    baseline = json.loads(
        (Path(__file__).parents[2] / "data/benchmark-fingerprints.json").read_text()
    )
    assert set(baseline) == set(TABLES)
    reader.execute("SET LOCAL datestyle='ISO, YMD'")
    for table in TABLES:
        key = table.removesuffix("s") + "_id"
        digest = reader.execute(
            f"""SELECT encode(sha256(convert_to(
            string_agg(row_to_json(t)::text, E'\\n' ORDER BY {key}), 'UTF8')), 'hex')
            FROM public.{table} t"""
        ).fetchone()[0]
        assert digest == baseline[table], table

    def canonical(rows, ordered):
        # Review JSON stores exact money as strings. Preserve column and row multiplicity.
        values = [
            tuple(str(v) if isinstance(v, (Decimal, date)) else v for v in row.values())
            for row in rows
        ]
        return values if ordered else sorted(values, key=repr)

    checked = 0
    for pack in review_pack.build().values():
        for case in json.loads(pack)["cases"]:
            if case["gold_sql"]:
                rows = execute_sql(case["gold_sql"])
                ordered = case["order_matters"]
                assert canonical(rows, ordered) == canonical(
                    case["expected"], ordered
                ), case["id"]
                checked += 1
    print(f"Matched {len(TABLES)} Neon tables and {checked} reference results")
    assert checked == 26
    # The public checkout has no access to the private owner review material.
    import candidate_pack

    if candidate_pack.SOURCE.is_file():
        packs = candidate_pack.build()
        assert review_pack.manifest(packs) == json.loads(
            candidate_pack.DIGESTS.read_text()
        )
        print("Reproduced both private expansion packs")


def check_missing_returns(admin):
    from app.replay_policy import semantic_hint
    from app.sql_guard import execute_sql, validate_sql

    # The disposable cluster now has one sale with no matching returns.
    admin.execute("""
        INSERT INTO order_items VALUES (900001, 1, 1, 7, 12.00)
    """)
    sql = """SELECT {} AS kept FROM order_items i
        LEFT JOIN returns r ON i.order_item_id=r.order_item_id
        WHERE i.order_item_id=900001"""
    wrong = sql.format("COALESCE(SUM(i.quantity)-SUM(r.quantity),0)")
    right = sql.format("SUM(i.quantity)-COALESCE(SUM(r.quantity),0)")
    assert execute_sql(wrong) == [{"kept": 0}]
    assert execute_sql(right) == [{"kept": 7}]
    assert semantic_hint(validate_sql(wrong))
    assert not semantic_hint(validate_sql(right))
