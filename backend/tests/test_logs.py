import pytest

from app.logs import mask_phones


@pytest.mark.parametrize("phone", ["01712345678", "01712-345678", "+8801712345678", "০১৭১২৩৪৫৬৭৮", "01XXX-110234"])
def test_phone_numbers_are_masked(phone: str) -> None:
    assert mask_phones(f"call {phone} now") == "call [phone] now"


def test_ids_stay_readable() -> None:
    line = "TX-7043816 in BC-1029 at 2027-01-01T23:10:00+06:00"
    assert mask_phones(line) == line
