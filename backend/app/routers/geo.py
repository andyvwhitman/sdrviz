import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from ..deps import RT

router = APIRouter(prefix="/geo", tags=["geo"])

CACHE = {"Cache-Control": "public, max-age=3600"}


def _etag(path: Path) -> str:
    stat = path.stat()
    return f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'


def _geojson(request: Request, path: Path) -> Response:
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{path.name} is not installed")
    headers = {**CACHE, "ETag": _etag(path)}
    if request.headers.get("if-none-match") == headers["ETag"]:
        return Response(status_code=304, headers=headers)
    return FileResponse(path, media_type="application/geo+json", headers=headers)


@router.get("/rail")
def rail(request: Request, rt: RT) -> Response:
    return _geojson(request, rt.settings.geo_dir / "rail.geojson")


@router.get("/rail-detail")
def rail_detail(request: Request, rt: RT) -> Response:
    """Track-level detail at the terminals (tools/fetch_detail.py): every track, switch and platform."""
    return _geojson(request, rt.settings.geo_dir / "rail_detail.geojson")


@router.get("/water")
def water(request: Request, rt: RT) -> Response:
    return _geojson(request, rt.settings.geo_dir / "water.geojson")


@router.get("/states")
def states(request: Request, rt: RT) -> Response:
    """State lines, the land border, the coastline and state label points (tools/fetch_borders.py, Natural Earth)."""
    return _geojson(request, rt.settings.geo_dir / "states.geojson")


@router.get("/cities")
def cities(request: Request, rt: RT) -> Response:
    """Major cities with a population tier (tools/fetch_borders.py, Natural Earth)."""
    return _geojson(request, rt.settings.geo_dir / "cities.geojson")


@router.get("/places")
def places(rt: RT) -> JSONResponse:
    places = json.loads((rt.settings.seed_dir / "places.json").read_text(encoding="utf-8"))
    if not rt.settings.sim:
        places["feeds"] = []  # the seeded feed sites are fictional
    return JSONResponse(places, headers=CACHE)


@router.get("/routes")
def routes(rt: RT) -> JSONResponse:
    path = rt.settings.sim_dir / "routes.json"
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")), headers=CACHE)
