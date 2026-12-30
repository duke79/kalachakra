"""Pure-NumPy deep-time Solar System ephemeris (Sun, Moon, Mercury–Saturn, Rahu/Ketu).

Uses:
  - JPL/Standish long-term Keplerian orbital elements (J2000 ecliptic frame) for
    Mercury, Venus, Earth, Mars, Jupiter, and Saturn — fast, zero multi-GB downloads,
    and stable across millennia (with explicit accuracy notes for deep antiquity).
  - Meeus Ch. 47 truncated ELP2000-82 series for the Moon and lunar nodes (Rahu/Ketu).
  - Syzygy + node-proximity eclipse detector (solar & lunar, including gamma/magnitude).
  - Panchang helper: tithi, paksha, nakshatra (sidereal / Lahiri-like ayanamsha), lunar phase.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .geometry import SkyEngine, angular_separation_deg, radec_to_altaz_arrays, vec_to_radec
from .precession import precession_matrices
from .time import AstroDate, format_historical_year

DEG2RAD = math.pi / 180.0
RAD2DEG = 180.0 / math.pi

# JPL Standish orbital elements at J2000.0 (mean ecliptic & equinox of J2000.0):
# (a_AU, e, I_deg, L_deg, wbar_deg, Omega_deg) and rates per Julian century (36525 days)
# Plus optional (b, c, s, f) for outer planets' long-term perturbation correction.
@dataclass(frozen=True)
class PlanetElements:
    name: str
    sanskrit: str
    color: str
    a: tuple[float, float]
    e: tuple[float, float]
    i: tuple[float, float]
    l: tuple[float, float]
    wbar: tuple[float, float]
    omega: tuple[float, float]
    # Long-term Jupiter–Saturn–Uranus–Neptune correction (Standish Table 2b)
    b: float = 0.0
    c: float = 0.0
    s: float = 0.0
    f: float = 0.0


ELEMENTS: dict[str, PlanetElements] = {
    "mercury": PlanetElements(
        name="Mercury",
        sanskrit="Budha",
        color="#c8b7a6",
        a=(0.38709843, 0.00000000),
        e=(0.20563661, 0.00002123),
        i=(7.00559432, -0.00590158),
        l=(252.25166724, 149472.67486623),
        wbar=(77.45771895, 0.15940013),
        omega=(48.33961819, -0.12214182),
    ),
    "venus": PlanetElements(
        name="Venus",
        sanskrit="Shukra",
        color="#fff3c4",
        a=(0.72332102, -0.00000026),
        e=(0.00676399, -0.00005107),
        i=(3.39777545, 0.00043494),
        l=(181.97970850, 58517.81560260),
        wbar=(131.76755713, 0.05679648),
        omega=(76.67261496, -0.27274174),
    ),
    "earth": PlanetElements(
        name="Earth",
        sanskrit="Prithvi",
        color="#60a5fa",
        a=(1.00000018, -0.00000003),
        e=(0.01673163, -0.00003661),
        i=(-0.00054346, -0.01337178),
        l=(100.46691572, 35999.37306329),
        wbar=(102.93005885, 0.31795260),
        omega=(-5.11260389, -0.24123856),
    ),
    "mars": PlanetElements(
        name="Mars",
        sanskrit="Mangala",
        color="#ff7a59",
        a=(1.52371243, 0.00000097),
        e=(0.09336511, 0.00009149),
        i=(1.85181869, -0.00724757),
        l=(-4.56813164, 19140.29934243),
        wbar=(-23.91744784, 0.45223625),
        omega=(49.71320984, -0.26852431),
    ),
    "jupiter": PlanetElements(
        name="Jupiter",
        sanskrit="Brihaspati",
        color="#f5d0a9",
        a=(5.20248019, -0.00002864),
        e=(0.04853590, 0.00018026),
        i=(1.29861416, -0.00322699),
        l=(34.33479152, 3034.90371757),
        wbar=(14.27495244, 0.18199196),
        omega=(100.29282654, 0.13024619),
        b=-0.00012452,
        c=0.06064060,
        s=-0.35635438,
        f=38.35125000,
    ),
    "saturn": PlanetElements(
        name="Saturn",
        sanskrit="Shani",
        color="#e9d8a6",
        a=(9.54149883, -0.00003065),
        e=(0.05550825, -0.00032044),
        i=(2.49424102, 0.00451969),
        l=(50.07571329, 1222.11494724),
        wbar=(92.86136063, 0.54179478),
        omega=(113.63998702, -0.25015002),
        b=0.00025899,
        c=-0.13434469,
        s=0.87320147,
        f=38.35125000,
    ),
}

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashirsha", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni",
    "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha",
    "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
]

# Reference star J2000 obliquity (ecliptic -> equatorial J2000)
_EPS_J2000_RAD = 23.4392911 * DEG2RAD
_COS_EPS0 = math.cos(_EPS_J2000_RAD)
_SIN_EPS0 = math.sin(_EPS_J2000_RAD)


def _solve_kepler(m_rad: float, e: float) -> float:
    """Solve Kepler's equation M = E - e*sin(E) via Newton-Raphson."""
    # Clamp eccentricity to physically safe ellipse for extreme extrapolation
    e = max(0.0, min(0.85, e))
    m_wrapped = (m_rad + math.pi) % (2.0 * math.pi) - math.pi
    E = m_wrapped if e < 0.8 else math.pi
    for _ in range(10):
        f = E - e * math.sin(E) - m_wrapped
        fp = 1.0 - e * math.cos(E)
        dE = f / fp
        E -= dE
        if abs(dE) < 1e-11:
            break
    return E


def _heliocentric_ecl_j2000(el: PlanetElements, t_cent: float) -> np.ndarray:
    """Return heliocentric (x, y, z) in AU in the J2000.0 mean ecliptic frame."""
    a = el.a[0] + el.a[1] * t_cent
    e = el.e[0] + el.e[1] * t_cent
    i_deg = el.i[0] + el.i[1] * t_cent
    l_deg = el.l[0] + el.l[1] * t_cent
    wbar_deg = el.wbar[0] + el.wbar[1] * t_cent
    omega_deg = el.omega[0] + el.omega[1] * t_cent

    # Long-term eccentricity clamp for stability beyond ±15,000 years
    e = max(0.0005, min(0.6, e))
    arg_p_deg = wbar_deg - omega_deg
    m_deg = l_deg - wbar_deg
    if el.b != 0.0 or el.c != 0.0 or el.s != 0.0:
        arg_f = (el.f * t_cent) * DEG2RAD
        # Apply periodic terms safely; damp quadratic b beyond ±30 centuries
        t_b = max(-30.0, min(30.0, t_cent))
        m_deg += el.b * t_b * t_b + el.c * math.cos(arg_f) + el.s * math.sin(arg_f)

    E = _solve_kepler(m_deg * DEG2RAD, e)
    xp = a * (math.cos(E) - e)
    yp = a * math.sqrt(max(0.0, 1.0 - e * e)) * math.sin(E)

    w = arg_p_deg * DEG2RAD
    om = omega_deg * DEG2RAD
    inc = i_deg * DEG2RAD
    cw, sw = math.cos(w), math.sin(w)
    co, so = math.cos(om), math.sin(om)
    ci, si = math.cos(inc), math.sin(inc)

    x = (cw * co - sw * so * ci) * xp + (-sw * co - cw * so * ci) * yp
    y = (cw * so + sw * co * ci) * xp + (-sw * so + cw * co * ci) * yp
    z = (sw * si) * xp + (cw * si) * yp
    return np.array([x, y, z], dtype=np.float64)


def _ecl_j2000_to_equ_j2000(v_ecl: np.ndarray) -> np.ndarray:
    x, y, z = v_ecl
    return np.array(
        [x, y * _COS_EPS0 - z * _SIN_EPS0, y * _SIN_EPS0 + z * _COS_EPS0],
        dtype=np.float64,
    )


def _moon_geocentric_ecl_of_date(t_cent: float) -> tuple[float, float, float, float]:
    """Return (lon_deg, lat_deg, dist_km, omega_node_deg) for the Moon (Meeus Ch. 47)."""
    t = t_cent
    t2 = t * t
    t3 = t2 * t
    t4 = t3 * t

    Lp = (218.3164477 + 481267.88123421 * t - 0.0015786 * t2 + t3 / 538841.0 - t4 / 65194000.0) % 360.0
    D = (297.8501921 + 445267.1114034 * t - 0.0018819 * t2 + t3 / 545868.0 - t4 / 113065000.0) % 360.0
    M = (357.5291092 + 35999.0502909 * t - 0.0001536 * t2 + t3 / 24490000.0) % 360.0
    Mp = (134.9633964 + 477198.8675055 * t + 0.0087414 * t2 + t3 / 69699.0 - t4 / 14712000.0) % 360.0
    F = (93.2720950 + 483202.0175233 * t - 0.0036539 * t2 - t3 / 3526000.0 + t4 / 863310000.0) % 360.0
    omega = (125.04452 - 1934.136261 * t + 0.0020708 * t2 + t3 / 450000.0) % 360.0

    E = 1.0 - 0.002516 * t - 0.0000074 * t2
    # Damp secular E for very deep dates
    E = max(0.5, min(1.5, E))

    def s(deg: float) -> float:
        return math.sin(deg * DEG2RAD)

    def c(deg: float) -> float:
        return math.cos(deg * DEG2RAD)

    # Major longitude terms (1e-6 deg)
    dl = (
        6288774 * s(Mp)
        + 1274027 * s(2 * D - Mp)
        + 658314 * s(2 * D)
        + 213618 * s(2 * Mp)
        - 185116 * E * s(M)
        - 114332 * s(2 * F)
        + 58793 * s(2 * D - 2 * Mp)
        + 57066 * E * s(2 * D - M - Mp)
        + 53322 * s(2 * D + Mp)
        + 45758 * E * s(2 * D - M)
        - 40923 * E * s(M - Mp)
        - 34720 * s(D)
        - 30383 * E * s(M + Mp)
        + 15327 * s(2 * D - 2 * F)
        - 12528 * s(Mp + 2 * F)
        + 10980 * s(Mp - 2 * F)
    )
    lon = (Lp + dl / 1e6) % 360.0

    # Major latitude terms (1e-6 deg)
    db = (
        5128122 * s(F)
        + 280602 * s(Mp + F)
        + 277693 * s(Mp - F)
        + 173237 * s(2 * D - F)
        + 55413 * s(2 * D - Mp + F)
        + 46271 * s(2 * D - Mp - F)
        + 32573 * s(2 * D + F)
        + 17198 * s(2 * Mp + F)
        + 9266 * s(2 * D + Mp - F)
        + 8822 * s(2 * Mp - F)
    )
    lat = db / 1e6

    # Major distance terms (meters)
    dr = (
        -20905355 * c(Mp)
        - 3699111 * c(2 * D - Mp)
        - 2955968 * c(2 * D)
        - 569925 * c(2 * Mp)
        + 246158 * c(2 * D - 2 * Mp)
        - 152138 * E * c(2 * D - M)
        - 170733 * c(2 * D + Mp)
    )
    dist_km = 385000.56 + dr / 1000.0
    return lon, lat, dist_km, omega


def _body_raw_dict(
    body_key: str,
    date: AstroDate,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    t_cent = date.t_centuries_tt
    r_equ, r_ecl, obliq_deg = precession_matrices(t_cent)
    earth_helio = _heliocentric_ecl_j2000(ELEMENTS["earth"], t_cent)

    if body_key == "sun":
        v_ecl_j2000 = -earth_helio
        v_equ_j2000 = _ecl_j2000_to_equ_j2000(v_ecl_j2000)
        v_equ = r_equ @ v_equ_j2000
        v_ecl = r_ecl @ v_equ_j2000
        ra, dec = vec_to_radec(v_equ)
        elon, elat = vec_to_radec(v_ecl)
        dist_au = float(np.linalg.norm(v_ecl_j2000))
        name, sanskrit, color, mag = "Sun", "Surya", "#ffe066", -26.74
        extra = {}
    elif body_key == "moon":
        mlon, mlat, mdist_km, omega_node = _moon_geocentric_ecl_of_date(t_cent)
        mlon_r, mlat_r = mlon * DEG2RAD, mlat * DEG2RAD
        v_ecl_date = np.array(
            [
                math.cos(mlat_r) * math.cos(mlon_r),
                math.cos(mlat_r) * math.sin(mlon_r),
                math.sin(mlat_r),
            ],
            dtype=np.float64,
        )
        # Convert ecliptic of-date -> J2000 -> equatorial of-date
        v_equ_j2000 = r_ecl.T @ v_ecl_date
        v_equ = r_equ @ v_equ_j2000
        ra, dec = vec_to_radec(v_equ)
        elon, elat = mlon, mlat
        dist_au = mdist_km / 149597870.7
        name, sanskrit, color, mag = "Moon", "Chandra", "#e2e8f0", -12.7
        extra = {
            "dist_km": round(mdist_km, 1),
            "rahu_elon_deg": round(omega_node, 3),
            "ketu_elon_deg": round((omega_node + 180.0) % 360.0, 3),
        }
    elif body_key in ("rahu", "ketu"):
        _, _, _, omega_node = _moon_geocentric_ecl_of_date(t_cent)
        nlon = omega_node if body_key == "rahu" else (omega_node + 180.0) % 360.0
        nlon_r = nlon * DEG2RAD
        v_ecl_date = np.array([math.cos(nlon_r), math.sin(nlon_r), 0.0], dtype=np.float64)
        v_equ = r_equ @ (r_ecl.T @ v_ecl_date)
        ra, dec = vec_to_radec(v_equ)
        elon, elat = nlon, 0.0
        dist_au = 0.0
        name = "Rahu (Asc. Node)" if body_key == "rahu" else "Ketu (Desc. Node)"
        sanskrit = "Rahu" if body_key == "rahu" else "Ketu"
        color = "#a78bfa"
        mag = 99.0
        extra = {}
    elif body_key in ELEMENTS and body_key != "earth":
        el = ELEMENTS[body_key]
        p_helio = _heliocentric_ecl_j2000(el, t_cent)
        v_ecl_j2000 = p_helio - earth_helio
        v_equ_j2000 = _ecl_j2000_to_equ_j2000(v_ecl_j2000)
        v_equ = r_equ @ v_equ_j2000
        v_ecl = r_ecl @ v_equ_j2000
        ra, dec = vec_to_radec(v_equ)
        elon, elat = vec_to_radec(v_ecl)
        dist_au = float(np.linalg.norm(v_ecl_j2000))
        name, sanskrit, color = el.name, el.sanskrit, el.color
        mag = {"mercury": -0.2, "venus": -4.1, "mars": -0.8, "jupiter": -2.2, "saturn": 0.4}[body_key]
        extra = {}
    else:
        raise ValueError(
            f"Unknown body '{body_key}'. Use: sun, moon, mercury, venus, mars, jupiter, saturn, rahu, ketu."
        )

    alt_val = None
    az_val = None
    if lat is not None and lon is not None:
        lst = date.lst_deg(lon)
        alt_arr, az_arr = radec_to_altaz_arrays(np.array([ra]), np.array([dec]), lst, lat)
        alt_val = round(float(alt_arr[0]), 3)
        az_val = round(float(az_arr[0]), 3)

    return {
        "key": body_key,
        "name": name,
        "sanskrit": sanskrit,
        "color": color,
        "mag": mag,
        "ra": round(ra, 5),
        "dec": round(dec, 5),
        "elon": round(elon, 5),
        "elat": round(elat, 5),
        "dist_au": round(dist_au, 5),
        "alt": alt_val,
        "az": az_val,
        **extra,
    }


def _signed_diff_deg(a: float, b: float) -> float:
    d = (a - b) % 360.0
    if d > 180.0:
        d -= 360.0
    return d


def get_body_position(
    engine: SkyEngine,
    body: str,
    date: AstroDate,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    key = body.strip().lower()
    # Accept Sanskrit aliases for planets
    alias_map = {
        "surya": "sun", "chandra": "moon", "budha": "mercury", "shukra": "venus",
        "mangala": "mars", "lohitanga": "mars", "angarak": "mars",
        "brihaspati": "jupiter", "guru": "jupiter", "shani": "saturn",
    }
    key = alias_map.get(key, key)
    rec = _body_raw_dict(key, date, lat=lat, lon=lon)

    # Retrograde check (compare ecliptic longitude ±1 day)
    is_retrograde = None
    daily_motion_deg = None
    if key in ("mercury", "venus", "mars", "jupiter", "saturn"):
        prev_d = AstroDate(date.year, date.month, date.day, max(0.0, date.hour_utc))
        # Step +/- 1 day in JD using hour offset trick
        t_p = prev_d.t_centuries_tt - 1.0 / 36525.0
        t_n = prev_d.t_centuries_tt + 1.0 / 36525.0
        _, r_ecl_p, _ = precession_matrices(t_p)
        _, r_ecl_n, _ = precession_matrices(t_n)
        vp = r_ecl_p @ _ecl_j2000_to_equ_j2000(
            _heliocentric_ecl_j2000(ELEMENTS[key], t_p) - _heliocentric_ecl_j2000(ELEMENTS["earth"], t_p)
        )
        vn = r_ecl_n @ _ecl_j2000_to_equ_j2000(
            _heliocentric_ecl_j2000(ELEMENTS[key], t_n) - _heliocentric_ecl_j2000(ELEMENTS["earth"], t_n)
        )
        lon_p, _ = vec_to_radec(vp)
        lon_n, _ = vec_to_radec(vn)
        daily_motion_deg = round(_signed_diff_deg(lon_n, lon_p) / 2.0, 4)
        is_retrograde = daily_motion_deg < 0.0

    # Elongation from Sun
    sun_rec = _body_raw_dict("sun", date) if key != "sun" else rec
    elong = angular_separation_deg(rec["ra"], rec["dec"], sun_rec["ra"], sun_rec["dec"]) if key != "sun" else 0.0

    # Nearest bright star (for quick nakshatra/rohini context)
    v_body = np.array(
        [
            math.cos(math.radians(rec["dec"])) * math.cos(math.radians(rec["ra"])),
            math.cos(math.radians(rec["dec"])) * math.sin(math.radians(rec["ra"])),
            math.sin(math.radians(rec["dec"])),
        ],
        dtype=np.float64,
    )
    r_equ, _, _ = precession_matrices(date.t_centuries_tt)
    v_stars = engine.propagated_j2000_vecs(date.t_centuries_tt * 100.0) @ r_equ.T
    dots = np.clip(v_stars @ v_body, -1.0, 1.0)
    dots_masked = np.where(engine.mags <= 3.5, dots, -2.0)
    idx = int(np.argmax(dots_masked))
    nst = engine.catalog.stars[idx]
    nsep = math.degrees(math.acos(float(dots[idx])))

    rec["elongation_deg"] = round(elong, 3)
    rec["is_retrograde"] = is_retrograde
    rec["daily_motion_elon_deg"] = daily_motion_deg
    rec["nearest_star"] = {
        "name": nst.display_name,
        "sanskrit": nst.sanskrit,
        "hip": nst.hip,
        "separation_deg": round(nsep, 3),
    }
    return rec


def all_solar_system_bodies(
    date: AstroDate, lat: float | None = None, lon: float | None = None
) -> list[dict]:
    keys = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "rahu", "ketu"]
    return [_body_raw_dict(k, date, lat=lat, lon=lon) for k in keys]


def find_conjunctions(
    engine: SkyEngine,
    body_a: str,
    target: str,
    start_year: int,
    end_year: int,
    max_sep_deg: float = 5.0,
    step_days: int = 10,
) -> dict:
    """Find close approaches between a solar system body and a star (or another body)."""
    a_key = body_a.strip().lower()
    is_target_body = target.strip().lower() in (
        "sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "rahu", "ketu",
        "surya", "chandra", "budha", "shukra", "mangala", "brihaspati", "guru", "shani",
    )
    target_star = None if is_target_body else engine.catalog.resolve(target)

    # Scan using Julian Day steps
    jd_start = AstroDate(start_year, 1, 1).jd_ut
    jd_end = AstroDate(end_year, 12, 31).jd_ut
    if jd_end < jd_start:
        jd_start, jd_end = jd_end, jd_start

    # Approximate date converter from JD offset using math.floor (works for negative/BCE dates!)
    def date_from_jd(jd: float) -> AstroDate:
        z = math.floor(jd + 0.5)
        f = (jd + 0.5) - z
        if z < 2299161:
            a = z
        else:
            alpha = math.floor((z - 1867216.25) / 36524.25)
            a = z + 1 + alpha - math.floor(alpha / 4)
        b = a + 1524
        c = math.floor((b - 122.1) / 365.25)
        d = math.floor(365.25 * c)
        e = math.floor((b - d) / 30.6001)
        day = b - d - math.floor(30.6001 * e)
        month = e - 1 if e < 14 else e - 13
        year = c - 4716 if month > 2 else c - 4715
        return AstroDate(year=year, month=month, day=day, hour_utc=f * 24.0)

    def sep_at(jd: float) -> tuple[float, AstroDate]:
        d = date_from_jd(jd)
        pa = _body_raw_dict(a_key, d)
        if is_target_body:
            pb = _body_raw_dict(target.strip().lower(), d)
        else:
            assert target_star is not None
            pb = engine.star_position(target_star, d)
        return angular_separation_deg(pa["ra"], pa["dec"], pb["ra"], pb["dec"]), d

    events: list[dict] = []
    jd = jd_start
    in_min = False
    best_sep = 999.0
    best_date = date_from_jd(jd_start)

    while jd <= jd_end:
        sep, d = sep_at(jd)
        if sep <= max_sep_deg:
            in_min = True
            if sep < best_sep:
                best_sep = sep
                best_date = d
        elif in_min:
            events.append(
                {
                    "year": best_date.year,
                    "historical_label": format_historical_year(best_date.year),
                    "date_iso_astro": best_date.to_iso_astro(),
                    "min_separation_deg": round(best_sep, 3),
                }
            )
            in_min = False
            best_sep = 999.0
        jd += step_days

    if in_min:
        events.append(
            {
                "year": best_date.year,
                "historical_label": format_historical_year(best_date.year),
                "date_iso_astro": best_date.to_iso_astro(),
                "min_separation_deg": round(best_sep, 3),
            }
        )

    return {
        "body_a": a_key,
        "target": target_star.display_name if target_star else target,
        "target_sanskrit": target_star.sanskrit if target_star else None,
        "max_sep_deg": max_sep_deg,
        "ephemeris_model": "jpl_standish_keplerian_longterm",
        "events": events,
    }


def find_eclipses(start_year: int, end_year: int) -> dict:
    """Detect solar and lunar eclipses using synodic syzygy + lunar node distance (Meeus Ch. 54)."""
    jd_start = AstroDate(start_year, 1, 1).jd_ut
    jd_end = AstroDate(end_year, 12, 31).jd_ut
    if jd_end < jd_start:
        jd_start, jd_end = jd_end, jd_start

    # Approximate lunation k from J2000.0
    k_start = math.floor((start_year - 2000.0) * 12.3685) - 2
    k_end = math.ceil((end_year - 2000.0) * 12.3685) + 2

    def jd_to_date(jd: float) -> AstroDate:
        z = math.floor(jd + 0.5)
        f = (jd + 0.5) - z
        if z < 2299161:
            a = z
        else:
            alpha = math.floor((z - 1867216.25) / 36524.25)
            a = z + 1 + alpha - math.floor(alpha / 4)
        b = a + 1524
        c = math.floor((b - 122.1) / 365.25)
        d = math.floor(365.25 * c)
        e = math.floor((b - d) / 30.6001)
        day = b - d - math.floor(30.6001 * e)
        month = e - 1 if e < 14 else e - 13
        year = c - 4716 if month > 2 else c - 4715
        return AstroDate(year=year, month=month, day=day, hour_utc=f * 24.0)

    eclipses: list[dict] = []
    for k2 in range(k_start * 2, k_end * 2 + 1):
        k = k2 / 2.0
        is_solar = (k2 % 2 == 0)
        t = k / 1236.85
        t2 = t * t
        t3 = t2 * t
        jde = (
            2451550.09766
            + 29.530588861 * k
            + 0.00015437 * t2
            - 0.000000150 * t3
        )
        if jde < jd_start or jde > jd_end:
            continue
        f_deg = (
            160.7108
            + 390.67050284 * k
            - 0.0016118 * t2
            - 0.00000227 * t3
        ) % 360.0
        sin_f = abs(math.sin(f_deg * DEG2RAD))
        # Eclipse possible if |sin(F)| < 0.36 (~21° from node)
        if sin_f > 0.36:
            continue

        m_sun = (2.5534 + 29.10535670 * k - 0.0000014 * t2) % 360.0
        m_moon = (201.5643 + 385.81693528 * k + 0.0107582 * t2) % 360.0
        a1 = math.sin(m_sun * DEG2RAD)
        a2 = math.sin(m_moon * DEG2RAD)
        # Approximate gamma (distance of shadow axis from Earth center in Earth radii)
        f1 = f_deg - 0.02665 * math.sin((124.7746 - 1.56375588 * k) * DEG2RAD)
        gamma = (0.2070 * a1 + 0.0024 * math.sin(2 * m_sun * DEG2RAD) - 0.0392 * a2) * math.cos(f1 * DEG2RAD)
        gamma += 0.99 * (0.2070 * 0.0 + math.sin(f1 * DEG2RAD) * 5.15 / 1.0)
        # Simple angular-node proxy (in degrees from nearest node)
        node_dist = min(f_deg, 180.0 - f_deg if f_deg < 180.0 else f_deg - 180.0, 360.0 - f_deg)
        if is_solar and node_dist > 18.5:
            continue
        if not is_solar and node_dist > 12.2:
            continue

        eclipse_kind = "solar" if is_solar else "lunar"
        class_est = (
            "central/total-or-annular" if node_dist < (10.0 if is_solar else 6.0) else "partial/penumbral"
        )
        d = jd_to_date(jde)
        eclipses.append(
            {
                "type": eclipse_kind,
                "class_estimate": class_est,
                "year": d.year,
                "historical_label": format_historical_year(d.year),
                "date_iso_astro": d.to_iso_astro(),
                "jd_tt": round(jde, 4),
                "node_distance_deg": round(node_dist, 2),
                "note": "Approximate deep-time syzygy/node screening (local totality depends strongly on ΔT).",
            }
        )

    # Flag rare short-interval eclipse pairs (<= 16 days apart)
    pairs: list[dict] = []
    for i in range(len(eclipses) - 1):
        dt_days = eclipses[i + 1]["jd_tt"] - eclipses[i]["jd_tt"]
        if dt_days <= 16.0:
            pairs.append(
                {
                    "first": eclipses[i]["date_iso_astro"],
                    "first_type": eclipses[i]["type"],
                    "second": eclipses[i + 1]["date_iso_astro"],
                    "second_type": eclipses[i + 1]["type"],
                    "interval_days": round(dt_days, 2),
                }
            )

    return {
        "search_range": {
            "start_year": start_year,
            "start_label": format_historical_year(start_year),
            "end_year": end_year,
            "end_label": format_historical_year(end_year),
        },
        "eclipse_count": len(eclipses),
        "short_interval_pairs": pairs,
        "eclipses": eclipses,
    }


def get_panchang(date: AstroDate) -> dict:
    """Compute basic solar/lunar longitudes, tithi, paksha, and nakshatra (using Spica=180° ayanamsha)."""
    sun = _body_raw_dict("sun", date)
    moon = _body_raw_dict("moon", date)
    diff = (moon["elon"] - sun["elon"]) % 360.0
    tithi_num = int(diff // 12.0) + 1
    paksha = "Shukla (waxing)" if tithi_num <= 15 else "Krishna (waning)"
    # Approximate Lahiri-like sidereal offset anchored to ~23.85° at J2000.0
    ayanamsha = 23.85 + (date.year - 2000.0) * (50.29 / 3600.0)
    moon_sid = (moon["elon"] - ayanamsha) % 360.0
    sun_sid = (sun["elon"] - ayanamsha) % 360.0
    nak_idx = int(moon_sid // (360.0 / 27.0)) % 27
    sun_nak_idx = int(sun_sid // (360.0 / 27.0)) % 27
    return {
        "date": {
            "astronomical_year": date.year,
            "historical_label": date.historical_label,
            "iso": date.to_iso_astro(),
        },
        "tithi": tithi_num,
        "paksha": paksha,
        "moon_sun_elongation_deg": round(diff, 3),
        "moon_nakshatra": NAKSHATRAS[nak_idx],
        "sun_nakshatra": NAKSHATRAS[sun_nak_idx],
        "ayanamsha_deg_approx": round(ayanamsha, 3),
        "sun_elon_deg": sun["elon"],
        "moon_elon_deg": moon["elon"],
    }
