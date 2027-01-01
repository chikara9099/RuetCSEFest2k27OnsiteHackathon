import pytest

from app.brain.amounts import find_amounts


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("amar 85 hajar taka nai", [85_000]),
        ("42 hajar 5 sho taka", [42_500]),
        ("1,30,000 taka pathaisi", [130_000]),
        ("1 lakh 20 hajar", [120_000]),
        ("১২ হাজার টাকা", [12_000]),
        ("৪,৫০০ টাকা", [4_500]),
        ("lost 12k today", [12_000]),
        ("2 lakh jitsi, 12 hajar dilam", [200_000, 12_000]),
        ("raat 11:45 e 300 tk gese", [300]),
        ("account BC-1029 ref TX-7043816", []),
        ("amar boyosh 65", []),
        ("2.5 lakh", [250_000]),
    ],
)
def test_amounts(text: str, expected: list[int]) -> None:
    assert find_amounts(text) == expected
