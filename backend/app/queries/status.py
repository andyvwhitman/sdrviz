"""What data exists and how fresh it is (lane Q)."""

from datetime import datetime

from sqlmodel import Session

from ..transit import TransitService


def system_status(session: Session, transit: TransitService | None, now: datetime) -> dict:
    raise NotImplementedError("lane Q")
