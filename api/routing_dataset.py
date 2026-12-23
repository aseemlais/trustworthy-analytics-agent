"""Print a private development feature matrix. Keep IDs outside the predictors."""

import json

from app.routing_features import COLUMNS, VERSION, extract


def matrix(cases):
    ids, rows = [], []
    seen = set()
    for case in cases:
        if case["split"] != "dev":
            continue
        key = case["id"]
        if key in seen:
            raise ValueError("Duplicate development ID")
        seen.add(key)
        ids.append(key)
        rows.append(extract(case["question"]).vector())
    if not rows:
        raise ValueError("No development rows")
    return {"version": VERSION, "columns": COLUMNS, "ids": ids, "rows": rows}


if __name__ == "__main__":
    import evaluate

    print(json.dumps(matrix(evaluate.approved_cases())))
