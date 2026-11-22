"""What data exists and how fresh it is (lane Q)."""

from datetime import datetime, timedelta

from sqlmodel import Session, func, select

from ..nodes.models import Node
from ..recordings.models import Recording
from ..timeutil import TZ, local_iso
from ..transit import TransitService

STATES = ("done", "empty", "pending", "failed")


def system_status(session: Session, transit: TransitService | None, now: datetime) -> dict:
    by_state = dict(
        session.exec(select(Recording.transcript_state, func.count()).group_by(Recording.transcript_state)).all()
    )
    first, latest = session.exec(select(func.min(Recording.started_at), func.max(Recording.started_at))).one()
    last_24h = session.exec(select(func.count()).where(Recording.started_at >= now - timedelta(hours=24))).one()
    nodes = session.exec(select(Node).where(Node.status != "REVOKED").order_by(Node.number)).all()
    agencies = list(dict.fromkeys(c.agency for c in transit.configs.values() if c.enabled)) if transit else []
    return {
        "now": local_iso(now),
        "timezone": str(TZ),
        "recording_since": local_iso(first) if first else None,
        "latest_recording": local_iso(latest) if latest else None,
        "recordings": {"total": sum(by_state.values()), **{state: by_state.get(state, 0) for state in STATES}},
        "last_24h": last_24h,
        "nodes": [
            {"id": n.id, "name": n.name, "last_seen": local_iso(n.last_seen) if n.last_seen else None} for n in nodes
        ],
        "transit_sources": agencies,
    }
