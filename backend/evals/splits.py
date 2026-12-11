"""Deterministic dev / holdout split of the MV-Foul test actions. Writes action IDs only (no labels).

    cd backend && .venv/bin/python -m evals.splits            # writes evals/splits/{dev,holdout}.json
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from app.schemas import Severity

from .mvfoul import DEFAULT_ANNOTATIONS, EvalItem, load_items

SPLITS_DIR = Path(__file__).resolve().parent / "splits"
SEED = 459
PER_SEVERITY = {  # clear actions per gold severity class (red: all of them)
    Severity.NO_OFFENCE.value: 10,
    Severity.OFFENCE_NO_CARD.value: 10,
    Severity.OFFENCE_YELLOW.value: 10,
    Severity.OFFENCE_RED.value: 5,
}
N_BORDERLINE = 6


def make_splits(items: list[EvalItem], seed: int = SEED) -> tuple[list[str], list[str]]:
    rng = random.Random(seed)
    dev: list[str] = []
    for severity, n in PER_SEVERITY.items():
        pool = [i.action_id for i in items if i.gold_severity == severity]
        dev += rng.sample(pool, min(n, len(pool)))
    borderline = [i.action_id for i in items if i.borderline]
    dev += rng.sample(borderline, min(N_BORDERLINE, len(borderline)))

    # every action type at least once (add one clear example of any type the sample missed)
    by_id = {i.action_id: i for i in items}
    for action in sorted({i.gold_action for i in items if i.gold_action}):
        if not any(by_id[a].gold_action == action for a in dev):
            pool = [i.action_id for i in items if i.gold_action == action and i.gold_severity and i.action_id not in dev]
            pool = pool or [i.action_id for i in items if i.gold_action == action and i.action_id not in dev]
            dev.append(rng.choice(pool))

    dev = sorted(set(dev), key=int)
    holdout = [i.action_id for i in items if i.action_id not in set(dev)]
    return dev, holdout


def load_split(name: str) -> list[str]:
    return json.loads((SPLITS_DIR / f"{name}.json").read_text(encoding="utf-8"))["action_ids"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--annotations", default=str(DEFAULT_ANNOTATIONS))
    p.add_argument("--seed", type=int, default=SEED)
    args = p.parse_args()
    dev, holdout = make_splits(load_items(args.annotations), args.seed)
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    for name, ids in (("dev", dev), ("holdout", holdout)):
        (SPLITS_DIR / f"{name}.json").write_text(
            json.dumps({"seed": args.seed, "count": len(ids), "action_ids": ids}, indent=1) + "\n", encoding="utf-8")
        print(f"{name}: {len(ids)} actions -> {SPLITS_DIR / f'{name}.json'}")


if __name__ == "__main__":
    main()
