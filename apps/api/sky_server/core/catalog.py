"""Star catalog, constellation lines, and Sanskrit/Western alias resolver."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DATA_DIR = ROOT / "data"


@dataclass(frozen=True)
class Star:
    id: int
    hip: int | None
    name: str | None
    bayer: str | None
    con: str | None
    sanskrit: str | None
    aliases: tuple[str, ...]
    mag: float
    bv: float
    ra: float  # deg, J2000
    dec: float  # deg, J2000
    pmra: float  # mas/yr (already * cos(dec))
    pmdec: float  # mas/yr
    dist_pc: float | None
    rv: float  # km/s

    @property
    def display_name(self) -> str:
        if self.name:
            return self.name
        if self.bayer:
            return self.bayer
        if self.hip:
            return f"HIP {self.hip}"
        return f"Star {self.id}"


class Catalog:
    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.data_dir = data_dir
        raw_stars = json.loads((data_dir / "stars.json").read_text(encoding="utf-8"))
        self.stars: list[Star] = [
            Star(
                id=int(s["id"]),
                hip=int(s["hip"]) if s.get("hip") is not None else None,
                name=s.get("name"),
                bayer=s.get("bayer"),
                con=s.get("con"),
                sanskrit=s.get("sanskrit"),
                aliases=tuple(s.get("aliases") or ()),
                mag=float(s["mag"]),
                bv=float(s.get("bv", 0.5)),
                ra=float(s["ra"]),
                dec=float(s["dec"]),
                pmra=float(s.get("pmra", 0.0)),
                pmdec=float(s.get("pmdec", 0.0)),
                dist_pc=float(s["dist_pc"]) if s.get("dist_pc") is not None else None,
                rv=float(s.get("rv", 0.0)),
            )
            for s in raw_stars
        ]
        self.constellations: list[dict] = json.loads(
            (data_dir / "constellations.json").read_text(encoding="utf-8")
        )
        self.aliases_raw: dict[str, dict] = json.loads(
            (data_dir / "aliases.json").read_text(encoding="utf-8")
        )

        self.by_id: dict[int, Star] = {s.id: s for s in self.stars}
        self.by_hip: dict[int, Star] = {s.hip: s for s in self.stars if s.hip is not None}
        self._lookup: dict[str, Star] = {}
        self._build_lookup()

    def _build_lookup(self) -> None:
        # Index exact lowercase names, sanskrit names, bayer, aliases, and HIP strings
        for s in self.stars:
            if s.hip is not None:
                self._lookup[f"hip {s.hip}"] = s
                self._lookup[f"hip{s.hip}"] = s
            for candidate in (s.name, s.sanskrit, s.bayer, *s.aliases):
                if candidate:
                    key = candidate.strip().lower()
                    if key not in self._lookup:
                        self._lookup[key] = s
        for key, entry in self.aliases_raw.items():
            hip = entry.get("hip")
            star = self.by_hip.get(int(hip)) if hip is not None else None
            if star is None:
                continue
            self._lookup[key.strip().lower()] = star
            for cand in (entry.get("western"), entry.get("sanskrit"), entry.get("nakshatra"), *(entry.get("extra") or [])):
                if cand:
                    self._lookup[cand.strip().lower()] = star

    def resolve(self, query: str) -> Star:
        q = query.strip().lower()
        if not q:
            raise ValueError("Empty star query")
        if q in self._lookup:
            return self._lookup[q]
        if q.isdigit():
            hip_val = int(q)
            if hip_val in self.by_hip:
                return self.by_hip[hip_val]
            if hip_val in self.by_id:
                return self.by_id[hip_val]
        # Substring fallback sorted by brightness
        matches = self.search(q, limit=1)
        if matches:
            return matches[0]
        raise ValueError(f"Star not found in catalog: '{query}'")

    def search(self, query: str, limit: int = 15) -> list[Star]:
        q = query.strip().lower()
        if not q:
            return self.stars[:limit]
        scored: list[tuple[int, float, Star]] = []
        for s in self.stars:
            names = [n.lower() for n in (s.name, s.sanskrit, s.bayer, *s.aliases) if n]
            if any(n == q for n in names):
                scored.append((0, s.mag, s))
            elif any(n.startswith(q) for n in names):
                scored.append((1, s.mag, s))
            elif any(q in n for n in names) or (s.hip is not None and q in f"hip {s.hip}"):
                scored.append((2, s.mag, s))
        scored.sort(key=lambda t: (t[0], t[1]))
        return [t[2] for t in scored[:limit]]


_CATALOG_SINGLETON: Catalog | None = None


def get_catalog() -> Catalog:
    global _CATALOG_SINGLETON
    if _CATALOG_SINGLETON is None:
        _CATALOG_SINGLETON = Catalog()
    return _CATALOG_SINGLETON
