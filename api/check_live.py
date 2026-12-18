"""Opt-in live integration check for the original Task 4 dataset."""

import os
from getpass import getpass
from urllib.parse import parse_qs, urlsplit

import psycopg
from fastapi.testclient import TestClient

from app import llm
from app.main import app
from app.sql_guard import execute_sql

QUESTIONS = {
    "How many stores are there?": 40,
    "How many customers have a NULL segment?": 400,
    "How many orders have status cancelled?": 5055,
    "How many distinct product categories exist?": 5,
    "How many promotions are recorded?": 30,
}


def main():
    url = (
        os.getenv("RETAIL_READER_DATABASE_URL")
        or getpass("Neon reader URL (hidden): ").strip()
    )
    parts = urlsplit(url)
    if (
        parts.scheme not in {"postgres", "postgresql"}
        or parts.username != "retail_reader"
        or parts.path != "/neondb"
        or not (parts.hostname or "").endswith(".neon.tech")
        or parse_qs(parts.query).get("sslmode") not in (["require"], ["verify-full"])
    ):
        raise SystemExit("Use the Neon retail_reader URL for neondb with TLS enabled.")
    os.environ["RETAIL_READER_DATABASE_URL"] = url
    try:
        rows = execute_sql("SELECT count(*) AS total FROM orders")
    except (psycopg.Error, PermissionError, TimeoutError) as exc:
        raise SystemExit(
            f"Reader check failed ({type(exc).__name__}). Check the role, password and network."
        ) from None
    if rows != [{"total": 50000}]:
        raise SystemExit("Unexpected order count. Check the branch and dataset.")
    print("Reader passed. 50,000 orders.")
    os.environ["GROQ_API_KEY"] = (
        os.getenv("GROQ_API_KEY") or getpass("Groq API key (hidden): ").strip()
    )
    if not os.environ["GROQ_API_KEY"]:
        raise SystemExit("Missing Groq key.")
    try:
        models = llm.list_models()
    except llm.ModelUnavailable:
        raise SystemExit(
            "Could not list Groq models. Check the diagnostic above."
        ) from None
    print("Groq catalog (check free-tier limits separately):", ", ".join(models))
    os.environ["GROQ_MODEL"] = (
        os.getenv("GROQ_MODEL") or input("Groq model ID: ").strip()
    )
    if os.environ["GROQ_MODEL"] not in models:
        raise SystemExit(
            "Selected model absent from this catalog. Choose a listed chat model."
        )
    if not os.environ["GROQ_MODEL"]:
        raise SystemExit("Groq configuration missing.")
    passed = 0
    with TestClient(app) as client:
        for question, expected in QUESTIONS.items():
            run = client.post("/ask", json={"question": question}).json()
            rows = run["rows"]
            correct = (
                run["status"] == "ok"
                and run["model"] == os.environ["GROQ_MODEL"]
                and run["tokens"] > 0
                and len(rows) == 1
                and len(rows[0]) == 1
                and str(next(iter(rows[0].values()))) == str(expected)
                and str(expected) in run["answer"]
            )
            passed += int(correct)
            print(
                "PASS" if correct else "FAIL",
                question,
                run["status"],
                run["tokens"],
                "tokens",
                run["latency_ms"],
                "ms",
            )
            if run["status"] == "unavailable":
                break
    print(f"{passed}/{len(QUESTIONS)} passed")
    return int(passed != len(QUESTIONS))


if __name__ == "__main__":
    raise SystemExit(main())
