"""Which model does which work, and what it costs. Prices are dollars per million tokens, 1 January 2027."""

from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    SMALL = "small"  # reading and writing: many calls
    FILES = "files"  # reading pictures: the small model takes the sign ৳ for the digit ৮
    LARGE = "large"  # close calls and new bank rules: few calls


@dataclass(frozen=True)
class Model:
    name: str
    effort: str
    input_price: float
    cached_price: float
    output_price: float

    def cost(self, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
        fresh = input_tokens - cached_tokens
        total = fresh * self.input_price + cached_tokens * self.cached_price + output_tokens * self.output_price
        return total / 1_000_000


LUNA = Model("gpt-6-luna", "none", 0.10, 0.01, 0.50)
TERRA = Model("gpt-6.1-terra", "low", 1.00, 0.05, 5.00)
SOL = Model("gpt-6.2-sol", "medium", 2.00, 0.10, 10.00)
ASTRA = Model("gpt-6.3-astra", "medium", 8.00, 0.40, 40.00)

# The first model answers. The second one steps in when the first is slow or fails.
CHAIN: dict[Role, tuple[Model, Model]] = {
    Role.SMALL: (LUNA, TERRA),
    Role.FILES: (TERRA, SOL),
    Role.LARGE: (SOL, ASTRA),
}
