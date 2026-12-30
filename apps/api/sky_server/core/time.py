"""Time systems, astronomical/BCE year conversion, Julian Date, ΔT, and sidereal time."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

J2000_JD = 2451545.0
DAYS_PER_JULIAN_CENTURY = 36525.0


@dataclass(frozen=True)
class AstroDate:
    """Date using astronomical year numbering (0 = 1 BCE, -5560 = 5561 BCE)."""

    year: int
    month: int = 1
    day: int = 1
    hour_utc: float = 0.0

    @property
    def historical_label(self) -> str:
        return format_historical_year(self.year)

    @property
    def jd_ut(self) -> float:
        return calendar_to_jd(self.year, self.month, self.day, self.hour_utc)

    @property
    def delta_t(self) -> float:
        return estimate_delta_t(self.year + (self.month - 0.5) / 12.0)

    @property
    def delta_t_uncertainty(self) -> float:
        return estimate_delta_t_uncertainty(self.year + (self.month - 0.5) / 12.0)

    @property
    def jd_tt(self) -> float:
        return self.jd_ut + self.delta_t / 86400.0

    @property
    def t_centuries_tt(self) -> float:
        return (self.jd_tt - J2000_JD) / DAYS_PER_JULIAN_CENTURY

    @property
    def gmst_deg(self) -> float:
        return gmst_deg_from_jd_ut(self.jd_ut)

    def lst_deg(self, lon_deg: float) -> float:
        return (self.gmst_deg + lon_deg) % 360.0

    def to_iso_astro(self) -> str:
        y_str = f"{self.year:+05d}" if self.year < 0 else f"{self.year:04d}"
        hh = int(self.hour_utc) % 24
        mm = int((self.hour_utc - int(self.hour_utc)) * 60) % 60
        return f"{y_str}-{self.month:02d}-{self.day:02d}T{hh:02d}:{mm:02d}Z"


def format_historical_year(astro_year: int) -> str:
    """Convert astronomical year (0 = 1 BCE) to human label (e.g. '5561 BCE')."""
    if astro_year <= 0:
        return f"{1 - astro_year} BCE"
    return f"{astro_year} CE"


def parse_date_input(date_str: str) -> AstroDate:
    """Parse ISO-like astronomical date strings or '<N> BCE' / '<N> CE' strings.

    Supported formats:
      - '-5560-10-16T00:00Z' or '-5560-10-16'
      - '2026-12-30T18:30Z'
      - '5561 BCE' / '12209 BCE' / '2000 CE'
      - '-5560' / '2026'
    """
    s = date_str.strip()
    m_bce = re.fullmatch(r"(\d+)\s*(BCE|BC)", s, flags=re.IGNORECASE)
    if m_bce:
        return AstroDate(year=1 - int(m_bce.group(1)))
    m_ce = re.fullmatch(r"(\d+)\s*(CE|AD)", s, flags=re.IGNORECASE)
    if m_ce:
        return AstroDate(year=int(m_ce.group(1)))
    m_iso = re.fullmatch(
        r"([+-]?\d+)-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2})(?::(\d{1,2}))?(?::(\d{1,2}))?Z?)?",
        s,
    )
    if m_iso:
        year = int(m_iso.group(1))
        month = int(m_iso.group(2))
        day = int(m_iso.group(3))
        hh = int(m_iso.group(4) or 0)
        mm = int(m_iso.group(5) or 0)
        ss = int(m_iso.group(6) or 0)
        return AstroDate(year=year, month=month, day=day, hour_utc=hh + mm / 60.0 + ss / 3600.0)
    m_yr = re.fullmatch(r"[+-]?\d+", s)
    if m_yr:
        return AstroDate(year=int(s))
    raise ValueError(
        f"Unrecognized date format '{date_str}'. Use astronomical ISO (e.g. '-5560-10-16T00:00Z'), "
        "year ('-5560'), or '5561 BCE'."
    )


def calendar_to_jd(year: int, month: int = 1, day: int = 1, hour_utc: float = 0.0) -> float:
    """Compute Julian Date using proleptic Gregorian calendar (Meeus Ch. 7)."""
    y = year
    m = month
    if m <= 2:
        y -= 1
        m += 12
    a = math.floor(y / 100)
    b = 2 - a + math.floor(a / 4)
    d = day + hour_utc / 24.0
    jd = (
        math.floor(365.25 * (y + 4716))
        + math.floor(30.6001 * (m + 1))
        + d
        + b
        - 1524.5
    )
    return float(jd)


def estimate_delta_t(decimal_year: float) -> float:
    """Estimate ΔT = TT - UT in seconds using Espenak & Meeus polynomial fits."""
    y = decimal_year
    if y < -500:
        u = (y - 1820.0) / 100.0
        return -20.0 + 32.0 * u * u
    if y < 500:
        u = y / 100.0
        return (
            10583.6
            - 1014.41 * u
            + 33.78311 * u**2
            - 5.952053 * u**3
            - 0.1798452 * u**4
            + 0.022174192 * u**5
            + 0.0090316521 * u**6
        )
    if y < 1600:
        u = (y - 1000.0) / 100.0
        return (
            1574.2
            - 556.01 * u
            + 71.23472 * u**2
            + 0.319781 * u**3
            - 0.8503463 * u**4
            - 0.005050998 * u**5
            + 0.0083572073 * u**6
        )
    if y < 1900:
        t = y - 1800.0
        return 13.72 - 0.332447 * t + 0.0068612 * t**2 + 0.0041116 * t**3 - 0.00037436 * t**4
    if y < 2005:
        t = y - 1975.0
        return 45.45 + 1.067 * t - t**2 / 260.0 - t**3 / 718.0
    if y < 2050:
        t = y - 2000.0
        return 62.92 + 0.32217 * t + 0.005589 * t**2
    if y < 2150:
        return -20.0 + 32.0 * ((y - 1820.0) / 100.0) ** 2 - 0.5628 * (2150.0 - y)
    u = (y - 1820.0) / 100.0
    return -20.0 + 32.0 * u * u


def estimate_delta_t_uncertainty(decimal_year: float) -> float:
    """Rough 1-sigma uncertainty of ΔT (seconds) for ancient/deep-time epochs."""
    centuries_from_2000 = abs(decimal_year - 2000.0) / 100.0
    if centuries_from_2000 < 1.0:
        return 0.5
    # Morrison & Stephenson scaling ~ 0.8 * (centuries)^2 seconds for historical range
    if centuries_from_2000 <= 50.0:
        return round(0.8 * centuries_from_2000**2, 1)
    # Beyond 5000 years, tidal friction & glacial rebound uncertainty grows rapidly
    return round(2000.0 + 5.0 * (centuries_from_2000 - 50.0) ** 2, 1)


def gmst_deg_from_jd_ut(jd_ut: float) -> float:
    """Greenwich Mean Sidereal Time in degrees (IAU 1982 / Meeus Eq. 12.4)."""
    t = (jd_ut - J2000_JD) / DAYS_PER_JULIAN_CENTURY
    theta = (
        280.46061837
        + 360.98564736629 * (jd_ut - J2000_JD)
        + 0.000387933 * t**2
        - (t**3) / 38710000.0
    )
    return theta % 360.0
