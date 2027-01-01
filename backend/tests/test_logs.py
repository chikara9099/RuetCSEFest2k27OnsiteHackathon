import logging

import pytest
import structlog

from app.logs import mask_phones, set_up_logs


@pytest.mark.parametrize("phone", ["01712345678", "01712-345678", "+8801712345678", "০১৭১২৩৪৫৬৭৮", "01XXX-110234"])
def test_phone_numbers_are_masked(phone: str) -> None:
    assert mask_phones(f"call {phone} now") == "call [phone] now"


def test_ids_stay_readable() -> None:
    line = "TX-7043816 in BC-1029 at 2027-01-01T23:10:00+06:00"
    assert mask_phones(line) == line


def test_logs_of_libraries_and_nested_values_are_masked(capsys: pytest.CaptureFixture[str]) -> None:
    before = logging.getLogRecordFactory()
    set_up_logs()
    handler = logging.StreamHandler()
    server = logging.getLogger("some.library")
    server.addHandler(handler)
    try:
        structlog.get_logger().info("nested", values=["01712345678", {"01712345678": ("01712345678",)}])
        server.error("call %s, %d times", "01712-345678", 2)
        try:
            raise ValueError("01712-345678")
        except ValueError:
            server.exception("it failed")
    finally:
        server.removeHandler(handler)
        logging.setLogRecordFactory(before)
        structlog.reset_defaults()
    shown = "".join(capsys.readouterr())
    assert shown.count("[phone]") == 6 and "call [phone], 2 times" in shown
    assert "345678" not in shown
