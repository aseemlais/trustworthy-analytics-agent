"""Generate the offline South report from the verified October and November snapshot."""

import argparse
import asyncio
import hashlib
import json
import os
from decimal import Decimal
from getpass import getpass
from html import escape
from pathlib import Path
from string import Template

from app import investigate as inv
from check_mcp import READER, session

ROOT = Path(__file__).parent
SNAPSHOT = "bddd3d72c91f8c1743b277cd6c94702fa9919d59cc0d76dec87558a462e2a467"


def snapshot():
    text = (ROOT / "task262-reference.json").read_text(encoding="utf8")
    # The editorial findings apply only to this exact version of the synthetic data.
    if hashlib.sha256(text.encode()).hexdigest() != SNAPSHOT:
        raise ValueError("Unknown snapshot")
    return json.loads(
        text,
        object_hook=lambda d: {
            k: Decimal(v)
            if isinstance(v, str)
            and k in {*inv.MONTHS, "gross", "returns", "aov", "net"}
            else v
            for k, v in d.items()
        },
    )


async def live():
    url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
    async with session(url) as (a, _), session(url) as (b, _):
        result = await inv.investigate(inv.decline_plan(), a, b)
        if not result:
            raise ValueError("Missing decline")
        return result[0]


def fmt(value, signed=False):
    sign = ("+" if signed else "") if value >= 0 else "−"
    return sign + (
        f"{abs(value):,}" if isinstance(value, int) else f"{abs(value):,.2f}"
    )


def bars(items):
    maximum = max(map(abs, items.values()))
    return "".join(
        f'<div class="bar"><span>{escape(label)}</span><div class="track"><i class="{"gain" if value > 0 else "loss"}" style="width:{abs(value) * 100 / maximum:.3f}%"></i></div><b>{fmt(value, True)}</b></div>'
        for label, value in items.items()
    )


def render(data):
    if data != snapshot():
        raise ValueError("Snapshot mismatch")
    oct_, nov = inv.MONTHS
    stores = data["stores"]
    totals = {m: inv.summary([v[m] for v in stores.values()]) for m in inv.MONTHS}
    a, b = totals.values()
    f = inv.findings(data, totals)
    delta = f["net_change"]
    if any(
        x != delta
        for x in (
            sum(f["category_changes"].values()),
            sum(f["store_changes"].values()),
            f["order_volume_component"] + f["aov_component"],
            f["gross_change"] + f["return_offset"],
        )
    ):
        raise ValueError("Totals disagree")
    pair = list(f["store_changes"])[:2]
    old, new = (sum(stores[k][m]["orders"] for k in pair) for m in inv.MONTHS)
    metrics = {
        "net": "Net revenue",
        "orders": "Completed orders",
        "aov": "Average order value",
        "gross": "Gross sales",
        "returns": "Returned value",
    }
    table = "".join(
        f"<tr><th>{label}</th><td>{fmt(a[k])}</td><td>{fmt(b[k])}</td><td>{fmt(b[k] - a[k], True)}</td></tr>"
        for k, label in metrics.items()
    )
    rows = ""
    for k, change in f["store_changes"].items():
        x, y = stores[k][oct_], stores[k][nov]
        rows += f'<tr><th>{k}</th><td>{x["orders"]}</td><td>{y["orders"]}</td><td>{fmt(x["net"])}</td><td>{fmt(y["net"])}</td><td class="{"up" if change > 0 else "down"}">{fmt(change, True)}</td></tr>'
    return Template((ROOT / "task263.html").read_text(encoding="utf8")).substitute(
        pct=f"{-delta * 100 / a['net']:.2f}",
        net=fmt(delta, True),
        orders=fmt(b["orders"] - a["orders"], True),
        aov=fmt(b["aov"] - a["aov"], True),
        old=old,
        new=new,
        offset=b["orders"] - a["orders"] + old - new,
        table=table,
        rows=rows,
        drivers=bars(
            {
                "Order volume": f["order_volume_component"],
                "Order value": f["aov_component"],
            }
        ),
        categories=bars(f["category_changes"]),
        gross=fmt(-f["gross_change"]),
        returns=fmt(f["return_offset"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", action="store_true")
    args = parser.parse_args()
    try:
        html = render(asyncio.run(live()) if args.reader else snapshot())
        path = Path("South-November-2026.html")
        path.write_text(html, encoding="utf8")
        print("PASS reconciled", "MCP and CSV" if args.reader else "CSV snapshot", path)
    except (
        ExceptionGroup,
        ValueError,
        RuntimeError,
        ArithmeticError,
        TimeoutError,
        OSError,
    ):
        parser.exit(
            1,
            "Report generation failed. Check the snapshot, output path and reader if selected.\n",
        )
