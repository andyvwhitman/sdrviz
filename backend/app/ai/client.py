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
