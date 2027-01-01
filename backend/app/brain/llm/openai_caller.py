"""The only code that talks to OpenAI."""

from base64 import b64encode
from dataclasses import dataclass
from typing import Any, Protocol

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.brain.llm.models import Model


class BadAnswer(Exception):
    """The model refused, was cut off, or did not fit the type we asked for."""


@dataclass(frozen=True)
class RawAnswer:
    value: BaseModel
    input_tokens: int
    cached_tokens: int
    output_tokens: int


class Caller(Protocol):
    async def __call__(
        self, model: Model, system: str, user: str, answer: type[BaseModel], images: tuple[bytes, ...]
    ) -> RawAnswer: ...


def openai_caller(api_key: str) -> Caller:
    client = AsyncOpenAI(api_key=api_key, max_retries=0)  # the gateway decides about second tries

    async def call(
        model: Model, system: str, user: str, answer: type[BaseModel], images: tuple[bytes, ...]
    ) -> RawAnswer:
        content: Any = [{"type": "input_text", "text": user}]
        for image in images:
            url = f"data:image/png;base64,{b64encode(image).decode()}"
            content.append({"type": "input_image", "image_url": url, "detail": "high"})
        reasoning: Any = {"effort": model.effort}
        response = await client.responses.parse(
            model=model.name,
            input=[{"role": "system", "content": system}, {"role": "user", "content": content}],
            text_format=answer,
            reasoning=reasoning,
            store=False,
        )
        if response.status != "completed" or response.output_parsed is None or response.usage is None:
            raise BadAnswer(f"status {response.status}, no usable answer")
        usage = response.usage
        return RawAnswer(
            value=response.output_parsed,
            input_tokens=usage.input_tokens,
            cached_tokens=usage.input_tokens_details.cached_tokens,
            output_tokens=usage.output_tokens,
        )

    return call
