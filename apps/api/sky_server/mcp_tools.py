"""MCP tool definitions exposed over Streamable HTTP at /mcp."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from .core.analysis import (
    compare_stars as _compare_stars,
    find_equinox_solstice_alignment as _find_equinox_solstice_alignment,
    find_leading_window as _find_leading_window,
    get_pole_star_history as _get_pole_star_history,
)
from .core.catalog import get_catalog
from .core.ephemeris import (
    find_conjunctions as _find_conjunctions,
    find_eclipses as _find_eclipses,
    get_body_position as _get_body_position,
    get_panchang as _get_panchang,
)
from .core.geometry import SkyEngine
from .core.time import parse_date_input
from .render_svg import render_sky_svg
from .ws import ws_manager

_ENGINE: SkyEngine | None = None


def get_engine() -> SkyEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = SkyEngine(get_catalog())
    return _ENGINE


mcp = MCPServer(
    name="kalachakra",
    instructions=(
        "KalaChakra deep-time planetarium MCP server using Hipparcos bright stars, 3D proper motion, "
        "and Vondrák–Capitaine–Wallace (2011) long-term precession (±200,000 years). "
        "Supports Western and Sanskrit/Vedic star names (e.g. Arundhati/Alcor, Vasishtha/Mizar, "
        "Abhijit/Vega, Dhruva/Polaris, Rohini/Aldebaran, Pushya/Delta Cnc). "
        "Dates accept astronomical ISO (e.g. '-5560-10-16T00:00Z'), year integers ('-5560'), "
        "or historical strings ('5561 BCE', '12209 BCE', '2026 CE')."
    ),
)


@mcp.tool()
def resolve_star(query: str) -> str:
    """Resolve a Western, Sanskrit/Vedic, Bayer, or HIP star name to its catalog record."""
    star = get_engine().catalog.resolve(query)
    return json.dumps(
        {
            "id": star.id,
            "hip": star.hip,
            "name": star.display_name,
            "sanskrit": star.sanskrit,
            "bayer": star.bayer,
            "con": star.con,
            "aliases": list(star.aliases),
            "mag": star.mag,
            "bv": star.bv,
            "ra_j2000": star.ra,
            "dec_j2000": star.dec,
            "pmra_mas_yr": star.pmra,
            "pmdec_mas_yr": star.pmdec,
            "dist_pc": star.dist_pc,
            "rv_km_s": star.rv,
        },
        indent=2,
    )


@mcp.tool()
def get_star_position(
    star: str,
    date: str,
    lat: float | None = None,
    lon: float | None = None,
) -> str:
    """Compute a star's RA/Dec (of-date & J2000), ecliptic coordinates, and optional Alt/Az on a given date."""
    engine = get_engine()
    d = parse_date_input(date)
    s = engine.catalog.resolve(star)
    return json.dumps(
        {
            "meta": engine.time_metadata(d, lat=lat, lon=lon),
            "star": engine.star_position(s, d, lat=lat, lon=lon),
        },
        indent=2,
    )


@mcp.tool()
def get_cardinal_points(
    date: str,
    lat: float | None = None,
    lon: float | None = None,
) -> str:
    """Return North/South Celestial Poles, equinoxes, and solstices with nearest bright stars for a date."""
    engine = get_engine()
    d = parse_date_input(date)
    return json.dumps(
        {
            "meta": engine.time_metadata(d, lat=lat, lon=lon),
            "cardinals": engine.cardinal_points(d, lat=lat, lon=lon),
        },
        indent=2,
    )


@mcp.tool()
def compare_stars(
    star_a: str,
    star_b: str,
    date: str,
    lat: float | None = None,
    lon: float | None = None,
) -> str:
    """Compare two stars (e.g. Arundhati vs Vasishtha) on a date: separation, ΔRA, ΔDec, rising/culmination order."""
    engine = get_engine()
    d = parse_date_input(date)
    return json.dumps(
        _compare_stars(engine, star_a, star_b, d, lat=lat, lon=lon),
        indent=2,
    )


@mcp.tool()
def find_leading_window(
    star_a: str,
    star_b: str,
    start_year: int,
    end_year: int,
    metric: str = "ra",
    step_years: int = 50,
    lat: float | None = None,
) -> str:
    """Scan a range of astronomical years to find exact windows where star_a leads star_b.

    metric options: 'ra' (default), 'ecliptic_lon', 'culmination_order', 'rising_order', 'dec'.
    Uses astronomical year numbering (0 = 1 BCE, -5560 = 5561 BCE, -12208 = 12209 BCE).
    """
    return json.dumps(
        _find_leading_window(
            get_engine(),
            star_a,
            star_b,
            start_year=start_year,
            end_year=end_year,
            metric=metric,
            step_years=step_years,
            lat=lat,
        ),
        indent=2,
    )


@mcp.tool()
def get_pole_star_history(
    start_year: int = -15000,
    end_year: int = 3000,
    step_years: int = 250,
    mag_limit: float = 3.8,
    pole: str = "north",
) -> str:
    """Trace which bright stars pass closest to the North or South Celestial Pole over millennia."""
    return json.dumps(
        _get_pole_star_history(
            get_engine(),
            start_year=start_year,
            end_year=end_year,
            step_years=step_years,
            mag_limit=mag_limit,
            pole=pole,
        ),
        indent=2,
    )


@mcp.tool()
def find_equinox_solstice_alignment(
    event: str,
    star: str,
    start_year: int = -25000,
    end_year: int = 3000,
    step_years: int = 100,
) -> str:
    """Find years when a solstice/equinox aligns in ecliptic longitude with a star (e.g. winter_solstice, Pushya)."""
    return json.dumps(
        _find_equinox_solstice_alignment(
            get_engine(),
            event=event,
            star_query=star,
            start_year=start_year,
            end_year=end_year,
            step_years=step_years,
        ),
        indent=2,
    )


@mcp.tool()
def render_sky_snapshot(
    date: str,
    center_ra: float,
    center_dec: float,
    fov_deg: float = 60.0,
    highlights: list[str] | None = None,
    mag_limit: float = 5.5,
    show_grid: bool = True,
) -> str:
    """Render a stereographic SVG sky chart centered on (center_ra, center_dec) for visual inspection."""
    engine = get_engine()
    d = parse_date_input(date)
    return render_sky_svg(
        engine,
        d,
        center_ra=center_ra,
        center_dec=center_dec,
        fov_deg=fov_deg,
        mag_limit=mag_limit,
        highlights=highlights,
        show_grid=show_grid,
    )


@mcp.tool()
async def set_sky_view(
    date: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    center_ra: float | None = None,
    center_dec: float | None = None,
    fov_deg: float | None = None,
    highlights: list[str] | None = None,
    note: str | None = None,
) -> str:
    """Update the live React browser planetarium UI over WebSocket."""
    cmd: dict[str, Any] = {"type": "set_view"}
    if date is not None:
        d = parse_date_input(date)
        cmd["year"] = d.year
        cmd["month"] = d.month
        cmd["day"] = d.day
        cmd["hour_utc"] = d.hour_utc
    if lat is not None:
        cmd["lat"] = lat
    if lon is not None:
        cmd["lon"] = lon
    if center_ra is not None:
        cmd["center_ra"] = center_ra
    if center_dec is not None:
        cmd["center_dec"] = center_dec
    if fov_deg is not None:
        cmd["fov_deg"] = fov_deg
    if highlights is not None:
        cmd["highlights"] = highlights
    if note is not None:
        cmd["note"] = note

    sent = await ws_manager.broadcast(cmd)
    return json.dumps({"ok": True, "clients_notified": sent, "command": cmd}, indent=2)


@mcp.tool()
def get_planet_position(
    body: str,
    date: str,
    lat: float | None = None,
    lon: float | None = None,
) -> str:
    """Compute Sun, Moon, Mercury, Venus, Mars, Jupiter, Saturn, Rahu, or Ketu position + retrograde flag."""
    engine = get_engine()
    d = parse_date_input(date)
    return json.dumps(
        {
            "meta": engine.time_metadata(d, lat=lat, lon=lon),
            "body": _get_body_position(engine, body, d, lat=lat, lon=lon),
        },
        indent=2,
    )


@mcp.tool()
def find_conjunctions(
    body: str,
    target: str,
    start_year: int,
    end_year: int,
    max_sep_deg: float = 5.0,
    step_days: int = 10,
) -> str:
    """Find close approaches between a planet/Sun/Moon and a star (e.g. Saturn vs Rohini) or another body."""
    return json.dumps(
        _find_conjunctions(
            get_engine(),
            body_a=body,
            target=target,
            start_year=start_year,
            end_year=end_year,
            max_sep_deg=max_sep_deg,
            step_days=step_days,
        ),
        indent=2,
    )


@mcp.tool()
def find_eclipses(start_year: int, end_year: int) -> str:
    """Detect solar and lunar eclipses and short-interval eclipse pairs (<=16 days) across a year range."""
    return json.dumps(_find_eclipses(start_year, end_year), indent=2)


@mcp.tool()
def get_panchang(date: str) -> str:
    """Return approximate tithi, paksha, moon/sun nakshatra, and ecliptic longitudes for a date."""
    return json.dumps(_get_panchang(parse_date_input(date)), indent=2)
