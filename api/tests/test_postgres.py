"""Run with PostgreSQL binaries on PATH. No network or Neon credentials required."""

import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory

import psycopg
import pytest
from data.load_neon import READER, install, verify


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
    pw = secrets.token_hex(24)
    admin.execute(f"ALTER ROLE app_writer PASSWORD '{pw}'")
    monkeypatch.setenv(
        "APP_DATABASE_URL", f"host={tmp} dbname=postgres user=app_writer password={pw}"
    )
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

    first = post("How many stores are there?")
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
    other.post("/ask", json={"question": "Sales?"})
    assert other.get(path).status_code == 404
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
    post("Sales?")
    assert client.get(path).status_code == 404
    assert not admin.execute(
        "SELECT 1 FROM app.steps WHERE run_id=%s", (first,)
    ).fetchone()
    admin.execute("SET ROLE app_writer")
    for statement in [
        "SELECT question FROM app.runs",
        "DELETE FROM public.orders WHERE false",
        "SELECT * FROM app.steps",
    ]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            admin.execute(statement)
    admin.execute("RESET ROLE")
    admin.execute("SET ROLE retail_reader")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        admin.execute("SELECT * FROM app.runs")
