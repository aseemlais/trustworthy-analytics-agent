import pytest


@pytest.fixture(autouse=True)
def isolate_telemetry(monkeypatch):
    for key in (
        "LANGFUSE_BASE_URL",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "RENDER",
    ):
        monkeypatch.delenv(key, raising=False)
