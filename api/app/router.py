"""Offline policy for questions left after safety and deterministic handling."""

from dataclasses import dataclass
from typing import Literal, Protocol

from app.routing_features import Features

Tier = Literal["fast", "strong"]


@dataclass(frozen=True, slots=True)
class Decision:
    tier: Tier
    score: int
    reasons: tuple[tuple[str, int], ...]


class Router(Protocol):
    def decide(self, features: Features) -> Decision: ...


@dataclass(frozen=True, slots=True)
class Rules:
    threshold: int = 3

    def __post_init__(self):
        if type(self.threshold) is not int or self.threshold < 1:
            raise ValueError("Expected a positive integer threshold")

    def decide(self, features: Features) -> Decision:
        f = features
        # Avoid double counting overlapping comparison and date cues.
        signals = (
            ("unclear retail scope", 3 if not f.estimated_tables else 0),
            ("table relationships", min(2, max(0, f.estimated_tables - 1))),
            ("window calculation", 3 * int(f.window)),
            ("period comparison", 3 * int(f.period_comparison)),
            ("comparison", int(f.comparison and not f.period_comparison)),
            ("ranking", 2 * int(f.ranking)),
            ("ratio", 2 * int(f.ratio)),
            ("return adjustment", int(f.return_adjustment)),
            ("grouped aggregate", int(f.grouping and f.aggregate)),
            ("distinct with missing values", int(f.distinct and f.missing_values)),
        )
        reasons = tuple((name, weight) for name, weight in signals if weight)
        score = sum(weight for _, weight in reasons)
        return Decision("strong" if score >= self.threshold else "fast", score, reasons)


if __name__ == "__main__":
    import argparse
    import json
    from dataclasses import asdict

    from app.routing_features import extract

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threshold", type=int, default=3)
    args = parser.parse_args()
    try:
        router = Rules(args.threshold)
        features = extract(input("Question for model selection only > "))
        print(
            json.dumps(
                {"threshold": router.threshold, **asdict(router.decide(features))},
                indent=2,
            )
        )
    except ValueError as exc:
        parser.error(str(exc))
