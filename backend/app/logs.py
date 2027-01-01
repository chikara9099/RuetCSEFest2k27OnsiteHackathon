"""Logs hold ids, never what a caller wrote. A phone number that slips in anyway is masked."""

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_DIGIT = "[0-9০-৯]"
# 01712-345678, +8801712345678, ০১৭১২৩৪৫৬৭৮ and the city's own 01XXX-110234
_PHONE = re.compile(rf"(?<![\w-])(?:\+?(?:88|৮৮))?(?:0|০)(?:1|১)(?:{_DIGIT}|X){{3}}[- ]?{_DIGIT}{{6}}(?!{_DIGIT})")


def mask_phones(text: str) -> str:
    return _PHONE.sub("[phone]", text)


def _mask(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    return {key: mask_phones(value) if isinstance(value, str) else value for key, value in event.items()}


def set_up_logs() -> None:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.format_exc_info,
            _mask,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ]
    )
