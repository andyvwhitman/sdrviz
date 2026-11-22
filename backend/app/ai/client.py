"""The Anthropic client: the only place the SDK is imported."""

from ..config import Settings


def make_client(settings: Settings):
    """An `anthropic.AsyncAnthropic`, or None when there is no key."""
    if settings.anthropic_api_key is None:
        return None
    import anthropic  # imported here so a server without a key never loads the SDK

    return anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key.get_secret_value(),
        timeout=anthropic.Timeout(120, connect=5),
        max_retries=2,
    )


def classify_error(exc: BaseException) -> tuple[str, str]:
    """Map an SDK exception to a (ChatEvent error code, plain sentence). Never carries the upstream body or a key."""
    import anthropic

    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return "bad_api_key", "The Anthropic API key was rejected."
    if isinstance(exc, (anthropic.RateLimitError, anthropic.OverloadedError)):
        return "upstream_busy", "Claude is busy. Try again in a minute."
    if isinstance(exc, anthropic.APITimeoutError):
        return "upstream_error", "Claude took too long to answer. Try again."
    if isinstance(exc, anthropic.APIConnectionError):
        return "upstream_error", "Could not reach Claude. Try again."
    if isinstance(exc, anthropic.APIStatusError):
        return "upstream_error", "Claude is unavailable. Try again."
    return "upstream_error", "Claude returned an unusable answer. Try again."
