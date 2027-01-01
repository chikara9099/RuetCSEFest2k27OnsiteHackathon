import asyncio
from datetime import date, datetime, time
from io import BytesIO

from PIL import Image

from app.brain.llm import Gateway
from app.brain.llm.models import Model
from app.brain.llm.openai_caller import BadAnswer, RawAnswer
from app.brain.llm.store import MemoryStore
from app.brain.pages import MOST_PAGES, pdf_to_pictures
from app.brain.proof import Proof, check_file
from app.brain.read_file import FileClaims, FileKind, read_date, read_file, read_time
from app.contracts.city import AccountTransfer

AT = datetime.fromisoformat("2027-01-01T22:54:30+06:00")
RECORDS = [
    AccountTransfer(ref="TX-1000001", at=AT, dir="OUT", amount=35_000, other="SK-5000"),
    AccountTransfer(ref="TX-1000002", at=AT, dir="OUT", amount=900, other="BC-6000"),
]


def claims(**changes: object) -> FileClaims:
    values: dict[str, object] = dict(
        kind=FileKind.SMS,
        transfer="TX-1000001",
        from_account="BC-1000",
        to_account="SK-5000",
        amount=35_000,
        date_written="01/01/2027",
        time_written="10:54 PM",
        hard_to_read=False,
        gives_orders=False,
        summary="An SMS about a payment.",
    )
    return FileClaims.model_validate(values | changes)


def pdf(pages: int = 1, color: str = "white") -> bytes:
    saved = BytesIO()
    first, *rest = [Image.new("RGB", (200, 300), color) for _ in range(pages)]
    first.save(saved, "PDF", save_all=True, append_images=rest)
    return saved.getvalue()


class OneModel:
    def __init__(self, value: FileClaims | None) -> None:
        self.value = value
        self.seen: list[int] = []

    async def __call__(self, model: Model, system: str, user: str, answer: type, images: tuple) -> RawAnswer:
        self.seen.append(len(images))
        if self.value is None:
            raise BadAnswer("no")
        return RawAnswer(self.value, 10, 0, 10)


async def test_a_file_reaches_the_model_as_pictures_and_each_file_is_read_once() -> None:
    model = OneModel(claims())
    llm = Gateway(model, MemoryStore())
    for content in (pdf(2), pdf(2), pdf(2, "black")):
        assert (await read_file(content, llm)).claims
    assert model.seen == [2, 2]  # the repeated file came from the store, the black one did not


async def test_bad_files_and_missing_models_never_crash() -> None:
    model = OneModel(None)
    llm = Gateway(model, MemoryStore())
    for content in (b"", b"this is not a pdf", pdf()[:120]):
        reading = await read_file(content, llm)
        assert reading.claims is None and reading.unsure_about
    assert model.seen == []  # we don't pay a model to look at a broken file
    reading = await read_file(pdf(), llm)
    assert reading.claims is None and reading.unsure_about


async def test_many_files_at_once_and_a_very_long_file() -> None:
    results = await asyncio.gather(*(pdf_to_pictures(pdf(9)) for _ in range(6)))
    assert all(len(pictures) == MOST_PAGES for pictures in results)


async def test_ids_are_tidied_and_impossible_ids_are_dropped() -> None:
    llm = Gateway(OneModel(claims(transfer="tx-১০০০০০১", to_account="my friend")), MemoryStore())
    reading = await read_file(pdf(), llm)
    assert reading.claims and reading.claims.transfer == "TX-1000001"
    assert reading.claims.to_account is None and reading.unsure_about


def test_file_against_records() -> None:
    def proof(**changes: object) -> tuple[Proof, str | None]:
        result = check_file(claims(**changes), RECORDS, {"BC-1000"})
        return result.proof, result.ref

    assert proof() == (Proof.MATCHES, "TX-1000001")
    assert proof(to_account=None, time_written=None) == (Proof.MATCHES, "TX-1000001")
    assert proof(amount=95_000) == (Proof.DIFFERS, "TX-1000001")
    assert proof(to_account="SK-5001") == (Proof.DIFFERS, "TX-1000001")
    assert proof(time_written="10:54 AM") == (Proof.DIFFERS, "TX-1000001")
    assert proof(date_written="31/12/2026") == (Proof.DIFFERS, "TX-1000001")
    assert proof(from_account="BC-2000") == (Proof.DIFFERS, "TX-1000001")
    assert proof(transfer=None) == (Proof.LIKELY, "TX-1000001")
    assert proof(transfer="TX-1000007") == (Proof.LIKELY, "TX-1000001")
    assert proof(transfer=None, to_account=None, time_written=None) == (
        Proof.NOT_FOUND,
        None,
    )  # one detail is too little
    assert proof(transfer="TX-9999999", amount=5) == (Proof.NOT_FOUND, None)


def test_code_and_not_the_model_understands_dates_and_times() -> None:
    assert read_date("03/01/2027") == read_date("০৩/০১/২০২৭") == read_date("3-1-27") == read_date("2027-01-03")
    assert read_date("03/01/2027") == date(2027, 1, 3)
    assert read_date("30/02/2027") is read_date("yesterday") is read_date(None) is None
    assert read_time("09:35 PM") == read_time("২১:৩৫") == time(21, 35)
    assert read_time("12:05 am") == time(0, 5)
    assert read_time("25:10") is read_time(None) is None
