"""FastAPI server combining REST API, WebSocket live view sync, MCP HTTP endpoint, and static React UI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .core.analysis import (
    compare_stars,
    find_equinox_solstice_alignment,
    find_leading_window,
    get_pole_star_history,
)
from .core.ephemeris import (
    all_solar_system_bodies,
    find_conjunctions,
    find_eclipses,
    get_body_position,
    get_panchang,
)
from .core.time import AstroDate
from .mcp_tools import get_engine, mcp
from .ws import ws_manager

ROOT = Path(__file__).resolve().parents[3]
WEB_DIST = ROOT / "apps" / "web-app" / "dist"

CLAIM_PRESETS = [
    {
        "id": "today_polaris",
        "title": "Today · Polaris (Dhruva)",
        "description": "Modern sky centered on the North Celestial Pole near Polaris.",
        "year": 2026,
        "month": 12,
        "day": 30,
        "hour_utc": 18.0,
        "lat": 29.97,
        "lon": 76.88,
        "center_ra": 46.86,
        "center_dec": 89.38,
        "fov_deg": 70.0,
        "highlights": ["Polaris", "Mizar", "Alcor"],
    },
    {
        "id": "thuban_2787bce",
        "title": "2787 BCE · Thuban Pole Star",
        "description": "Old Kingdom Egypt era when Thuban (Alpha Draconis) stood within ~0.1° of the North Pole.",
        "year": -2786,
        "month": 1,
        "day": 1,
        "hour_utc": 0.0,
        "lat": 29.97,
        "lon": 76.88,
        "center_ra": 238.75,
        "center_dec": 89.89,
        "fov_deg": 70.0,
        "highlights": ["Thuban", "Polaris", "Mizar", "Alcor"],
    },
    {
        "id": "av_5561bce",
        "title": "5561 BCE · Arundhati–Vasishtha",
        "description": "Mahabharata claim window (Oct 16, 5561 BCE): zoomed view of Alcor (Arundhati) and Mizar (Vasishtha).",
        "year": -5560,
        "month": 10,
        "day": 16,
        "hour_utc": 0.0,
        "lat": 29.97,
        "lon": 76.88,
        "center_ra": 20.45,
        "center_dec": 72.57,
        "fov_deg": 2.5,
        "highlights": ["Arundhati", "Vasishtha"],
    },
    {
        "id": "vega_12209bce",
        "title": "12209 BCE · Vega (Abhijit) Pole",
        "description": "Ramayana claim epoch: Vega near the North Celestial Pole during late Pleistocene precession.",
        "year": -12208,
        "month": 1,
        "day": 1,
        "hour_utc": 0.0,
        "lat": 29.97,
        "lon": 76.88,
        "center_ra": 73.86,
        "center_dec": 86.41,
        "fov_deg": 75.0,
        "highlights": ["Vega", "Thuban", "Polaris"],
    },
]

# Build MCP Streamable HTTP sub-application
mcp_app = mcp.streamable_http_app(streamable_http_path="/", stateless_http=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Preload catalog & NumPy arrays at startup for instant first request
    get_engine()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="KalaChakra — Deep-Time Planetarium & MCP Server", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    engine = get_engine()
    return {
        "status": "ok",
        "star_count": len(engine.catalog.stars),
        "constellation_count": len(engine.catalog.constellations),
        "precession_model": "vondrak_2011",
        "ws_clients": ws_manager.active_count,
    }


@app.get("/api/catalog/meta")
def catalog_meta() -> dict:
    engine = get_engine()
    return {
        "star_count": len(engine.catalog.stars),
        "constellations": engine.catalog.constellations,
        "presets": CLAIM_PRESETS,
        "aliases": engine.catalog.aliases_raw,
    }


@app.get("/api/sky")
def api_sky(
    year: int = Query(2026, description="Astronomical year (0 = 1 BCE, -5560 = 5561 BCE)"),
    month: int = Query(12, ge=1, le=12),
    day: int = Query(30, ge=1, le=31),
    hour_utc: float = Query(18.0, ge=0.0, lt=24.0),
    lat: float | None = Query(None, ge=-90.0, le=90.0),
    lon: float | None = Query(None, ge=-180.0, le=180.0),
    mag_limit: float = Query(6.5, ge=-1.0, le=8.0),
) -> dict:
    engine = get_engine()
    date = AstroDate(year=year, month=month, day=day, hour_utc=hour_utc)
    res = engine.full_sky(date, lat=lat, lon=lon, mag_limit=mag_limit)
    res["bodies"] = all_solar_system_bodies(date, lat=lat, lon=lon)
    return res


@app.get("/api/body")
def api_body(
    body: str = Query(..., description="sun, moon, mercury, venus, mars, jupiter, saturn, rahu, ketu"),
    year: int = Query(2026),
    month: int = Query(1),
    day: int = Query(1),
    hour_utc: float = Query(0.0),
    lat: float | None = Query(None),
    lon: float | None = Query(None),
) -> dict:
    try:
        date = AstroDate(year=year, month=month, day=day, hour_utc=hour_utc)
        return {
            "meta": get_engine().time_metadata(date, lat=lat, lon=lon),
            "body": get_body_position(get_engine(), body, date, lat=lat, lon=lon),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/conjunctions")
def api_conjunctions(
    body: str = Query(...),
    target: str = Query(...),
    start_year: int = Query(-5565),
    end_year: int = Query(-5555),
    max_sep_deg: float = Query(5.0, ge=0.1, le=30.0),
    step_days: int = Query(10, ge=1, le=90),
) -> dict:
    try:
        return find_conjunctions(
            get_engine(), body, target, start_year, end_year, max_sep_deg=max_sep_deg, step_days=step_days
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/eclipses")
def api_eclipses(
    start_year: int = Query(-5562),
    end_year: int = Query(-5558),
) -> dict:
    return find_eclipses(start_year, end_year)


@app.get("/api/panchang")
def api_panchang(
    year: int = Query(2026),
    month: int = Query(1),
    day: int = Query(1),
    hour_utc: float = Query(0.0),
) -> dict:
    return get_panchang(AstroDate(year=year, month=month, day=day, hour_utc=hour_utc))


@app.get("/api/search")
def api_search(q: str = Query(""), limit: int = Query(15, ge=1, le=50)) -> dict:
    engine = get_engine()
    results = engine.catalog.search(q, limit=limit)
    return {
        "query": q,
        "results": [
            {
                "id": s.id,
                "hip": s.hip,
                "name": s.display_name,
                "sanskrit": s.sanskrit,
                "bayer": s.bayer,
                "con": s.con,
                "mag": s.mag,
                "ra_j2000": s.ra,
                "dec_j2000": s.dec,
                "aliases": list(s.aliases),
            }
            for s in results
        ],
    }


@app.get("/api/compare")
def api_compare(
    a: str = Query(..., description="First star name/alias/HIP"),
    b: str = Query(..., description="Second star name/alias/HIP"),
    year: int = Query(2026),
    month: int = Query(1),
    day: int = Query(1),
    hour_utc: float = Query(0.0),
    lat: float | None = Query(None),
    lon: float | None = Query(None),
) -> dict:
    try:
        date = AstroDate(year=year, month=month, day=day, hour_utc=hour_utc)
        return compare_stars(get_engine(), a, b, date, lat=lat, lon=lon)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/leading-window")
def api_leading_window(
    a: str = Query(...),
    b: str = Query(...),
    start_year: int = Query(-15000),
    end_year: int = Query(2500),
    metric: str = Query("ra"),
    step_years: int = Query(50, ge=1, le=1000),
    lat: float | None = Query(None),
) -> dict:
    try:
        return find_leading_window(
            get_engine(), a, b, start_year, end_year, metric=metric, step_years=step_years, lat=lat
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/pole-history")
def api_pole_history(
    start_year: int = Query(-15000),
    end_year: int = Query(3000),
    step_years: int = Query(250, ge=10, le=2000),
    mag_limit: float = Query(3.8),
    pole: str = Query("north"),
) -> dict:
    return get_pole_star_history(
        get_engine(), start_year=start_year, end_year=end_year, step_years=step_years, mag_limit=mag_limit, pole=pole
    )


@app.get("/api/analysis/alignment")
def api_alignment(
    event: str = Query(...),
    star: str = Query(...),
    start_year: int = Query(-25000),
    end_year: int = Query(3000),
    step_years: int = Query(100, ge=10, le=1000),
) -> dict:
    try:
        return find_equinox_solstice_alignment(
            get_engine(), event=event, star_query=star, start_year=start_year, end_year=end_year, step_years=step_years
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws_manager.connect(ws)
    try:
        while True:
            # Keep socket alive; browser can send ping/echo
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


# Mount MCP Streamable HTTP endpoint at /mcp
app.mount("/mcp", mcp_app)

# Serve production Vite build if present
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
