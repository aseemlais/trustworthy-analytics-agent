"""Build the public, question-free dashboard snapshot from recorded results."""

import json

from evaluate import DATA, summary

TARGET = DATA.parents[1] / "web/app/evaluations/reports.json"
FIELDS = ("id", "split", "type", "passed", "status", "latency_ms", "tokens")


def snapshot():
    cases = {q["id"]: q for q in map(json.loads, DATA.read_text().splitlines())}

    def read(name, ids, mode):
        report = json.loads((DATA.parent / name).read_text())
        rows = report["results"]
        if (
            report["mode"] != mode
            or len(rows) != len(ids)
            or {r["id"] for r in rows} != ids
            or report["overall"] != summary(rows)
        ):
            raise ValueError(f"Report mismatch in {name}")
        for r in rows:
            if any(r[k] != cases[r["id"]][k] for k in ("type", "split")):
                raise ValueError("Category or split changed")
        return [{k: r[k] for k in FIELDS} for r in rows]

    live = []
    for split in ["dev", "test"]:
        live += read(
            f"baseline-live-{split}.json",
            {k for k, c in cases.items() if c["split"] == split},
            "live",
        )
    return {
        "live": live,
        "baseline": read("baseline-rules-all.json", set(cases), "rules"),
        "current": read("task13-rules-all.json", set(cases), "rules"),
        "retry": read("baseline-live-dev-q019-q024.json", {"q019", "q024"}, "live"),
    }


if __name__ == "__main__":
    data = snapshot()
    TARGET.write_text(json.dumps(data, indent=2) + "\n")
    for name, rows in data.items():
        print(name, summary(rows))
