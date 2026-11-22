"""A temp database with the channel map and one node, for the query-layer tests."""

from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session

from app.db import create_schema, make_engine, make_readonly_engine
from app.models import Assignment, Feed, Frequency
from app.nodes.models import Node

NOW = datetime(2026, 11, 22, 19, 5, 9, tzinfo=UTC)  # 14:05:09 Eastern

CHANNELS = [  # id, label, MHz, AAR channel, railroad, use, line
    ("amtk-k-tower", "K TOWER", 160.29, 12, "Amtrak", "terminal", "NEC"),
    ("amtk-wash-term", "WASH TERM", 161.1, 22, "Amtrak", "terminal", "NEC"),
    ("csx-road", "CSX ROAD", 160.41, 8, "CSX", "road", "RF&P"),
]


def make_db(tmp_path: Path):
    """(engine, read-only engine) on a fresh database with three frequencies, node n1 and a feed named SDR-01."""
    path = tmp_path / "q.sqlite"
    engine = make_engine(path)
    create_schema(engine)
    with Session(engine) as session:
        for id, label, mhz, aar, railroad, use, line in CHANNELS:
            session.add(
                Frequency(id=id, label=label, freq_mhz=mhz, aar_channel=aar, railroad=railroad, use=use, line=line)
            )
        session.add(
            Feed(id="node-1", name="SDR-01", lat=38.9, lon=-77.0, coverage_radius_km=30, hears=["amtk-k-tower"])
        )
        session.add(Assignment(frequency_id="amtk-k-tower", feed_id="node-1"))
        session.add(Node(id="n1", number=1, name="SDR-01", lat=38.9, lon=-77.0, created_at=NOW, last_seen=NOW))
        session.commit()
    return engine, make_readonly_engine(path)
