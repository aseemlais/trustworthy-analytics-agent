"""Development-only validation and grouped folds for the Task 21.1 export."""

from collections import Counter, defaultdict

from app.routing_features import COLUMNS, VERSION, extract

TARGET = {"both": 0, "fast_only": 0, "strong_only": 1, "neither": None}


def records(data, cases):
    dev = {r["id"]: r for r in cases if r["split"] == "dev"}
    features = data["features"]
    ids = features["ids"]
    excluded = set(data["excluded"])
    if (
        tuple(features["columns"]) != COLUMNS
        or features["version"] != VERSION
        or data["stage"] != "first"
        or len(set(ids)) != len(ids)
        or set(ids) & excluded
        or set(ids) | excluded != dev.keys()
    ):
        raise ValueError("Incompatible development export")
    rows = []
    for key, x, outcome, y in zip(
        ids, features["rows"], data["outcomes"], data["strong_only"], strict=True
    ):
        case = dev[key]
        vector = extract(case["question"]).vector()
        if tuple(x) != vector or outcome not in TARGET or TARGET[outcome] != y:
            raise ValueError("Unexpected features or label")
        rows.append((vector, case["tags"][0], case["difficulty"], outcome))
    return rows


def folds(rows, by_topic=True):
    """Connect equal feature vectors and optionally entire primary tag families."""
    groups = []
    for i, (vector, tag, _, _) in enumerate(rows):
        keys = {vector, tag} if by_topic else {vector}
        keep = []
        members = [i]
        for seen, indices in groups:
            if seen & keys:
                keys.update(seen)
                members.extend(indices)
            else:
                keep.append((seen, indices))
        groups = [*keep, (keys, members)]

    def positives(indices):
        return sum(rows[i][3] == "strong_only" for i in indices)

    parts = [[], [], []]
    for _, indices in sorted(groups, key=lambda g: (-positives(g[1]), -len(g[1]))):
        # Balance positives first, then place remaining groups by size.
        dest = min(
            parts, key=lambda p: (positives(p) if positives(indices) else 0, len(p))
        )
        dest.extend(indices)
    if any(
        not positives(p) or not any(TARGET[rows[i][3]] == 0 for i in p) for p in parts
    ):
        raise ValueError("Insufficient independent groups")
    return [sorted(p) for p in parts]


def overview(rows):
    vectors = defaultdict(list)
    for v, _, _, o in rows:
        vectors[v].append(o)
    return {
        "outcomes": dict(Counter(r[3] for r in rows)),
        "duplicates": sum(len(g) > 1 for g in vectors.values()),
        "conflicts": sum(
            len({TARGET[o] for o in g if TARGET[o] is not None}) > 1
            for g in vectors.values()
        ),
        "difficulty": {
            d: dict(Counter(o for _, _, level, o in rows if level == d))
            for d in ("easy", "medium", "hard")
        },
        "positives": dict(Counter(tag for _, tag, _, o in rows if o == "strong_only")),
    }
