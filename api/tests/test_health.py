from fastapi.testclient import TestClient

from app.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_unknown_route():
    with TestClient(app) as client:
        assert client.get("/missing").status_code == 404


def test_reader_probe(monkeypatch):
    import psycopg

    from app import main

    def fail(sql):
        raise psycopg.OperationalError("password authentication failed secret")

    monkeypatch.setattr(main, "execute_sql", fail)
    assert main.check_reader() == "authentication"
    monkeypatch.setattr(main, "execute_sql", lambda sql: [{}] * 4)
    assert main.check_reader() == "regional_rows=4"
