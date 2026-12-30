"""Vectorized 3D proper motion propagation and spherical coordinate transforms."""

from __future__ import annotations

import math

import numpy as np

from .catalog import Catalog, Star
from .precession import model_label_for_year, precession_matrices
from .time import AstroDate

# Conversion factors
MAS_PER_YR_TO_RAD_PER_YR = (math.pi / (180.0 * 3600.0)) / 1000.0
KM_S_TO_PC_PER_YR = 1.0227121650537077e-6  # (km/s) -> (pc/yr)


def radec_to_vec(ra_deg: float, dec_deg: float) -> np.ndarray:
    r = math.radians(ra_deg)
    d = math.radians(dec_deg)
    cd = math.cos(d)
    return np.array([cd * math.cos(r), cd * math.sin(r), math.sin(d)], dtype=np.float64)


def vec_to_radec(v: np.ndarray) -> tuple[float, float]:
    norm = float(np.linalg.norm(v))
    if norm == 0.0:
        return 0.0, 0.0
    x, y, z = v / norm
    ra = math.degrees(math.atan2(y, x)) % 360.0
    dec = math.degrees(math.asin(max(-1.0, min(1.0, float(z)))))
    return ra, dec


def vecs_to_radec(vecs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    u = vecs / np.where(norms == 0.0, 1.0, norms)
    ra = np.degrees(np.arctan2(u[:, 1], u[:, 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(u[:, 2], -1.0, 1.0)))
    return ra, dec


def radec_to_altaz_arrays(
    ra_deg: np.ndarray, dec_deg: np.ndarray, lst_deg: float, lat_deg: float
) -> tuple[np.ndarray, np.ndarray]:
    """Convert equatorial (of-date) RA/Dec arrays to Alt/Az (N=0, E=90)."""
    ha = np.radians((lst_deg - ra_deg) % 360.0)
    dec = np.radians(dec_deg)
    lat = math.radians(lat_deg)
    sin_lat, cos_lat = math.sin(lat), math.cos(lat)
    sin_dec, cos_dec = np.sin(dec), np.cos(dec)
    cos_ha, sin_ha = np.cos(ha), np.sin(ha)

    sin_alt = sin_dec * sin_lat + cos_dec * cos_lat * cos_ha
    alt = np.degrees(np.arcsin(np.clip(sin_alt, -1.0, 1.0)))
    y = -sin_ha * cos_dec
    x = sin_dec * cos_lat - cos_dec * sin_lat * cos_ha
    az = np.degrees(np.arctan2(y, x)) % 360.0
    return alt, az


def angular_separation_deg(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    v1 = radec_to_vec(ra1, dec1)
    v2 = radec_to_vec(ra2, dec2)
    dot = float(np.clip(np.dot(v1, v2), -1.0, 1.0))
    return math.degrees(math.acos(dot))


def propagate_star_j2000_vec(star: Star, t_years_from_j2000: float) -> np.ndarray:
    """Propagate a single star's direction vector in J2000.0 frame using 3D space motion."""
    ra = math.radians(star.ra)
    dec = math.radians(star.dec)
    sin_ra, cos_ra = math.sin(ra), math.cos(ra)
    sin_dec, cos_dec = math.sin(dec), math.cos(dec)

    r_hat = np.array([cos_dec * cos_ra, cos_dec * sin_ra, sin_dec], dtype=np.float64)
    east_hat = np.array([-sin_ra, cos_ra, 0.0], dtype=np.float64)
    north_hat = np.array([-sin_dec * cos_ra, -sin_dec * sin_ra, cos_dec], dtype=np.float64)

    pmra_rad = star.pmra * MAS_PER_YR_TO_RAD_PER_YR
    pmdec_rad = star.pmdec * MAS_PER_YR_TO_RAD_PER_YR

    if star.dist_pc is not None and star.dist_pc > 0.0:
        r0 = r_hat * star.dist_pc
        v_tan = star.dist_pc * (pmra_rad * east_hat + pmdec_rad * north_hat)
        v_rad = (star.rv * KM_S_TO_PC_PER_YR) * r_hat
        pos = r0 + (v_tan + v_rad) * t_years_from_j2000
        return pos / np.linalg.norm(pos)
    else:
        vec = r_hat + (pmra_rad * east_hat + pmdec_rad * north_hat) * t_years_from_j2000
        return vec / np.linalg.norm(vec)


class SkyEngine:
    """Precomputes NumPy arrays for fast vectorized sky snapshots & deep-time sweeps."""

    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog
        n = len(catalog.stars)
        ra = np.array([math.radians(s.ra) for s in catalog.stars], dtype=np.float64)
        dec = np.array([math.radians(s.dec) for s in catalog.stars], dtype=np.float64)
        sin_ra, cos_ra = np.sin(ra), np.cos(ra)
        sin_dec, cos_dec = np.sin(dec), np.cos(dec)

        self.r_hat = np.stack([cos_dec * cos_ra, cos_dec * sin_ra, sin_dec], axis=1)
        east_hat = np.stack([-sin_ra, cos_ra, np.zeros(n)], axis=1)
        north_hat = np.stack([-sin_dec * cos_ra, -sin_dec * sin_ra, cos_dec], axis=1)

        pmra_rad = np.array([s.pmra * MAS_PER_YR_TO_RAD_PER_YR for s in catalog.stars])
        pmdec_rad = np.array([s.pmdec * MAS_PER_YR_TO_RAD_PER_YR for s in catalog.stars])
        rv_pc_yr = np.array([s.rv * KM_S_TO_PC_PER_YR for s in catalog.stars])
        dist = np.array(
            [s.dist_pc if (s.dist_pc is not None and s.dist_pc > 0) else 10000.0 for s in catalog.stars],
            dtype=np.float64,
        )

        # Store 3D position (pc) and velocity (pc/yr) in J2000.0 frame
        self.r0_pc = self.r_hat * dist[:, None]
        v_tan = dist[:, None] * (pmra_rad[:, None] * east_hat + pmdec_rad[:, None] * north_hat)
        v_rad = rv_pc_yr[:, None] * self.r_hat
        self.v_pc_yr = v_tan + v_rad

        self.mags = np.array([s.mag for s in catalog.stars], dtype=np.float64)

    def propagated_j2000_vecs(self, t_years: float) -> np.ndarray:
        pos = self.r0_pc + self.v_pc_yr * t_years
        norms = np.linalg.norm(pos, axis=1, keepdims=True)
        return pos / np.where(norms == 0.0, 1.0, norms)

    def time_metadata(
        self, date: AstroDate, lat: float | None = None, lon: float | None = None
    ) -> dict:
        _, _, obliquity_deg = precession_matrices(date.t_centuries_tt)
        lst = date.lst_deg(lon) if (lat is not None and lon is not None) else None
        model = model_label_for_year(date.year)
        notes = [
            "Astronomical year numbering is used (year 0 = 1 BCE, -5560 = 5561 BCE).",
            f"Precession & obliquity model: {model} (valid ±200,000 years).",
            "Proper motion applied in 3D Cartesian space (distance + PM + RV).",
        ]
        if abs(date.year - 2000) > 2000:
            notes.append(
                f"ΔT uncertainty is ~±{date.delta_t_uncertainty:.0f}s; local Alt/Az and rising times carry corresponding rotational phase uncertainty."
            )
        return {
            "astronomical_year": date.year,
            "historical_label": date.historical_label,
            "month": date.month,
            "day": date.day,
            "hour_utc": date.hour_utc,
            "julian_date_ut": round(date.jd_ut, 6),
            "julian_date_tt": round(date.jd_tt, 6),
            "delta_t_seconds": round(date.delta_t, 2),
            "delta_t_uncertainty_seconds": date.delta_t_uncertainty,
            "precession_model": model,
            "obliquity_deg": round(obliquity_deg, 6),
            "lst_deg": round(lst, 4) if lst is not None else None,
            "observer": {"lat": lat, "lon": lon} if (lat is not None and lon is not None) else None,
            "notes": notes,
        }

    def star_position(
        self, star: Star, date: AstroDate, lat: float | None = None, lon: float | None = None
    ) -> dict:
        t_cent = date.t_centuries_tt
        t_yr = t_cent * 100.0
        r_equ, r_ecl, _ = precession_matrices(t_cent)
        v_j2000 = propagate_star_j2000_vec(star, t_yr)
        v_equ = r_equ @ v_j2000
        v_ecl = r_ecl @ v_j2000
        ra, dec = vec_to_radec(v_equ)
        elon, elat = vec_to_radec(v_ecl)

        alt_val = None
        az_val = None
        if lat is not None and lon is not None:
            lst = date.lst_deg(lon)
            alt_arr, az_arr = radec_to_altaz_arrays(
                np.array([ra]), np.array([dec]), lst, lat
            )
            alt_val = round(float(alt_arr[0]), 4)
            az_val = round(float(az_arr[0]), 4)

        return {
            "id": star.id,
            "hip": star.hip,
            "name": star.display_name,
            "bayer": star.bayer,
            "con": star.con,
            "sanskrit": star.sanskrit,
            "aliases": list(star.aliases),
            "mag": star.mag,
            "bv": star.bv,
            "ra": round(ra, 6),
            "dec": round(dec, 6),
            "ra_j2000": round(star.ra, 6),
            "dec_j2000": round(star.dec, 6),
            "elon": round(elon, 6),
            "elat": round(elat, 6),
            "alt": alt_val,
            "az": az_val,
        }

    def cardinal_points(
        self, date: AstroDate, lat: float | None = None, lon: float | None = None
    ) -> list[dict]:
        t_cent = date.t_centuries_tt
        t_yr = t_cent * 100.0
        r_equ, r_ecl, _ = precession_matrices(t_cent)
        v_stars_j2000 = self.propagated_j2000_vecs(t_yr)
        v_stars_equ = v_stars_j2000 @ r_equ.T
        v_stars_ecl = v_stars_j2000 @ r_ecl.T
        bright_mask = self.mags <= 4.0

        # Define cardinal directions in mean-of-date frames
        specs = [
            ("ncp", "North Celestial Pole", r_equ.T @ np.array([0.0, 0.0, 1.0]), 0.0, 90.0, None),
            ("scp", "South Celestial Pole", r_equ.T @ np.array([0.0, 0.0, -1.0]), 0.0, -90.0, None),
            ("vernal_equinox", "Vernal Equinox (0°)", r_ecl.T @ np.array([1.0, 0.0, 0.0]), None, None, 0.0),
            ("summer_solstice", "Summer Solstice (90°)", r_ecl.T @ np.array([0.0, 1.0, 0.0]), None, None, 90.0),
            ("autumnal_equinox", "Autumnal Equinox (180°)", r_ecl.T @ np.array([-1.0, 0.0, 0.0]), None, None, 180.0),
            ("winter_solstice", "Winter Solstice (270°)", r_ecl.T @ np.array([0.0, -1.0, 0.0]), None, None, 270.0),
        ]

        lst = date.lst_deg(lon) if (lat is not None and lon is not None) else None
        out: list[dict] = []
        for key, label, v_j2000, ra_fixed, dec_fixed, elon_fixed in specs:
            v_equ = r_equ @ v_j2000
            ra, dec = vec_to_radec(v_equ)
            if ra_fixed is not None:
                ra = ra_fixed
            if dec_fixed is not None:
                dec = dec_fixed

            # Nearest bright star (mag <= 4.0)
            dots = np.clip(v_stars_j2000 @ v_j2000, -1.0, 1.0)
            dots_masked = np.where(bright_mask, dots, -2.0)
            best_idx = int(np.argmax(dots_masked))
            best_star = self.catalog.stars[best_idx]
            sep_deg = math.degrees(math.acos(float(dots[best_idx])))

            alt_val = None
            az_val = None
            if lst is not None and lat is not None:
                alt_arr, az_arr = radec_to_altaz_arrays(np.array([ra]), np.array([dec]), lst, lat)
                alt_val = round(float(alt_arr[0]), 3)
                az_val = round(float(az_arr[0]), 3)

            out.append(
                {
                    "key": key,
                    "label": label,
                    "ra": round(ra, 5),
                    "dec": round(dec, 5),
                    "elon": elon_fixed,
                    "alt": alt_val,
                    "az": az_val,
                    "nearest_star": {
                        "id": best_star.id,
                        "name": best_star.display_name,
                        "sanskrit": best_star.sanskrit,
                        "mag": best_star.mag,
                        "separation_deg": round(sep_deg, 3),
                    },
                }
            )
        return out

    def full_sky(
        self,
        date: AstroDate,
        lat: float | None = None,
        lon: float | None = None,
        mag_limit: float = 6.5,
    ) -> dict:
        t_cent = date.t_centuries_tt
        t_yr = t_cent * 100.0
        r_equ, r_ecl, _ = precession_matrices(t_cent)
        v_j2000 = self.propagated_j2000_vecs(t_yr)
        v_equ = v_j2000 @ r_equ.T
        v_ecl = v_j2000 @ r_ecl.T
        ra_arr, dec_arr = vecs_to_radec(v_equ)
        elon_arr, elat_arr = vecs_to_radec(v_ecl)

        alt_arr = None
        az_arr = None
        if lat is not None and lon is not None:
            lst = date.lst_deg(lon)
            alt_arr, az_arr = radec_to_altaz_arrays(ra_arr, dec_arr, lst, lat)

        stars_out: list[dict] = []
        for i, s in enumerate(self.catalog.stars):
            if s.mag > mag_limit and not s.sanskrit:
                continue
            stars_out.append(
                {
                    "id": s.id,
                    "hip": s.hip,
                    "name": s.name,
                    "bayer": s.bayer,
                    "con": s.con,
                    "sanskrit": s.sanskrit,
                    "mag": s.mag,
                    "bv": s.bv,
                    "ra": round(float(ra_arr[i]), 5),
                    "dec": round(float(dec_arr[i]), 5),
                    "ra_j2000": s.ra,
                    "dec_j2000": s.dec,
                    "elon": round(float(elon_arr[i]), 5),
                    "elat": round(float(elat_arr[i]), 5),
                    "alt": round(float(alt_arr[i]), 3) if alt_arr is not None else None,
                    "az": round(float(az_arr[i]), 3) if az_arr is not None else None,
                }
            )

        return {
            "meta": self.time_metadata(date, lat=lat, lon=lon),
            "stars": stars_out,
            "cardinals": self.cardinal_points(date, lat=lat, lon=lon),
            "star_count": len(stars_out),
        }
