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


def _masked(value: Any) -> Any:
    """Masks inside lists and dicts too. Anything that is not plain data is logged as masked text."""
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, dict):
        return {mask_phones(str(key)): _masked(inner) for key, inner in value.items()}
    if isinstance(value, list | tuple):
        return [_masked(inner) for inner in value]
    return mask_phones(str(value))


def _mask(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    return {key: _masked(value) for key, value in event.items()}


def _masked_record(*args: Any, **kwargs: Any) -> logging.LogRecord:
    """For the logs of libraries, such as the web server's report of an error."""
    record = logging.LogRecord(*args, **kwargs)
    if isinstance(record.args, tuple):
        # The web server's access log needs its arguments one by one, so we can't join them into the message.
        record.args = tuple(_masked(value) for value in record.args)
    elif record.args:
        record.args = {key: _masked(value) for key, value in record.args.items()}
    record.msg = mask_phones(str(record.msg))
    if record.exc_info and record.exc_info[0]:
        record.exc_text = mask_phones(logging.Formatter().formatException(record.exc_info))
    return record


def set_up_logs() -> None:
    logging.setLogRecordFactory(_masked_record)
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
