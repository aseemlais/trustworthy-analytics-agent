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
def test_retail_reader():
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
        finally:
            subprocess.run([*ctl, "stop"], check=True)
