from collections import OrderedDict, deque
from threading import Lock
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.agent import Run, ask

app = FastAPI(title="Trustworthy")


class Health(BaseModel):
    status: str


@app.get("/health")
def health() -> Health:
    return Health(status="ok")


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=500)


_runs = OrderedDict()
_clients = OrderedDict()
_lock = Lock()


def check_rate(host: str):
    with _lock:
        now = monotonic()
        hits = _clients.setdefault(host, deque())
        _clients.move_to_end(host)
        if len(_clients) > 1024:
            _clients.popitem(last=False)
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= 10:
            raise HTTPException(429, "Too many questions. Try again in a minute.")
        hits.append(now)


@app.post("/ask")
def ask_endpoint(body: Question, request: Request) -> Run:
    check_rate(request.client.host if request.client else "unknown")
    run = ask(body.question)
    with _lock:
        _runs[run.run_id] = run
        if len(_runs) > 50:
            _runs.popitem(last=False)
    return run


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> Run:
    with _lock:
        if run_id not in _runs:
            raise HTTPException(404, "Run not found")
        return _runs[run_id]
