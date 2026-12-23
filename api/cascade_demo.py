"""Exercise the experimental transitions with synthetic provider responses."""

import argparse
import json
from dataclasses import asdict

from app.cascade import Observation, cascade

SCENARIOS = {
    "success": {},
    "repair": {"fast": Observation("error", 1, 400, "unknown_column")},
    "quota": {"fast": Observation("unavailable", 1, 200, "rate_limit")},
    "chain": {
        "fast": Observation("error", 1, 400, "sql_syntax"),
        "strong": Observation("unavailable", 1, 200, "provider_5xx"),
    },
    "stop": {"fast": Observation("error", 1, 100, "guard_rejected")},
    "timeout": {"fast": Observation("timeout", 1, 27000, "provider_timeout")},
    "write": {},
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    name = parser.parse_args().scenario

    def observe(tier, calls, ms):
        return SCENARIOS[name].get(tier, Observation("ok", 1, 500))

    question = "Remove those orders" if name == "write" else "Count pending orders"
    steps = cascade(question, observe, allow_gemini=True)
    print(
        json.dumps({"simulation": name, "steps": [asdict(s) for s in steps]}, indent=2)
    )
