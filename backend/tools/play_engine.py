"""Plays problems on the whole running system (Engine, Brain, database) and prints a scorecard for each run.

uv run python -m tools.play_engine test-1 test-2 --speed 3

The Test Runner plays two runs at once for a team, so we start the next one when one ends.
"""

import argparse
import asyncio
from collections import Counter

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.db.session import get_engine, new_session
from app.db.tables import Case, DecisionRow, FreezeRow, LlmCall, Message, Run, Step

AT_ONCE = 2


async def rows(table, run_id):
    question = select(table).where(table.run_id == run_id) if hasattr(table, "run_id") else None
    async with new_session() as session:
        if question is None:
            question = select(table).join(Case, Case.id == table.case_id).where(Case.run_id == run_id)
        return list(await session.scalars(question.order_by(table.created_at)))


async def scorecard(problem: str, city_run_id: str) -> str:
    async with new_session() as session:
        run = await session.scalar(
            select(Run).where(Run.city_run_id == city_run_id).order_by(Run.created_at.desc()).limit(1)
        )
    if run is None:
        return f"=== {problem} {city_run_id}: no event reached us"
    cases, messages, freezes = [await rows(t, run.id) for t in (Case, Message, FreezeRow)]
    decisions, steps, calls = [await rows(t, run.id) for t in (DecisionRow, Step, LlmCall)]
    answered = {c.id for c in cases if c.message_to_caller}
    silent = [m.city_message_id for m in messages if m.reply is None and m.case_id not in answered]
    loose = [f for f in freezes if f.status == "UNDER_REVIEW" or (f.kind == "TEMPORARY" and f.status == "ACTIVE")]
    broken, cost = sum(c.error is not None for c in calls), sum(c.cost_usd for c in calls)
    failed = Counter(f"{s.title}: {s.result}" for s in steps if s.failed)
    lines = [
        f"=== {problem} {city_run_id}: {run.status}",
        f"  messages {len(messages)}, without an answer {silent}",
        f"  cases {len(cases)}, open {sum(c.status == 'OPEN' for c in cases)}, not safe at the end {len(loose)}",
        f"  LLM calls {len(calls)}, failed {broken}, ${cost:.4f}",
        *(f"  failed {count}x {what}" for what, count in failed.items()),
    ]
    for case in cases:
        texts = [m.text[:90].replace("\n", " ") for m in messages if m.case_id == case.id]
        lines.append(f"  {case.city_case_id or '-'} {case.status} {case.outcome}: {texts}")
        lines += [
            f"      {d.bank} {d.subject} {d.verdict} {d.score} {d.confidence}: {d.reason[:150]}"
            for d in decisions
            if d.case_id == case.id
        ]
        lines += [
            f"      freeze {f.account_id} {f.amount:,} {f.kind} {f.status} under {f.basis}"
            for f in freezes
            if f.case_id == case.id
        ]
        lines += [f"      reply: {m.reply[:160]}" for m in messages if m.case_id == case.id and m.reply]
    return "\n".join(lines)


async def main(problems: list[str], speed: int, city: str, events: str) -> None:
    headers = {"Authorization": f"Bearer {get_settings().city_key.get_secret_value()}"}
    places = asyncio.Semaphore(AT_ONCE)
    async with httpx.AsyncClient(base_url=f"{city}/v1/", headers=headers, timeout=20) as http:

        async def play(problem: str) -> str:
            async with places:
                start = {"problem": problem, "team_url": events, "seconds_per_minute": speed}
                answer = await http.post("runs", json=start)
                if answer.is_error:
                    return f"=== {problem}: could not start, {answer.text}"
                run_id = answer.json()["run_id"]
                while (await http.get(f"runs/{run_id}")).json().get("status") != "ENDED":  # noqa: ASYNC110
                    await asyncio.sleep(3)
                await asyncio.sleep(5)  # our worker handles the last events
                return await scorecard(problem, run_id)

        for done in asyncio.as_completed([play(p) for p in problems]):
            print(await done, flush=True)
    await get_engine().dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems", nargs="+")
    parser.add_argument("--speed", type=int, default=3, help="real seconds per city minute. Judging uses 9")
    parser.add_argument("--city", default="http://127.0.0.1:12027")
    parser.add_argument("--events", default="http://api:8000/events", help="our address, as the Test Runner sees it")
    args = parser.parse_args()
    asyncio.run(main(args.problems, args.speed, args.city, args.events))
