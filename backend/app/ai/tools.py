"""The tool registry as Anthropic tool definitions."""

from ..queries.registry import TOOLS


def anthropic_tools() -> list[dict]:
    """[{"name", "description", "input_schema", "strict": True}] sorted so the prompt-cache prefix is stable."""
    return [
        {"name": tool.name, "description": tool.description, "input_schema": tool.input_schema, "strict": True}
        for tool in sorted(TOOLS.values(), key=lambda t: t.name)
    ]
