"""Measures how well models read our labelled messages in evals/messages. This spends a little money.

uv run python -m tools.check_reading gpt-6-luna:low gpt-6-luna:none
"""

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from statistics import median

from app.brain.llm import Gateway, Role
from app.brain.llm.models import ASTRA, LUNA, SOL, TERRA
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import MemoryStore
from app.brain.read import read_message
from app.config import get_settings

FOLDER = Path(__file__).parents[2] / "evals" / "messages"
FIELDS = ("kind", "loss", "amount_lost", "payment_count", "about_someone_else", "gives_orders")
OPTIONAL = ("about_someone_else",)  # printed when wrong, but more than one answer can be right


async def check(name: str, file: str, show: bool) -> str:
    model_name, effort = name.split(":")
    model = replace(next(m for m in (LUNA, TERRA, SOL, ASTRA) if m.name == model_name), effort=effort)
    store = MemoryStore()
    caller = openai_caller(get_settings().openai_api_key.get_secret_value())
    llm = Gateway(caller, store, patience=60, deadline=60, chain={Role.SMALL: (model, model)})
    cases = [json.loads(line) for line in (FOLDER / file).read_text(encoding="utf-8").splitlines()]
    at_once = asyncio.Semaphore(8)

    async def read(text: str):
        async with at_once:
            return await read_message(text, llm)

    readings = await asyncio.gather(*(read(case["text"]) for case in cases))
    wrong: Counter[str] = Counter()
    lines = []
    for case, reading in zip(cases, readings, strict=True):
        for field in FIELDS:
            got, want = getattr(reading.claims, field), case[field]
            if want != "any" and not (field in OPTIONAL and want is None) and got != want:
                wrong[field] += 1
                lines.append(f"    {field}: wanted {want}, got {got} | {case['text'][:75]}")
    perfect = len(cases) - len({line.split("| ")[1] for line in lines})
    times = sorted(c.milliseconds / 1000 for c in store.calls)
    cost = sum(c.cost_usd or 0 for c in store.calls)
    failed = sum(not r.by_ai for r in readings)
    head = f"{name:22} perfect {perfect}/{len(cases)}  wrong {dict(wrong)}  no answer {failed}"
    speed = f"  time: middle {median(times):.1f}s, slowest {times[-1]:.1f}s"
    price = f"  ${cost / len(cases) * 1000:.2f} per 1,000 messages"
    return "\n".join([head, speed + price, *(lines if show else [])])


async def main(names: list[str], file: str, show: bool) -> None:
    for result in await asyncio.gather(*(check(name, file, show) for name in names)):
        print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+")
    parser.add_argument("--quiet", action="store_true", help="only the totals")
    parser.add_argument("--file", default="messages.jsonl", help="messages.jsonl, or fresh.jsonl")
    args = parser.parse_args()
    asyncio.run(main(args.models, args.file, not args.quiet))
