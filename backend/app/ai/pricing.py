"""What a model call costs: USD per million tokens, and a Usage that adds up across the steps of a turn."""

from dataclasses import dataclass

# model -> USD per MTok: input, output, cache write, cache read
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 5.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 2.5, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
}
UNKNOWN_MODEL_PRICED_AS = "claude-opus-5-5"
# Models that take fallbacks="default"
FALLBACK_MODELS = frozenset({"claude-opus-5-5", "claude-sonnet-5-5"})


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.model,
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_tokens + other.cache_read_tokens,
            self.cache_write_tokens + other.cache_write_tokens,
        )

    @property
    def cost_usd(self) -> float:
        """An unknown model is priced as claude-opus-5-5, the dearest, so the budget guard errs high."""
        price_in, price_out, price_write, price_read = PRICES.get(self.model, PRICES[UNKNOWN_MODEL_PRICED_AS])
        return (
            self.input_tokens * price_in
            + self.output_tokens * price_out
            + self.cache_write_tokens * price_write
            + self.cache_read_tokens * price_read
        ) / 1_000_000
