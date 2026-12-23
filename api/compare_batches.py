"""Create a local CSV of completed 200-case reports, using only matched IDs."""

import csv
import json
from pathlib import Path

import batch
import evaluate


def comparison(reports, cases, *, version=batch.VERSION):
    expected = {c["id"]: (c["split"], c["type"], c["difficulty"]) for c in cases}
    seen = set()
    for report in reports:
        key = (report["provider"], report["model"], report["thinking"])
        if (
            key in seen
            or report["benchmark_sha256"] != evaluate.APPROVED_SHA
            or report["version"] != version
            or not report["complete"]
        ):
            raise ValueError("Duplicate, incomplete or incompatible report")
        seen.add(key)
        first = {}
        latest = {}
        for r in report["attempts"]:
            i = r["id"]
            if (
                expected.get(i) != (r["split"], r["type"], r["difficulty"])
                or r["model"] not in (None, key[1])
                or r["attempt"] != latest.get(i, {}).get("attempt", 0) + 1
                or (i in latest and not batch.retryable(latest[i]))
            ):
                raise ValueError("Case mismatch")
            first.setdefault(i, r)
            latest[i] = r
        if latest.keys() != expected.keys() or any(
            batch.retryable(r) for r in latest.values()
        ):
            raise ValueError("Missing cases")
        for stage, rows in [("first", first), ("latest", latest)]:
            summary = batch.stats(list(rows.values()))
            if summary != report[stage]:
                raise ValueError("Report totals disagree")
            for group, values in summary.items():
                for name, stats in (
                    {"all": values} if group == "overall" else values
                ).items():
                    yield dict(
                        provider=key[0],
                        model=key[1],
                        thinking=key[2],
                        stage=stage,
                        group=group,
                        name=name,
                        **stats,
                    )


def main():
    root = Path("runs192")
    reports = [json.loads(p.read_text()) for p in sorted(root.glob("*/*-report.json"))]
    ready = [r for r in reports if r["complete"] and r["version"] == batch.VERSION]
    print(
        len(ready),
        "complete,",
        len(reports) - len(ready),
        "partial or previous-version reports excluded",
    )
    rows = list(comparison(ready, evaluate.approved_cases()))
    if not rows:
        raise SystemExit("No completed runs.")
    path = root / f"comparison-v{batch.VERSION}.csv"
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(path)


if __name__ == "__main__":
    main()
