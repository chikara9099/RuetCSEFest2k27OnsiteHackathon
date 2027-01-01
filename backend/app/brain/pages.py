"""Turns a PDF into pictures of its pages.

We always look at the picture and never at a hidden text layer: the LLM must see what a person would see.
"""

import asyncio
from io import BytesIO
from threading import Lock

import pypdfium2

MOST_PAGES = 4
LONGEST_SIDE = 1_600  # pixels: enough for small print, and cheap enough to send
MOST_BYTES = 15_000_000

_one_at_a_time = Lock()  # pdfium must not be used by two threads at once


class BadFile(Exception):
    """The file is empty, too big, or not a PDF."""


def _render(content: bytes) -> tuple[bytes, ...]:
    if not content or len(content) > MOST_BYTES:
        raise BadFile("empty or too big")
    with _one_at_a_time:
        try:
            document = pypdfium2.PdfDocument(content)
            try:
                pictures = []
                for number in range(min(len(document), MOST_PAGES)):
                    page = document[number]
                    picture = page.render(scale=LONGEST_SIDE / max(page.get_size())).to_pil()
                    saved = BytesIO()
                    picture.convert("RGB").save(saved, "PNG")
                    pictures.append(saved.getvalue())
            finally:
                document.close()
        except (pypdfium2.PdfiumError, ZeroDivisionError) as problem:
            raise BadFile("not a readable PDF") from problem
    if not pictures:
        raise BadFile("no pages")
    return tuple(pictures)


async def pdf_to_pictures(content: bytes) -> tuple[bytes, ...]:
    return await asyncio.to_thread(_render, content)
