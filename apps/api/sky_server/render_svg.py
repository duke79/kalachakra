"""Server-side stereographic SVG sky snapshot renderer (used by MCP render_sky_snapshot)."""

from __future__ import annotations

import html
import math

from .core.geometry import SkyEngine
from .core.time import AstroDate


def _bv_to_hex(bv: float) -> str:
    if bv < 0.0:
        return "#9bbcff"
    if bv < 0.4:
        return "#cad8ff"
    if bv < 0.7:
        return "#f8f7ff"
    if bv < 1.1:
        return "#fff2d6"
    if bv < 1.5:
        return "#ffd2a1"
    return "#ffad6e"


def _project_stereo(
    ra_deg: float,
    dec_deg: float,
    center_ra_deg: float,
    center_dec_deg: float,
) -> tuple[float, float, float]:
    """Stereographic projection centered at (center_ra, center_dec).

    Returns (x, y, cos_c) where x increases leftward (standard sky chart view: East is left).
    """
    r = math.radians(ra_deg)
    d = math.radians(dec_deg)
    r0 = math.radians(center_ra_deg)
    d0 = math.radians(center_dec_deg)

    dr = r - r0
    sin_d, cos_d = math.sin(d), math.cos(d)
    sin_d0, cos_d0 = math.sin(d0), math.cos(d0)
    cos_c = sin_d0 * sin_d + cos_d0 * cos_d * math.cos(dr)
    if cos_c <= -0.99:
        return 1e6, 1e6, cos_c
    k = 2.0 / (1.0 + cos_c)
    # Flip x so East is to the left as seen from Earth looking up at the sky
    x = -k * cos_d * math.sin(dr)
    y = k * (cos_d0 * sin_d - sin_d0 * cos_d * math.cos(dr))
    return x, y, cos_c


def render_sky_svg(
    engine: SkyEngine,
    date: AstroDate,
    center_ra: float,
    center_dec: float,
    fov_deg: float = 60.0,
    width: int = 800,
    height: int = 600,
    mag_limit: float = 5.5,
    highlights: list[str] | None = None,
    show_grid: bool = True,
    show_constellations: bool = True,
) -> str:
    sky = engine.full_sky(date, mag_limit=mag_limit)
    stars_by_id = {s["id"]: s for s in sky["stars"]}
    highlight_ids: set[int] = set()
    for q in highlights or []:
        try:
            highlight_ids.add(engine.catalog.resolve(q).id)
        except ValueError:
            pass

    half_fov_rad = math.radians(max(1.0, min(170.0, fov_deg)) / 2.0)
    proj_radius = 2.0 * math.tan(half_fov_rad / 2.0)
    scale = min(width, height) * 0.48 / proj_radius
    cx, cy = width / 2.0, height / 2.0

    def to_px(ra: float, dec: float) -> tuple[float, float] | None:
        x, y, cos_c = _project_stereo(ra, dec, center_ra, center_dec)
        if cos_c <= -0.9:
            return None
        px = cx + x * scale
        py = cy - y * scale
        if px < -40 or px > width + 40 or py < -40 or py > height + 40:
            return None
        return px, py

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#070b14"/>',
    ]

    if show_grid:
        # Light equatorial grid lines
        for dec in range(-75, 90, 15):
            pts = []
            for ra in range(0, 365, 5):
                p = to_px(ra, dec)
                if p:
                    pts.append(f"{p[0]:.1f},{p[1]:.1f}")
            if len(pts) >= 2:
                parts.append(
                    f'<polyline points="{" ".join(pts)}" fill="none" stroke="#1b263b" stroke-width="0.8"/>'
                )
        for ra in range(0, 360, 30):
            pts = []
            for dec in range(-80, 85, 4):
                p = to_px(ra, dec)
                if p:
                    pts.append(f"{p[0]:.1f},{p[1]:.1f}")
            if len(pts) >= 2:
                parts.append(
                    f'<polyline points="{" ".join(pts)}" fill="none" stroke="#1b263b" stroke-width="0.8"/>'
                )

    if show_constellations:
        for con in engine.catalog.constellations:
            for a_id, b_id in con["segments"]:
                sa = stars_by_id.get(a_id)
                sb = stars_by_id.get(b_id)
                if not sa or not sb:
                    continue
                pa = to_px(sa["ra"], sa["dec"])
                pb = to_px(sb["ra"], sb["dec"])
                if pa and pb:
                    parts.append(
                        f'<line x1="{pa[0]:.1f}" y1="{pa[1]:.1f}" x2="{pb[0]:.1f}" y2="{pb[1]:.1f}" '
                        'stroke="#2f4f75" stroke-width="1.0" stroke-opacity="0.7"/>'
                    )

    # Stars
    for s in sky["stars"]:
        p = to_px(s["ra"], s["dec"])
        if not p:
            continue
        r = max(0.8, (mag_limit + 1.0 - s["mag"]) * 0.72)
        color = _bv_to_hex(s["bv"])
        is_hl = s["id"] in highlight_ids
        parts.append(
            f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="{r:.2f}" fill="{color}"/>'
        )
        if is_hl:
            parts.append(
                f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="{max(8.0, r + 6):.1f}" '
                'fill="none" stroke="#38bdf8" stroke-width="1.6"/>'
            )
        if is_hl or s["mag"] <= 2.4 or (fov_deg <= 20 and (s["name"] or s["sanskrit"])):
            label = s["name"] or s["sanskrit"] or s["bayer"] or ""
            if s["sanskrit"] and s["sanskrit"] != label:
                label = f"{label} ({s['sanskrit']})"
            if label:
                parts.append(
                    f'<text x="{p[0] + r + 5:.1f}" y="{p[1] + 4:.1f}" '
                    'fill="#e2e8f0" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">'
                    f'{html.escape(label)}</text>'
                )

    # Cardinal points
    for c in sky["cardinals"]:
        p = to_px(c["ra"], c["dec"])
        if not p:
            continue
        parts.append(
            f'<path d="M {p[0]-6:.1f} {p[1]:.1f} L {p[0]+6:.1f} {p[1]:.1f} M {p[0]:.1f} {p[1]-6:.1f} L {p[0]:.1f} {p[1]+6:.1f}" '
            'stroke="#f59e0b" stroke-width="1.4"/>'
        )
        parts.append(
            f'<text x="{p[0] + 8:.1f}" y="{p[1] - 6:.1f}" fill="#fbbf24" '
            'font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="600">'
            f'{html.escape(c["label"])}</text>'
        )

    title = (
        f"{date.historical_label} (astro {date.year}) · "
        f"RA {center_ra:.2f}° Dec {center_dec:+.2f}° · FOV {fov_deg:.1f}° · Vondrák 2011"
    )
    parts.append(
        f'<rect x="12" y="12" width="{min(width-24, 520)}" height="28" rx="6" fill="#0f172a" fill-opacity="0.82"/>'
    )
    parts.append(
        f'<text x="22" y="30" fill="#cbd5e1" font-family="ui-monospace, monospace" font-size="11">{html.escape(title)}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)
