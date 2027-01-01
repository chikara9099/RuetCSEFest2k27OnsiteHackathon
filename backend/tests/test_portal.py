"""The portal's routes on a real database. Above all: what a bank must never see."""

from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest

from app.config import get_settings
from app.contracts.city import Bank
from app.db.session import new_session
from app.db.steps import StepKind, record_step
from app.db.tables import (
    Case,
    CaseLink,
    DecisionRow,
    Document,
    Evidence,
    File,
    FreezeRow,
    LlmCall,
    Message,
    MoneyEdgeRow,
    MoneyNodeRow,
    Run,
)
from app.engine.case_file import _corrections
from app.main import app
from app.portal.setup import set_up

NOW = datetime.fromisoformat("2027-01-01T23:10:00+06:00")
SECRET = "My name is Rahima and my number is 01700000000"
PASSWORD = "a-long-password"


def browser() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://portal.test")


@pytest.fixture
async def admin(database: None, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch.setenv("ADMIN_EMAIL", "Admin@us.test")
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    url = get_settings().database_url
    get_settings.cache_clear()
    monkeypatch.setenv("DATABASE_URL", url)
    await set_up()
    await set_up()  # every deployment runs it again
    async with browser() as client:
        answer = await client.post("/api/auth/sign-in", json={"email": "admin@us.test", "password": PASSWORD})
        assert answer.json()["role"] == "ADMIN"
        yield client


async def officer(admin: httpx.AsyncClient, bank: str, *, approved: bool = True) -> httpx.AsyncClient:
    client = browser()
    form = {"bank": bank, "name": f"{bank} officer", "email": f"{bank}@bank.test", "password": PASSWORD}
    assert (await client.post("/api/auth/sign-up", json=form)).status_code == 201
    if approved:
        assert (await admin.post(f"/api/admin/banks/{bank}/approve")).status_code == 204
    return client


async def theft(amount: int = 50_000, callers: tuple[str, ...] = ("BCB",)) -> UUID:
    """A customer of BCB lost money to an account at NEON, and part of it went on to DOEL."""
    async with new_session() as session, session.begin():
        run = Run(
            city_url="http://city.test",
            city_run_id="R-1",
            fingerprint=uuid4().hex,
            status="RUNNING",
            starts_at=NOW,
            ends_at=NOW + timedelta(hours=1),
            connected_banks=["BCB", "NEON"],
        )
        session.add(run)
        await session.flush()
        case = Case(
            run_id=run.id,
            city_case_id="K-1",
            opened_at=NOW,
            summary="Money went from BC-1001 to NB-2002.",
            message_to_caller="We hold it.",
            report_to_bank=f"{SECRET}. Held at NB-2002.",
        )
        session.add(case)
        await session.flush()
        for bank in callers:
            session.add(
                Message(
                    run_id=run.id,
                    case_id=case.id,
                    city_message_id=f"MSG-{bank}",
                    at=NOW,
                    bank=bank,
                    customer_id="C-1",
                    customer_name=f"Rahima of {bank}",
                    customer_accounts=["BC-1001"],
                    text=f"{SECRET} {bank}",
                )
            )
            record_step(
                session, case.id, StepKind.MESSAGE, "A customer wrote", at=NOW, result=f"{SECRET} {bank}",
                has_caller_words=True, bank=bank,
            )  # fmt: skip
        session.add(File(run_id=run.id, case_id=case.id, city_file_id="F-1", name="gd.pdf", content=b"%PDF-1"))
        session.add(Evidence(case_id=case.id, evidence_id="F-1", kind="FILE", message_id="MSG-BCB", at=NOW))
        for account, bank, verdict in (("NB-2002", "NEON", "hold"), ("DW-3003", "DOEL", "do_not_hold")):
            decision = DecisionRow(
                case_id=case.id,
                at=NOW,
                subject=account,
                bank=bank,
                verdict=verdict,
                reason=f"Private reason about {account}",
                score=5,
                signals=[],
                documents=["NB-M03"],
                evidence=["TX-1", account],
                confidence="low",
                unsure_about=[f"Doubt about {account}"],
            )
            session.add(decision)
            await session.flush()
            record_step(
                session, case.id, StepKind.DECISION, "Decided", at=NOW, reason=decision.reason, account_id=account,
                decision_id=decision.id, evidence=[account],
            )  # fmt: skip
        record_step(session, case.id, StepKind.CLOSE, "Closed", at=NOW, reason=f"{SECRET}. Held at NB-2002.")
        record_step(session, case.id, StepKind.PROBLEM, "Failed for NB-2002", at=NOW, failed=True, account_id="NB-2002")
        session.add_all(
            [
                MoneyNodeRow(case_id=case.id, account_id="BC-1001", bank="BCB", state="victim", stolen_amount=amount),
                MoneyNodeRow(case_id=case.id, account_id="NB-2002", bank="NEON", state="held", stolen_amount=40_000),
                MoneyNodeRow(case_id=case.id, account_id="DW-3003", bank="DOEL", state="free", stolen_amount=10_000),
                MoneyEdgeRow(
                    case_id=case.id, ref="TX-1", at=NOW, from_account="BC-1001", to_account="NB-2002",
                    amount=amount, stolen_amount=amount,
                ),
                FreezeRow(
                    run_id=run.id, case_id=case.id, city_freeze_id="FZ-1", account_id="NB-2002", bank="NEON",
                    amount=40_000, kind="TEMPORARY", status="ACTIVE", basis="NB-C14",
                    lapses_at=NOW + timedelta(minutes=5),
                ),
                LlmCall(
                    case_id=case.id, job="read_message", model="m", prompt_version="1", input_hash="h", cost_usd=0.01,
                ),
            ]
        )  # fmt: skip
        return case.id


async def test_nobody_gets_in_without_signing_in(database: None) -> None:
    async with browser() as stranger:
        for path in ("auth/me", "runs", "cases", "freezes", "documents", "notices", "admin/overview", "admin/banks"):
            assert (await stranger.get(f"/api/{path}")).status_code == 401, path


async def test_a_bank_waits_for_approval_and_suspension_works_at_once(admin: httpx.AsyncClient) -> None:
    neon = await officer(admin, "NEON", approved=False)
    assert (await neon.get("/api/auth/me")).json()["bank_status"] == "WAITING"
    assert (await neon.get("/api/cases")).status_code == 403
    await admin.post("/api/admin/banks/NEON/approve")
    assert (await neon.get("/api/cases")).status_code == 200
    await admin.post("/api/admin/banks/NEON/suspend")
    assert (await neon.get("/api/cases")).status_code == 403
    assert (await neon.get("/api/auth/me")).json()["bank_status"] == "SUSPENDED"


async def test_signing_in_and_up(admin: httpx.AsyncClient) -> None:
    neon = await officer(admin, "NEON")
    for email in ("neon@bank.test", "nobody@bank.test"):
        answer = await neon.post("/api/auth/sign-in", json={"email": email, "password": "wrong-password"})
        assert (answer.status_code, answer.json()["detail"]) == (401, "The email or password is wrong.")
    again = {"bank": "NEON", "name": "Second", "email": "second@bank.test", "password": PASSWORD}
    assert (await browser().post("/api/auth/sign-up", json=again)).status_code == 409
    assert (
        await browser().post("/api/auth/sign-up", json=again | {"bank": "SKY", "password": "short"})
    ).status_code == 422
    assert (await neon.post("/api/auth/sign-out")).status_code == 204
    assert (await neon.get("/api/auth/me")).status_code == 401


async def test_an_officer_is_not_an_admin(admin: httpx.AsyncClient) -> None:
    neon = await officer(admin, "NEON")
    for path in ("overview", "banks", "activity", "costs"):
        assert (await neon.get(f"/api/admin/{path}")).status_code == 403
    assert (await neon.post("/api/admin/banks/NEON/approve")).status_code == 403
    assert (await admin.get("/api/notices")).status_code == 403


async def test_a_case_that_does_not_concern_a_bank_does_not_exist_for_it(admin: httpx.AsyncClient) -> None:
    case_id = await theft()
    harbour = await officer(admin, "OHB")
    assert (await harbour.get("/api/cases")).json() == []
    assert (await harbour.get("/api/freezes")).json() == []
    answers = [await harbour.get(f"/api/cases/{i}") for i in (case_id, uuid4())]
    assert [a.status_code for a in answers] == [404, 404]
    assert answers[0].json() == answers[1].json()


async def test_a_bank_on_the_path_sees_its_own_part_only(admin: httpx.AsyncClient) -> None:
    case_id = await theft()
    neon = await officer(admin, "NEON")
    answer = await neon.get(f"/api/cases/{case_id}")
    case = answer.json()
    for private in ("Rahima", "01700000000", "BC-1001", "DW-3003", "about ••03", "We hold it"):
        assert private not in answer.text, private
    assert case["viewer"] == "path_bank"
    assert case["summary"] == "Money went from ••01 to NB-2002."
    assert case["messages"] == []
    assert [d["subject"] for d in case["decisions"]] == ["NB-2002"]
    assert case["unsure"] == ["Doubt about NB-2002"]
    assert next(s for s in case["steps"] if s["kind"] == "message")["caller_words_hidden"]
    assert case["urgent"] == ["A temporary freeze of 40,000 Tk ends soon", "10,000 Tk of stolen money is not held"]
    assert (await neon.get(f"/api/files/F-1?case_id={case_id}")).status_code == 404


async def test_the_callers_bank_reads_the_caller(admin: httpx.AsyncClient) -> None:
    case_id = await theft()
    bcb = await officer(admin, "BCB")
    case = (await bcb.get(f"/api/cases/{case_id}")).json()
    assert case["viewer"] == "caller_bank"
    assert SECRET in case["messages"][0]["text"]
    assert case["messages"][0]["files"] == [{"id": "F-1", "name": "gd.pdf"}]
    assert case["report_to_bank"] == f"{SECRET}. Held at ••02."
    assert case["decisions"] == []  # both are about other banks' customers
    file = await bcb.get(f"/api/files/F-1?case_id={case_id}")
    assert (file.status_code, file.headers["content-type"]) == (200, "application/pdf")


async def test_two_callers_of_two_banks_stay_apart(admin: httpx.AsyncClient) -> None:
    case_id = await theft(callers=("BCB", "NEON"))
    neon = await officer(admin, "NEON")
    case = (await neon.get(f"/api/cases/{case_id}")).json()
    assert [m["customer_name"] for m in case["messages"]] == ["Rahima of NEON"]
    told = [s["result"] for s in case["steps"] if s["kind"] == "message"]
    assert sorted(told) == ["", f"{SECRET} NEON"]
    assert (await neon.get(f"/api/files/F-1?case_id={case_id}")).status_code == 404


async def test_the_admin_runs_the_service_without_the_callers_words(admin: httpx.AsyncClient) -> None:
    case_id = await theft()
    case = await admin.get(f"/api/cases/{case_id}")
    assert case.json()["viewer"] == "admin"
    assert len(case.json()["decisions"]) == 2
    assert SECRET not in case.json()["steps"][0]["result"] and case.json()["messages"] == []
    activity = await admin.get("/api/admin/activity")
    assert SECRET not in activity.text and any(item["failed"] for item in activity.json())
    overview = (await admin.get("/api/admin/overview?run_id=")).json()
    assert (overview["open_cases"], overview["failures"], overview["money"]["held"]) == (1, 1, 40_000)
    banks = {b["id"]: b for b in (await admin.get("/api/admin/banks")).json()}
    assert list(banks) == [b.value for b in Bank]
    assert (banks["NEON"]["cases"], banks["NEON"]["failures"], banks["OHB"]["cases"]) == (1, 1, 0)
    costs = (await admin.get("/api/admin/costs")).json()
    assert costs["total_usd"] == pytest.approx(0.01) and costs["by_job"][0]["name"] == "read_message"


async def test_a_link_to_a_case_of_others_can_not_be_opened(admin: httpx.AsyncClient) -> None:
    first, second = await theft(), await theft()
    async with new_session() as session, session.begin():
        session.add(CaseLink(case_id=first, other_case_id=second, account_id="NB-2002"))
    neon = await officer(admin, "NEON")
    for mine, other in ((first, second), (second, first)):  # one row, true for both
        [link] = (await neon.get(f"/api/cases/{mine}")).json()["links"]
        assert (link["case_id"], link["account"], link["can_open"]) == (str(other), "NB-2002", True)


async def test_an_officer_corrects_a_decision_once(admin: httpx.AsyncClient) -> None:
    case_id = await theft()
    neon, doel = await officer(admin, "NEON"), await officer(admin, "DOEL")
    [decision] = (await neon.get(f"/api/cases/{case_id}")).json()["decisions"]
    url, body = f"/api/decisions/{decision['id']}/corrections", {"reason": "This is a well known shop."}
    assert decision["can_correct"]
    assert (await doel.post(url, json=body)).status_code == 404
    assert (await neon.post(url, json={"reason": "no"})).status_code == 422
    assert [(await neon.post(url, json=body)).status_code for _ in range(2)] == [204, 409]
    [decision] = (await neon.get(f"/api/cases/{case_id}")).json()["decisions"]
    assert decision["correction"]["by"] == "NEON officer" and not decision["can_correct"]


async def test_an_admin_can_stop_learning_from_a_correction(admin: httpx.AsyncClient) -> None:
    case_id = await theft()
    neon = await officer(admin, "NEON")
    [decision] = (await neon.get(f"/api/cases/{case_id}")).json()["decisions"]
    await neon.post(f"/api/decisions/{decision['id']}/corrections", json={"reason": "This is a well known shop."})
    [row] = (await admin.get("/api/admin/corrections")).json()
    assert row["officer"] == "NEON officer" and row["learning"]
    async with new_session() as session:
        [learned] = await _corrections(session)
        assert learned.officer and learned.points.keys() == set(learned.signal_names)
    url = f"/api/admin/corrections/{row['id']}/learning"
    assert (await neon.put(url, json={"learning": False})).status_code == 403
    assert (await admin.put(url, json={"learning": False})).status_code == 204
    async with new_session() as session:
        assert await _corrections(session) == []
    assert (await admin.put(url, json={"learning": True})).status_code == 204
    async with new_session() as session:
        assert len(await _corrections(session)) == 1


async def test_notices_belong_to_their_bank(admin: httpx.AsyncClient) -> None:
    neon, bcb = await officer(admin, "NEON"), await officer(admin, "BCB")
    await neon.post("/api/notices", json={"title": "Hours", "body": "We close at 2 PM."})
    [notice] = (await neon.get("/api/notices")).json()
    assert (await bcb.get("/api/notices")).json() == []
    assert (await bcb.delete(f"/api/notices/{notice['id']}")).status_code == 404
    new = {"title": "Hours", "body": "We close at 4 PM."}
    assert (await neon.put(f"/api/notices/{notice['id']}", json=new)).status_code == 204
    [changed] = (await neon.get("/api/notices")).json()
    assert changed["body"] == "We close at 4 PM."
    assert (await neon.delete(f"/api/notices/{changed['id']}")).status_code == 204
    assert (await neon.get("/api/notices")).json() == []


async def test_a_bank_reads_its_own_documents_and_the_citys(admin: httpx.AsyncClient) -> None:
    async with new_session() as session, session.begin():
        for name, issuer in (("NB-1", "NEON"), ("CN-1", "CITY"), ("BC-1", "BCB"), ("FC-1", "Somebody Else")):
            session.add(
                Document(id=name, issuer=issuer, title=name, text="Words", pdf=b"%PDF" if name == "NB-1" else None)
            )
    neon = await officer(admin, "NEON")
    rows = (await neon.get("/api/documents")).json()
    assert {(r["id"], r["has_pdf"]) for r in rows} == {("NB-1", True), ("CN-1", False)}
    assert (await neon.get("/api/documents/NB-1/pdf")).content == b"%PDF"
    assert (await neon.get("/api/documents/CN-1")).json()["text"] == "Words"
    for path in ("BC-1", "FC-1", "BC-1/pdf", "CN-1/pdf"):
        assert (await neon.get(f"/api/documents/{path}")).status_code == 404
    assert len((await admin.get("/api/documents")).json()) == 4


async def test_the_admin_may_have_a_plain_name_but_an_officer_needs_an_email(
    admin: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADMIN_EMAIL", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "8-letter")
    get_settings.cache_clear()
    await set_up()
    async with browser() as client:
        answer = await client.post("/api/auth/sign-in", json={"email": " Admin ", "password": "8-letter"})
        assert answer.json()["role"] == "ADMIN"
        form = {"bank": "BCB", "name": "Officer", "email": "officer", "password": PASSWORD}
        assert (await client.post("/api/auth/sign-up", json=form)).status_code == 422
