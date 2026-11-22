"""AiService: the client, budget, limits and locks, built once in Runtime (lanes A and B fill it in)."""

from sqlalchemy.engine import Engine

from ..config import Settings
from .client import make_client


class AiService:
    def __init__(self, settings: Settings, db: Engine, client=None):
        """`client` is injected by tests; otherwise it is built from the key, and is None without one."""
        self.settings = settings
        self.db = db
        self.client = client if client is not None else make_client(settings)

    @property
    def enabled(self) -> bool:
        return self.client is not None

    def start(self) -> None:
        """Called from Runtime.start() on the running loop: background tasks (the digest refresh) start here."""

    async def stop(self) -> None:
        """Called from Runtime.stop(): cancel tasks, close the client."""
        if self.client is not None:
            await self.client.close()
