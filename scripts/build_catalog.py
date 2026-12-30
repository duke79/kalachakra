#!/usr/bin/env python3
"""Build compact Hipparcos-based bright-star catalog and IAU constellation lines.

Fetches d3-celestial GeoJSON star & constellation datasets (public domain / BSD)
or falls back to cached files in data/raw/, and enriches records with Sanskrit/Vedic
aliases from data/aliases.json.
"""

from __future__ import annotations

import json
import math
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"

STARS_CSV_URL = (
    "https://raw.githubusercontent.com/astronexus/HYG-Database/main/hyg/CURRENT/hygdata_v41.csv"
)
CONSTELLATIONS_URL = (
    "https://raw.githubusercontent.com/ofrohn/d3-celestial/master/data/constellations.lines.json"
)
CONSTELLATION_META_URL = (
    "https://raw.githubusercontent.com/ofrohn/d3-celestial/master/data/constellations.json"
)

MAG_LIMIT = 6.5


def download_if_missing(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"Using cached {dest.name} ({dest.stat().st_size:,} bytes)")
        return dest
    print(f"Downloading {url} -> {dest}")
    req = urllib.request.Request(url, headers={"User-Agent": "planetarium-project/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        content = resp.read()
    dest.write_bytes(content)
    print(f"Saved {dest.name} ({len(content):,} bytes)")
    return dest


def safe_float(val: str, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if math.isfinite(v) else default
    except (ValueError, TypeError):
        return default


def safe_int(val: str) -> int | None:
    try:
        return int(float(val)) if val.strip() else None
    except (ValueError, TypeError):
        return None


def build_stars(aliases_by_hip: dict[int, dict]) -> tuple[list[dict], list[dict]]:
    import csv

    csv_path = download_if_missing(STARS_CSV_URL, RAW_DIR / "hygdata_v41.csv")
    stars: list[dict] = []
    # Keep track of HIP -> star index for constellation segment matching
    hip_to_id: dict[int, int] = {}

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Skip Sun (sol)
            if (row.get("proper") or "").strip().lower() == "sol":
                continue
            mag = safe_float(row.get("mag", ""), default=99.0)
            hip = safe_int(row.get("hip", ""))
            # Include all stars brighter than MAG_LIMIT, plus any aliased star
            if mag > MAG_LIMIT and (hip is None or hip not in aliases_by_hip):
                continue

            ra_hours = safe_float(row.get("ra", ""))
            ra_deg = ra_hours * 15.0
            dec_deg = safe_float(row.get("dec", ""))
            pmra = safe_float(row.get("pmra", ""))  # mas/yr (already * cos(dec) in HYG)
            pmdec = safe_float(row.get("pmdec", ""))  # mas/yr
            dist_pc = safe_float(row.get("dist", ""), default=100000.0)
            rv = safe_float(row.get("rv", ""), default=0.0)  # km/s
            bv = safe_float(row.get("ci", ""), default=0.5)
            proper = (row.get("proper") or "").strip() or None
            bayer = (row.get("bf") or "").strip() or None
            con = (row.get("con") or "").strip() or None

            star_id = safe_int(row.get("id", "")) or (len(stars) + 1)
            alias_info = aliases_by_hip.get(hip) if hip is not None else None

            name = proper
            sanskrit = None
            aliases: list[str] = []
            if alias_info:
                if not name:
                    name = alias_info.get("western")
                sanskrit = alias_info.get("sanskrit")
                aliases = list(alias_info.get("extra", []))
                if alias_info.get("western") and alias_info["western"] != name:
                    aliases.append(alias_info["western"])
                if alias_info.get("nakshatra"):
                    aliases.append(alias_info["nakshatra"])

            rec = {
                "id": star_id,
                "hip": hip,
                "name": name,
                "bayer": bayer,
                "con": con,
                "sanskrit": sanskrit,
                "aliases": aliases,
                "mag": round(mag, 3),
                "bv": round(bv, 3),
                "ra": round(ra_deg, 6),
                "dec": round(dec_deg, 6),
                "pmra": round(pmra, 3),
                "pmdec": round(pmdec, 3),
                "dist_pc": round(dist_pc, 3) if dist_pc < 99999 else None,
                "rv": round(rv, 3),
            }
            stars.append(rec)
            if hip is not None:
                hip_to_id[hip] = star_id

    stars.sort(key=lambda s: s["mag"])
    return stars, build_constellations(stars, hip_to_id)


def _ang_dist_deg(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    r1, d1, r2, d2 = map(math.radians, (ra1, dec1, ra2, dec2))
    cos_a = math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(r1 - r2)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos_a))))


def build_constellations(stars: list[dict], hip_to_id: dict[int, int]) -> list[dict]:
    lines_path = download_if_missing(CONSTELLATIONS_URL, RAW_DIR / "constellations.lines.json")
    meta_path = download_if_missing(CONSTELLATION_META_URL, RAW_DIR / "constellations.json")

    lines_geo = json.loads(lines_path.read_text(encoding="utf-8"))
    meta_geo = json.loads(meta_path.read_text(encoding="utf-8"))

    names: dict[str, str] = {}
    label_coords: dict[str, tuple[float, float]] = {}
    for feat in meta_geo.get("features", []):
        cid = feat.get("id")
        props = feat.get("properties", {})
        if cid:
            names[cid] = props.get("name", cid)
            coords = feat.get("geometry", {}).get("coordinates")
            if coords and len(coords) >= 2:
                lon = coords[0]
                if lon < 0:
                    lon += 360.0
                label_coords[cid] = (lon, coords[1])

    # Build quick lookup bucket by 2-degree RA/Dec cell for coordinate matching
    grid: dict[tuple[int, int], list[dict]] = {}
    for s in stars:
        cell = (int(s["ra"] // 2) % 180, int((s["dec"] + 90) // 2))
        grid.setdefault(cell, []).append(s)

    def match_star(lon_deg: float, lat_deg: float) -> int | None:
        ra = lon_deg % 360.0
        dec = lat_deg
        cx = int(ra // 2) % 180
        cy = int((dec + 90) // 2)
        best_id = None
        best_dist = 0.8  # deg tolerance
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for s in grid.get(((cx + dx) % 180, cy + dy), []):
                    d = _ang_dist_deg(ra, dec, s["ra"], s["dec"])
                    if d < best_dist:
                        best_dist = d
                        best_id = s["id"]
        return best_id

    constellations: list[dict] = []
    for feat in lines_geo.get("features", []):
        cid = feat.get("id", "")
        geom = feat.get("geometry", {})
        if geom.get("type") != "MultiLineString":
            continue
        segments: list[list[int]] = []
        for polyline in geom.get("coordinates", []):
            prev_id: int | None = None
            for pt in polyline:
                sid = match_star(pt[0], pt[1])
                if sid is not None and prev_id is not None and sid != prev_id:
                    segments.append([prev_id, sid])
                prev_id = sid
        if segments:
            lra, ldec = label_coords.get(cid, (0.0, 0.0))
            constellations.append(
                {
                    "id": cid,
                    "name": names.get(cid, cid),
                    "segments": segments,
                    "label_ra": round(lra, 3),
                    "label_dec": round(ldec, 3),
                }
            )
    return constellations


def main() -> None:
    aliases = json.loads((DATA_DIR / "aliases.json").read_text(encoding="utf-8"))
    aliases_by_hip: dict[int, dict] = {}
    for entry in aliases.values():
        hip = entry.get("hip")
        if hip is not None:
            aliases_by_hip[int(hip)] = entry

    stars, constellations = build_stars(aliases_by_hip)
    (DATA_DIR / "stars.json").write_text(json.dumps(stars, separators=(",", ":")), encoding="utf-8")
    (DATA_DIR / "constellations.json").write_text(
        json.dumps(constellations, separators=(",", ":")), encoding="utf-8"
    )
    print(f"Wrote {len(stars):,} stars to data/stars.json")
    print(f"Wrote {len(constellations)} constellations to data/constellations.json")


if __name__ == "__main__":
    main()
