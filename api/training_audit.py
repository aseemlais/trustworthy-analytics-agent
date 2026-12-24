"""Reproduce training pack checks on an isolated synthetic retail reader."""

import json
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import evaluate
import paired_training
from app import agent, llm, sql_guard
from app.cascade import WRITE
from app.replay_policy import Replay
from app.routing_features_v2 import candidate


def normalize(text):
    return "".join(c for c in text.casefold() if c.isalnum())


def audit(cases, benchmark):
    seen = {normalize(c["question"]) for c in benchmark}
    local = Counter()
    vectors = set()
    coverage = Counter()
    sizes = []
    sql = set()
    for case in cases:
        question = case["question"]
        key = normalize(question)
        if not key or key in seen:
            raise ValueError("Duplicate question")
        seen.add(key)
        gold = None
        if case["type"] == "answerable":
            query = case["gold_sql"]
            sql_guard.validate_sql(query, require_retail=True)
            sql.add(query)
            gold = sql_guard.execute_sql(query)
            if not 0 < len(gold) < sql_guard.MAX_ROWS:
                raise ValueError("Empty or capped reference")
            sizes.append(len(gold))
        # Stop immediately at the provider boundary. No keys or requests.
        with patch.object(llm, "plan", side_effect=llm.ModelUnavailable()) as plan:
            if WRITE.search(question.casefold()):
                run = agent.Run(status="unsafe", answer=agent.MESSAGES["unsafe"])
            else:
                run = agent.ask(
                    question,
                    target=llm.Target("groq", "offline", "unused"),
                    replay=Replay(cascade_deadline=time.monotonic() + 27),
                )
        if case["eligible"] != plan.called:
            raise ValueError("Route drift")
        if plan.called:
            f = candidate(question)
            vectors.add(f.vector())
            coverage.update(
                k
                for k in (
                    "window",
                    "explicit_date_count",
                    "period_comparison",
                    "elapsed_time",
                )
                if getattr(f, k)
            )
        else:
            if not evaluate.score(case, run, gold):
                raise ValueError("Local outcome disagreement")
            local[case["type"]] += 1
    return {
        "categories": Counter(c["category"] for c in cases),
        "types": Counter(c["type"] for c in cases),
        "local": local,
        "eligible": len(cases) - sum(local.values()),
        "unique_vectors": len(vectors),
        "coverage": coverage,
        "distinct_sql": len(sql),
        "max_rows": max(sizes, default=0),
    }


if __name__ == "__main__":
    paired_training.load()
    pack = json.loads(Path(__file__).with_name("training-cases.json").read_bytes())
    print(json.dumps(audit(pack, evaluate.approved_cases()), indent=2))
