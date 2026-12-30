"""Analytical & deep-time sweep tools for verifying historical star claims."""

from __future__ import annotations

import math

import numpy as np

from .catalog import Catalog
from .geometry import SkyEngine, angular_separation_deg
from .precession import precession_matrices
from .time import AstroDate, format_historical_year


def _wrap_diff_deg(a: float, b: float) -> float:
    """Signed shortest angle a - b in (-180, 180]."""
    d = (a - b) % 360.0
    if d > 180.0:
        d -= 360.0
    return d


def _position_angle_deg(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    """Position angle of star 2 relative to star 1 (N=0°, E=90°)."""
    r1, d1, r2, d2 = map(math.radians, (ra1, dec1, ra2, dec2))
    dr = r2 - r1
    y = math.sin(dr)
    x = math.cos(d1) * math.tan(d2) - math.sin(d1) * math.cos(dr)
    return math.degrees(math.atan2(y, x)) % 360.0


def _rising_lst_deg(ra_deg: float, dec_deg: float, lat_deg: float) -> float | None:
    """Return LST (degrees) when a star rises on the eastern horizon, or None if circumpolar/never."""
    lat = math.radians(lat_deg)
    dec = math.radians(dec_deg)
    cos_h0 = -math.tan(lat) * math.tan(dec)
    if cos_h0 <= -1.0 or cos_h0 >= 1.0:
        return None
    h0_deg = math.degrees(math.acos(cos_h0))
    return (ra_deg - h0_deg) % 360.0


def compare_stars(
    engine: SkyEngine,
    star_a_query: str,
    star_b_query: str,
    date: AstroDate,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    cat = engine.catalog
    sa = cat.resolve(star_a_query)
    sb = cat.resolve(star_b_query)
    pa = engine.star_position(sa, date, lat=lat, lon=lon)
    pb = engine.star_position(sb, date, lat=lat, lon=lon)

    sep = angular_separation_deg(pa["ra"], pa["dec"], pb["ra"], pb["dec"])
    delta_ra = _wrap_diff_deg(pa["ra"], pb["ra"])
    delta_dec = pa["dec"] - pb["dec"]
    delta_elon = _wrap_diff_deg(pa["elon"], pb["elon"])
    pa_deg = _position_angle_deg(pa["ra"], pa["dec"], pb["ra"], pb["dec"])

    # In diurnal motion, smaller RA crosses the meridian earlier (leads westward)
    ra_leader = sa.display_name if delta_ra < 0 else sb.display_name
    ecl_leader = sa.display_name if delta_elon < 0 else sb.display_name

    rising_order = None
    if lat is not None:
        rise_a = _rising_lst_deg(pa["ra"], pa["dec"], lat)
        rise_b = _rising_lst_deg(pb["ra"], pb["dec"], lat)
        if rise_a is not None and rise_b is not None:
            diff_rise = _wrap_diff_deg(rise_a, rise_b)
            r_leader = sa.display_name if diff_rise < 0 else sb.display_name
            rising_order = {
                "star_a_rise_lst_deg": round(rise_a, 4),
                "star_b_rise_lst_deg": round(rise_b, 4),
                "leader": r_leader,
                "note": f"{r_leader} rises earlier on the eastern horizon at lat {lat}°.",
            }
        else:
            rising_order = {
                "star_a_rise_lst_deg": round(rise_a, 4) if rise_a is not None else None,
                "star_b_rise_lst_deg": round(rise_b, 4) if rise_b is not None else None,
                "leader": None,
                "note": f"One or both stars are circumpolar (or never rise) at lat {lat}°.",
            }

    return {
        "meta": engine.time_metadata(date, lat=lat, lon=lon),
        "star_a": pa,
        "star_b": pb,
        "angular_separation_deg": round(sep, 6),
        "angular_separation_arcmin": round(sep * 60.0, 3),
        "delta_ra_deg": round(delta_ra, 6),
        "delta_dec_deg": round(delta_dec, 6),
        "delta_elon_deg": round(delta_elon, 6),
        "position_angle_deg": round(pa_deg, 3),
        "ra_leader": ra_leader,
        "ecliptic_leader": ecl_leader,
        "rising_order": rising_order,
        "culmination_order": {
            "leader": ra_leader,
            "note": f"{ra_leader} crosses the meridian first (smaller RA of-date).",
        },
    }


def _pair_metric_diff(
    engine: SkyEngine,
    star_a_query: str,
    star_b_query: str,
    year: int,
    metric: str,
    lat: float | None,
) -> float | None:
    sa = engine.catalog.resolve(star_a_query)
    sb = engine.catalog.resolve(star_b_query)
    date = AstroDate(year=year, month=1, day=1)
    pa = engine.star_position(sa, date)
    pb = engine.star_position(sb, date)
    if metric == "ra" or metric == "culmination_order":
        return _wrap_diff_deg(pa["ra"], pb["ra"])
    if metric == "ecliptic_lon":
        return _wrap_diff_deg(pa["elon"], pb["elon"])
    if metric == "rising_order":
        if lat is None:
            lat = 29.97
        ra_l = _rising_lst_deg(pa["ra"], pa["dec"], lat)
        rb_l = _rising_lst_deg(pb["ra"], pb["dec"], lat)
        if ra_l is None or rb_l is None:
            return None
        return _wrap_diff_deg(ra_l, rb_l)
    if metric == "dec":
        return pa["dec"] - pb["dec"]
    raise ValueError(
        f"Unsupported metric '{metric}'. Use 'ra', 'ecliptic_lon', 'culmination_order', 'rising_order', or 'dec'."
    )


def find_leading_window(
    engine: SkyEngine,
    star_a_query: str,
    star_b_query: str,
    start_year: int,
    end_year: int,
    metric: str = "ra",
    step_years: int = 50,
    lat: float | None = None,
) -> dict:
    """Scan [start_year, end_year] for ranges where star_a leads star_b under `metric`."""
    if step_years < 1:
        step_years = 1
    if end_year < start_year:
        start_year, end_year = end_year, start_year

    sa = engine.catalog.resolve(star_a_query)
    sb = engine.catalog.resolve(star_b_query)

    years = list(range(start_year, end_year + 1, step_years))
    if years[-1] != end_year:
        years.append(end_year)

    windows: list[dict] = []
    in_window = False
    win_start = start_year
    prev_year = years[0]
    prev_val = _pair_metric_diff(engine, star_a_query, star_b_query, years[0], metric, lat)

    def leads(v: float | None) -> bool:
        if v is None:
            return False
        return v < 0.0 if metric != "dec" else v > 0.0

    def refine_crossing(y0: int, y1: int) -> int:
        lo, hi = y0, y1
        l0 = leads(_pair_metric_diff(engine, star_a_query, star_b_query, lo, metric, lat))
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lm = leads(_pair_metric_diff(engine, star_a_query, star_b_query, mid, metric, lat))
            if lm == l0:
                lo = mid
            else:
                hi = mid
        return hi

    if leads(prev_val):
        in_window = True
        win_start = years[0]

    for y in years[1:]:
        val = _pair_metric_diff(engine, star_a_query, star_b_query, y, metric, lat)
        curr_leads = leads(val)
        prev_leads = leads(prev_val)

        if not in_window and curr_leads and not prev_leads and prev_val is not None:
            win_start = refine_crossing(prev_year, y)
            in_window = True
        elif not in_window and curr_leads and prev_val is None:
            win_start = y
            in_window = True
        elif in_window and not curr_leads:
            cross_end = refine_crossing(prev_year, y) - 1 if val is not None else prev_year
            windows.append(
                {
                    "start_year": win_start,
                    "start_label": format_historical_year(win_start),
                    "end_year": cross_end,
                    "end_label": format_historical_year(cross_end),
                }
            )
            in_window = False
        prev_year, prev_val = y, val

    if in_window:
        windows.append(
            {
                "start_year": win_start,
                "start_label": format_historical_year(win_start),
                "end_year": years[-1],
                "end_label": format_historical_year(years[-1]),
            }
        )

    return {
        "star_a": sa.display_name,
        "star_b": sb.display_name,
        "star_a_sanskrit": sa.sanskrit,
        "star_b_sanskrit": sb.sanskrit,
        "metric": metric,
        "search_range": {
            "start_year": start_year,
            "start_label": format_historical_year(start_year),
            "end_year": end_year,
            "end_label": format_historical_year(end_year),
            "step_years": step_years,
        },
        "observer_lat": lat if metric == "rising_order" else None,
        "windows": windows,
        "note": (
            f"Condition tested: {sa.display_name} leads {sb.display_name} "
            + (
                f"with smaller {metric} (crosses meridian/rises earlier)."
                if metric != "dec"
                else "with higher declination."
            )
        ),
    }


def get_pole_star_history(
    engine: SkyEngine,
    start_year: int = -15000,
    end_year: int = 3000,
    step_years: int = 250,
    mag_limit: float = 3.8,
    pole: str = "north",
) -> dict:
    """Trace the closest bright star to the North or South Celestial Pole over time."""
    if step_years < 10:
        step_years = 10
    if end_year < start_year:
        start_year, end_year = end_year, start_year
    bright_mask = engine.mags <= mag_limit
    is_north = pole.lower().startswith("n")
    target_pole = np.array([0.0, 0.0, 1.0 if is_north else -1.0], dtype=np.float64)

    samples: list[dict] = []
    closest_by_star: dict[int, dict] = {}
    years = list(range(start_year, end_year + 1, step_years))
    if years[-1] != end_year:
        years.append(end_year)

    for y in years:
        date = AstroDate(year=y, month=1, day=1)
        t_cent = date.t_centuries_tt
        r_equ, _, _ = precession_matrices(t_cent)
        pole_j2000 = r_equ.T @ target_pole
        v_j2000 = engine.propagated_j2000_vecs(t_cent * 100.0)
        dots = np.clip(v_j2000 @ pole_j2000, -1.0, 1.0)
        dots_masked = np.where(bright_mask, dots, -2.0)
        idx = int(np.argmax(dots_masked))
        star = engine.catalog.stars[idx]
        sep = math.degrees(math.acos(float(dots[idx])))
        rec = {
            "year": y,
            "label": format_historical_year(y),
            "star": star.display_name,
            "sanskrit": star.sanskrit,
            "hip": star.hip,
            "mag": star.mag,
            "separation_deg": round(sep, 3),
        }
        samples.append(rec)
        prev = closest_by_star.get(star.id)
        if prev is None or sep < prev["separation_deg"]:
            closest_by_star[star.id] = rec

    epochs = sorted(closest_by_star.values(), key=lambda r: r["year"])
    return {
        "pole": "north" if is_north else "south",
        "mag_limit": mag_limit,
        "step_years": step_years,
        "closest_approaches": epochs,
        "timeline": samples,
    }


def find_equinox_solstice_alignment(
    engine: SkyEngine,
    event: str,
    star_query: str,
    start_year: int = -25000,
    end_year: int = 3000,
    step_years: int = 100,
) -> dict:
    """Find when a cardinal ecliptic point aligns in ecliptic longitude with a target star."""
    event_lons = {
        "vernal_equinox": 0.0,
        "summer_solstice": 90.0,
        "autumnal_equinox": 180.0,
        "winter_solstice": 270.0,
    }
    key = event.strip().lower()
    if key not in event_lons:
        raise ValueError(f"Unknown event '{event}'. Choose from {list(event_lons.keys())}.")
    target_lon = event_lons[key]
    star = engine.catalog.resolve(star_query)

    def diff_at(y: int) -> float:
        pos = engine.star_position(star, AstroDate(year=y, month=1, day=1))
        return _wrap_diff_deg(pos["elon"], target_lon)

    years = list(range(start_year, end_year + 1, step_years))
    if years[-1] != end_year:
        years.append(end_year)

    alignments: list[dict] = []
    prev_y = years[0]
    prev_d = diff_at(prev_y)
    for y in years[1:]:
        d = diff_at(y)
        # Detect zero crossing with small angle (ignore wrap-around jump near ±180°)
        if (prev_d <= 0.0 < d or prev_d >= 0.0 > d) and abs(d - prev_d) < 40.0:
            lo, hi = prev_y, y
            d_lo = prev_d
            while hi - lo > 1:
                mid = (lo + hi) // 2
                d_mid = diff_at(mid)
                if (d_lo <= 0.0 and d_mid <= 0.0) or (d_lo >= 0.0 and d_mid >= 0.0):
                    lo, d_lo = mid, d_mid
                else:
                    hi = mid
            final_pos = engine.star_position(star, AstroDate(year=hi, month=1, day=1))
            alignments.append(
                {
                    "year": hi,
                    "historical_label": format_historical_year(hi),
                    "star_elon_deg": round(final_pos["elon"], 4),
                    "target_elon_deg": target_lon,
                    "star_elat_deg": round(final_pos["elat"], 4),
                }
            )
        prev_y, prev_d = y, d

    return {
        "event": key,
        "target_ecliptic_lon_deg": target_lon,
        "star": star.display_name,
        "sanskrit": star.sanskrit,
        "hip": star.hip,
        "search_range": {
            "start_year": start_year,
            "start_label": format_historical_year(start_year),
            "end_year": end_year,
            "end_label": format_historical_year(end_year),
        },
        "alignments": alignments,
    }
