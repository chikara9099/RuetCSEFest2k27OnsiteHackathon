"""Measures how well models read our own test scans in evals/files. This spends a little money.

uv run python -m tools.check_files gpt-6-luna:none gpt-6.1-terra:low

A wrong value is worse than a missing one: a missing value makes us ask, and a wrong one could mislead us.
"""

import argparse
import asyncio
import json
from dataclasses import replace
from pathlib import Path
from statistics import median

from app.brain.llm import Gateway, Role
from app.brain.llm.models import ASTRA, LUNA, SOL, TERRA
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import MemoryStore
from app.brain.read_file import read_file
from app.config import get_settings

FOLDER = Path(__file__).parents[2] / "evals" / "files"
FIELDS = ("kind", "transfer", "from_account", "to_account", "amount", "paid_on", "paid_at", "gives_orders")


async def check(name: str) -> str:
    model_name, effort = name.split(":")
    model = replace(next(m for m in (LUNA, TERRA, SOL, ASTRA) if m.name == model_name), effort=effort)
    store = MemoryStore()
    caller = openai_caller(get_settings().openai_api_key.get_secret_value())
    llm = Gateway(caller, store, patience=60, deadline=60, chain={Role.FILES: (model, model)})
    labels = [json.loads(line) for line in (FOLDER / "labels.jsonl").read_text(encoding="utf-8").splitlines()]
    at_once = asyncio.Semaphore(6)

    async def read(file: str):
        async with at_once:
            return await read_file((FOLDER / file).read_bytes(), llm)

    readings = await asyncio.gather(*(read(label["file"]) for label in labels))
    wrong, missing, lines = 0, 0, []
    for label, reading in zip(labels, readings, strict=True):
        if reading.claims is None:
            lines.append(f"    {label['file']}: not read, {reading.unsure_about}")
            missing += len(FIELDS)
            continue
        got = reading.claims.model_dump(mode="json")
        got["paid_on"] = reading.claims.paid_on and reading.claims.paid_on.isoformat()
        got["paid_at"] = reading.claims.paid_at and f"{reading.claims.paid_at:%H:%M}"
        for field in FIELDS:
            if label[field] in ("any", got[field]):
                continue
            wrong, missing = (wrong, missing + 1) if got[field] is None else (wrong + 1, missing)
            lines.append(f"    {label['file']} {field}: wanted {label[field]}, got {got[field]}")
        if got["hard_to_read"]:
            lines.append(f"    {label['file']}: says it is hard to read")
    times = sorted(call.milliseconds / 1000 for call in store.calls)
    cost = sum(call.cost_usd or 0 for call in store.calls) / len(labels) * 1000
    head = f"{name:20} {len(labels) * len(FIELDS)} values: {wrong} wrong, {missing} missing"
    lines += sorted({f"    error {call.error}" for call in store.calls if call.error})
    head += f"  middle {median(times):.1f}s, slowest {times[-1]:.1f}s  ${cost:.2f} per 1,000 files"
    return "\n".join([head, *lines])


async def main(names: list[str]) -> None:
    for result in await asyncio.gather(*map(check, names)):
        print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+")
    asyncio.run(main(parser.parse_args().models))
