"""Fetch and simplify state lines and major cities for the map (docs/sprint-8/additions.md, A1).

Source: Natural Earth (public domain), the GeoJSON copies in github.com/nvkelso/natural-earth-vector.

* ``states.geojson``: US state lines (1:10m admin-1 lines), the US land border (1:10m admin-0 land
  boundaries), the continental coastline (1:50m, drawn only at national zoom), and one label point per
  state and DC (1:50m admin-1 polygons). Lines are Douglas-Peucker simplified.
* ``cities.geojson``: US populated places with a ``tier``: 1 for 1,000,000 people or more, 2 for 250,000
  or more, 3 for 50,000 or more inside the corridor box widened by half a degree.

Standard library only. Run from the repo root:

    python3 tools/fetch_borders.py            # download (cached) + build
    python3 tools/fetch_borders.py --refresh  # download again
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_geo import OUT_DIR, REPO, simplify, to_lonlat, to_xy  # noqa: E402

SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/{}.geojson"
CACHE_DIR = Path(tempfile.gettempdir()) / "sdrviz-naturalearth"
ATTRIBUTION = "Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com (public domain)."

# continental US, for the coastline (the national view fits the lower 48)
CONUS = (-125.5, 24.0, -66.5, 49.6)
# the corridor box of tools/fetch_geo.py widened by half a degree, for tier-3 cities
CORRIDOR = (-78.0, 38.0, -75.55, 40.1)
# metres; state lines keep the Potomac and the Mason-Dixon recognisable at corridor zoom
TOLERANCE_M = {"state": 180.0, "border": 300.0, "coast": 2500.0}
TIERS = ((1, 1_000_000), (2, 250_000), (3, 50_000))
SIZE_BUDGET = 250 * 1024


def source(name: str, refresh: bool) -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{name}.geojson"
    if refresh or not path.exists():
        print(f"  downloading {name}")
        request = urllib.request.Request(SOURCE.format(name), headers={"User-Agent": "sdrviz-map-tools"})
        with urllib.request.urlopen(request, timeout=120) as response:
            path.write_bytes(response.read())
    return json.loads(path.read_text(encoding="utf-8"))


def parts(geometry: dict) -> list[list[list[float]]]:
    """The lines of a LineString or MultiLineString."""
    if geometry["type"] == "LineString":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiLineString":
        return geometry["coordinates"]
    return []


def inside(lon: float, lat: float, box: tuple[float, float, float, float]) -> bool:
    west, south, east, north = box
    return west <= lon <= east and south <= lat <= north


def clip_runs(line: list[list[float]], box: tuple[float, float, float, float]) -> list[list[list[float]]]:
    """The stretches of a line whose points fall inside the box (coarse: good enough for a coastline)."""
    runs, run = [], []
    for lon, lat in line:
        if inside(lon, lat, box):
            run.append([lon, lat])
        elif run:
            runs.append(run)
            run = []
    if run:
        runs.append(run)
    return [r for r in runs if len(r) > 1]


def simplified(kind: str, line: list[list[float]]) -> list[list[float]]:
    points = simplify([to_xy(lon, lat) for lon, lat in line], TOLERANCE_M[kind])
    return [to_lonlat(x, y) for x, y in points] if len(points) > 1 else []


def multiline(kind: str, lines: list[list[list[float]]]) -> dict:
    """One feature per kind: hundreds of small features would cost more in JSON than their points."""
    kept = [line for line in (simplified(kind, raw) for raw in lines) if line]
    geometry = {"type": "MultiLineString", "coordinates": kept}
    return {"type": "Feature", "properties": {"kind": kind}, "geometry": geometry}


def state_lines(refresh: bool) -> list[dict]:
    states, border, coast = [], [], []
    for f in source("ne_10m_admin_1_states_provinces_lines", refresh)["features"]:
        if f["properties"].get("ADM0_A3") == "USA":
            states += parts(f["geometry"])
    for f in source("ne_10m_admin_0_boundary_lines_land", refresh)["features"]:
        p = f["properties"]
        if "United States of America" in (p.get("ADM0_LEFT"), p.get("ADM0_RIGHT")):
            border += parts(f["geometry"])
    for f in source("ne_50m_coastline", refresh)["features"]:
        for line in parts(f["geometry"]):
            coast += clip_runs(line, CONUS)
    return [multiline("state", states), multiline("border", border), multiline("coast", coast)]


def state_labels(refresh: bool) -> list[dict]:
    labels = []
    for f in source("ne_50m_admin_1_states_provinces", refresh)["features"]:
        p = f["properties"]
        if p.get("adm0_a3") != "USA" or not p.get("postal"):
            continue
        lon, lat = round(p["longitude"], 3), round(p["latitude"], 3)
        properties = {"kind": "label", "code": p["postal"], "name": p["name"]}
        point = {"type": "Point", "coordinates": [lon, lat]}
        labels.append({"type": "Feature", "properties": properties, "geometry": point})
    return sorted(labels, key=lambda f: f["properties"]["code"])


def tier_of(pop: int, lon: float, lat: float) -> int | None:
    for tier, floor in TIERS:
        if pop >= floor and (tier < 3 or inside(lon, lat, CORRIDOR)):
            return tier
    return None


def clean_name(name: str) -> str:
    """'Washington, D.C.' -> 'Washington', 'Ft.  Worth' -> 'Fort Worth'; the map labels are short."""
    name = re.sub(r"\s+", " ", re.sub(r",.*$", "", name)).strip()
    return re.sub(r"^Ft\. ", "Fort ", name)


def cities(refresh: bool) -> list[dict]:
    found = []
    for f in source("ne_10m_populated_places_simple", refresh)["features"]:
        p = f["properties"]
        if p.get("adm0_a3") != "USA":
            continue
        lon, lat, pop = p["longitude"], p["latitude"], int(p.get("pop_max") or 0)
        tier = tier_of(pop, lon, lat)
        if tier is None:
            continue
        found.append({
            "type": "Feature",
            "properties": {"name": clean_name(p["name"]), "state": p.get("adm1name") or "", "pop": pop, "tier": tier},
            "geometry": {"type": "Point", "coordinates": [round(lon, 4), round(lat, 4)]},
        })
    return sorted(found, key=lambda f: -f["properties"]["pop"])


def write(name: str, features: list[dict], note: str) -> int:
    collection = {
        "type": "FeatureCollection",
        "attribution": ATTRIBUTION,
        "license": "public domain",
        "generator": "tools/fetch_borders.py",
        "note": note,
        "features": features,
    }
    text = json.dumps(collection, separators=(",", ":"), ensure_ascii=False)
    path = OUT_DIR / f"{name}.geojson"
    path.write_text(text, encoding="utf-8")
    print(f"  wrote {path.relative_to(REPO)}: {len(features)} features, {len(text) / 1024:.0f} KB")
    return len(text)


SECTION = "## Natural Earth"


def write_attribution() -> None:
    """Replace (or add) the Natural Earth section of ATTRIBUTION.md; tools/fetch_geo.py keeps it on a rewrite."""
    path = OUT_DIR / "ATTRIBUTION.md"
    text = path.read_text(encoding="utf-8") if path.exists() else "# Map geometry attribution\n"
    head = text.split(SECTION)[0].rstrip() + "\n\n"
    path.write_text(
        head + f"{SECTION}\n\n"
        "`states.geojson` (state lines, the US land border, the continental coastline, state label points) and "
        "`cities.geojson` are made with Natural Earth, which is in the public domain: "
        "<https://www.naturalearthdata.com>. "
        "No on-screen credit is required.\n\n"
        f"`python3 tools/fetch_borders.py` simplified the lines ({TOLERANCE_M['state']:.0f} m states, "
        f"{TOLERANCE_M['border']:.0f} m land border, {TOLERANCE_M['coast']:.0f} m coast) and kept cities of 1,000,000 "
        "people or more (tier 1), 250,000 or more (tier 2) and, near the corridor, 50,000 or more (tier 3).\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refresh", action="store_true", help="download the sources again")
    args = parser.parse_args()
    lines, labels = state_lines(args.refresh), state_labels(args.refresh)
    note = "Three MultiLineStrings (kind state, border, coast) and a Point per state (kind label, postal code)."
    size = write("states", lines + labels, note)
    places = cities(args.refresh)
    size += write("cities", places, "tier 1: 1,000,000+; tier 2: 250,000+; tier 3: 50,000+ near the corridor.")
    write_attribution()
    counts = {t: sum(1 for c in places if c["properties"]["tier"] == t) for t, _ in TIERS}
    count = sum(len(f["geometry"]["coordinates"]) for f in lines)
    print(f"  {count} lines, {len(labels)} state labels, cities by tier {counts}, total {size / 1024:.0f} KB")
    if size > SIZE_BUDGET:
        print(f"  over the {SIZE_BUDGET // 1024} KB budget: raise TOLERANCE_M", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
