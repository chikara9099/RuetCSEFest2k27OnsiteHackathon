"""Measures how well the AI reads new bank documents. We wrote all of them, and they are not in the city.

uv run python -m tools.check_rules [gpt-6.2-sol:medium ...]
"""

import argparse
import asyncio
import json
from dataclasses import replace
from pathlib import Path
from statistics import median
from typing import Any

from app.answers.rule_cards import Rule
from app.brain.extract_rule import extract_rule
from app.brain.llm import Gateway, Role
from app.brain.llm.models import ASTRA, LUNA, SOL, TERRA
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import MemoryStore
from app.config import get_settings
from app.contracts.city import Bank
from app.engine.rulebook import library

FILE = Path(__file__).resolve().parents[2] / "evals" / "rules" / "rules.jsonl"


def wanted(card: dict[str, Any]) -> tuple:
    return _as_tuple({"above": 0, "up_to": None, "per_request": None, "one_request_per_case": False} | card)


def got(rule: Rule) -> tuple:
    night = [f"{rule.night.starts:%H:%M}", f"{rule.night.ends:%H:%M}"] if rule.night else None
    return _as_tuple(rule.model_dump(mode="json") | {"night": night})


def _as_tuple(card: dict[str, Any]) -> tuple:
    names = ("above", "up_to", "per_request", "one_request_per_case", "gives", "lasts_minutes")
    night = tuple(card.get("night") or ())
    return (card["action"], tuple(sorted(card["evidence"])), *(card.get(name) for name in names), night)


async def check(name: str) -> str:
    model_name, effort = name.split(":")
    model = replace(next(m for m in (LUNA, TERRA, SOL, ASTRA) if m.name == model_name), effort=effort)
    store = MemoryStore()
    caller = openai_caller(get_settings().openai_api_key.get_secret_value())
    llm = Gateway(caller, store, patience=60, deadline=60, chain={Role.LARGE: (model, model)})
    examples = [json.loads(line) for line in FILE.read_text(encoding="utf-8").splitlines()]

    async def one(example: dict[str, Any]) -> tuple[bool, str]:
        old = [rule for rule in library() if rule.document == example["withdrawn"]]
        rules = await extract_rule(example["id"], example["body"], Bank(example["bank"]), old, llm)
        expected, found = set(map(wanted, example["cards"])), set(map(got, rules))
        text = f"  {'ok ' if expected == found else '!! '}{example['name']}"
        text += "".join(f"\n      missing {card}" for card in expected - found)
        text += "".join(f"\n      extra   {card}" for card in found - expected)
        return expected == found, text

    results = await asyncio.gather(*map(one, examples))
    times = sorted(c.milliseconds / 1000 for c in store.calls)
    cost = sum(c.cost_usd or 0 for c in store.calls) / len(examples)
    head = f"{name}: {sum(ok for ok, _ in results)} of {len(results)} documents right"
    head += f"  middle {median(times):.1f}s, slowest {times[-1]:.1f}s, ${cost:.4f} each"
    return "\n".join([head, *(text for _, text in results)])


async def main(names: list[str]) -> None:
    for result in await asyncio.gather(*map(check, names)):
        print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="*", default=["gpt-6.2-sol:medium"])
    asyncio.run(main(parser.parse_args().models))
