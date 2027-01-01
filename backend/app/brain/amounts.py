"""Reads amounts of Taka in Bangla, Banglish and English without AI.

"85 hajar", "42 hajar 5 sho", "1,30,000", "2 lakh", "১২ হাজার", "12k"
"""

import re

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_UNITS = {
    100_000: r"lakhs?|lacs?|lokkho|লাখ|লক্ষ",
    1_000: r"hajar|hazar|hajer|thousand|k|হাজার",
    100: r"sho|shoto|hundred|শত|শো|শ",
}
_MONEY = r"taka|tk|bdt|টাকা|৳"
_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_PART = re.compile(rf"({_NUMBER})\s*(?:({'|'.join(_UNITS.values())})(?!\w))?\s*((?:{_MONEY})(?!\w))?", re.IGNORECASE)
_ID = re.compile(r"\b[A-Z]{2,3}-\d+\b")
_TIME = re.compile(r"\b\d{1,2}[:.]\d{2}\b(?!\s*(?:lakh|hajar|k))", re.IGNORECASE)


def _unit(word: str) -> int:
    return next(size for size, pattern in _UNITS.items() if re.fullmatch(pattern, word, re.IGNORECASE))


def find_amounts(text: str) -> list[int]:
    """Every amount in the text, in order. A bare number counts only from 500 up, so times and ages don't."""
    clean = _TIME.sub(" ", _ID.sub(" ", text.translate(_BANGLA_DIGITS)))
    amounts: list[int] = []
    last_unit, last_end = 0, -1
    for match in _PART.finditer(clean):
        number, word, money = match.groups()
        unit = _unit(word) if word else 1
        value = round(float(number.replace(",", "")) * unit)
        # "42 hajar 5 sho" is one amount: a smaller unit that follows directly
        if last_unit > unit and word and not clean[last_end : match.start()].strip():
            amounts[-1] += value
        elif word or money or value >= 500:
            amounts.append(value)
        else:
            continue
        last_unit, last_end = (0 if money else unit), match.end()
    return [a for a in amounts if a > 0]
