"""The LLM gateway. No other module may import `openai`.

ask() gives a typed answer or raises LlmUnavailable. It tries a cheap model first, asks a second one when the
first is slow or fails, never pays twice for the same question, and records the cost of every call.
"""

from app.brain.llm.gateway import Gateway, LlmUnavailable, Role

__all__ = ["Gateway", "LlmUnavailable", "Role"]
