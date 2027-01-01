"""Measures the points on finished Test Runner runs. Each run is given as URL,RUN,STORY[,AMOUNT[,COUNT]].

uv run python -m tools.check_scoring http://127.0.0.1:12027,R-1,fits,60000

It scores (1) every account on the trail, seeing only what was visible 2 city minutes after the report, and
(2) ordinary accounts the victim dealt with, as if somebody had wrongly reported a payment to them.
STORY = unclear shows what the judge does with close calls. STORY and AMOUNT stand in for what the LLM reads in
the message. With STORY = read, the real LLM reads it and the story check decides, as in the real system. That costs
about 13 cents per 1,000 messages.
"""

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timedelta
from uuid import uuid4

import httpx

from app.brain.judge import second_look
from app.brain.llm import Gateway
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import MemoryStore
from app.brain.proof import check_file
from app.brain.read import read_message
from app.brain.read_file import read_file
from app.brain.reported import Claim, pick_reported
from app.brain.signals import Arrival, Facts, Level, Story, find_signals, level, total
from app.brain.story import check_story
from app.brain.suspects import collect_facts, decide
from app.brain.trace import trace
from app.config import get_settings
from app.contracts.brain import Signal
from app.contracts.city import CASH, AccountTransfer
from tools.show_trace import RunReader


class AsOf(RunReader):
    """The city as it was at one moment, so that a finished run can't tell us the future."""

    now: datetime

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        return [line for line in await super().transfers(account_id) if line.at <= self.now]


def describe(signals: list[Signal]) -> str:
    return " ".join(f"{s.name}{s.points:+d}" for s in signals)


async def check(run: str) -> tuple[list[str], list[tuple[str, str]]]:
    url, run_id, story, *claimed = run.split(",")
    claim = Claim(*(int(c) or None for c in claimed))
    rows = []
    headers = {"Authorization": f"Bearer {get_settings().city_key.get_secret_value()}"}
    async with httpx.AsyncClient(base_url=f"{url}/v1/runs/{run_id}/", headers=headers, timeout=15) as client:
        city = AsOf(client)
        events = (await city.get("inbox?after=0")).raise_for_status().json()["events"]
        message = next(e for e in events if e["kind"] == "MESSAGE")
        at = datetime.fromisoformat(message["at"])
        city.now = at + timedelta(minutes=2)
        history = [line for a in message["customer"]["accounts"] for line in await city.transfers(a)]
        reading, quoted = None, message["transfer_ref"]
        if story == "read":
            llm = Gateway(openai_caller(get_settings().openai_api_key.get_secret_value()), MemoryStore())
            reading = await read_message(message["text"], llm)
            claim = Claim(reading.claims.amount_lost, reading.claims.payment_count)
            for file in message["attachments"]:
                content = (await city.get(f"files/{file['id']}")).raise_for_status().content
                seen = await read_file(content, llm)
                if seen.claims:
                    proof = check_file(seen.claims, history, message["customer"]["accounts"])
                    quoted = quoted or proof.ref
                    rows.append(
                        f"file {file['name']}: {proof.proof} {proof.ref} {[*proof.reasons, *seen.unsure_about]}"
                    )
        picked = pick_reported(history, at, quoted, claim)
        reported = [t for ref in picked.refs if (t := await city.transfer(ref))]
        if reading:
            said = reading.claims
            checked = check_story(said, picked, reported, history, message["customer"]["accounts"])
            story = checked.story
            rows.append(f"read: {said.kind}, {said.loss}, {said.amount_lost} Tk, {said.payment_count} payment(s)")
            rows.append(f"picked {len(reported)} payment(s), {sum(t.amount for t in reported):,} Tk")
            rows.append(f"story {story}: {checked.reason} {[*reading.unsure_about, *checked.unsure_about]}")
        trail = await trace(reported, city)
        on_trail = {n.account_id for n in trail.money_map.nodes} | {*message["customer"]["accounts"], CASH}
        for facts in await collect_facts(trail, city, Story(story)):
            decision = decide(uuid4(), facts)
            account = facts.account
            signs = describe(decision.signals)
            head = f"{account.account_id} {account.type:9}{decision.score:>4} {level(decision.signals):10}"
            rows.append(f"{head} {decision.confidence:6} {signs}")
            if level(decision.signals) == Level.CLOSE_CALL:  # only happens if the story did not help
                llm = Gateway(openai_caller(get_settings().openai_api_key.get_secret_value()), MemoryStore())
                looked = await second_look(llm, uuid4(), facts, decision.signals, message["text"], wait=True)
                if looked:
                    rows.append(f"    second look {looked.points:+d}: {looked.reason}")

        ordinary = []
        others = sorted({line.other for line in history if line.other} - on_trail)[:25]
        city.now = at + timedelta(days=1)
        for name in others:
            lines = sorted(await city.transfers(name), key=lambda line: line.at)
            first_time: dict[str, AccountTransfer] = {}
            for line in lines:
                if line.dir == "IN" and line.other not in (None, CASH):
                    first_time.setdefault(str(line.other), line)
            # The city shows 7 months of totals. An older payment would have no past to compare with.
            recent = [line for line in first_time.values() if line.at >= at - timedelta(days=90)]
            if not recent:
                continue
            payment = max(recent, key=lambda line: line.amount)
            facts = Facts(
                account=await city.account(name),
                history=[line for line in lines if line.at <= payment.at + timedelta(hours=1)],
                arrivals=[Arrival(payment.ref, payment.at, payment.amount, str(payment.other))],
                story=Story.FITS,
            )
            signals = find_signals(facts)
            text = f"{name} {facts.account.type} {total(signals)} {describe(signals)}"
            if level(signals) == Level.CLOSE_CALL:
                llm = Gateway(openai_caller(get_settings().openai_api_key.get_secret_value()), MemoryStore())
                told = "The caller says that this money was stolen from them."
                if looked := await second_look(llm, uuid4(), facts, signals, told, wait=True):
                    text += f"\n      second look {looked.points:+d}: {looked.reason}"
            ordinary.append((level(signals).value, text))
    return rows, ordinary


async def main(runs: list[str]) -> None:
    results = await asyncio.gather(*map(check, runs))
    for run, (rows, _) in zip(runs, results, strict=True):
        print(f"\n{run}")
        print("\n".join(f"  {row}" for row in rows))
    ordinary = dict.fromkeys(row for _, rows in results for row in rows)
    print(f"\nordinary accounts: {len(ordinary)}", dict(Counter(result for result, _ in ordinary)))
    for result, text in ordinary:
        if result in ("hold", "close_call"):
            print("  ", result, text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+")
    asyncio.run(main(parser.parse_args().runs))
