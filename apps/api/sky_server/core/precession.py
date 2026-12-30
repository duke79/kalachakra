"""Long-term precession model: Vondrák, Capitaine & Wallace (2011, 2012 Corrigendum).

Directly implements the ERFA/SOFA `eraLtpequ` and `eraLtpecl` expressions,
valid across ±200,000 years from J2000.0 (stays within ~100 µas in the 20th–21st
centuries and a few arcseconds across the entire historical period).
"""

from __future__ import annotations

import math

import numpy as np

AS2R = math.pi / (180.0 * 3600.0)
D2PI = 2.0 * math.pi
EPS0_RAD = 84381.406 * AS2R

# Polynomial coefficients for equator pole (X_A, Y_A) in arcseconds
_XYPOL = (
    (5453.282155, 0.4252841, -0.00037173, -0.000000152),
    (-73750.930350, -0.7675452, -0.00018725, 0.000000231),
)

# Periodic terms for equator pole (period_centuries, Xc, Yc, Xs, Ys)
_XYPER = (
    (256.75, -819.940624, 75004.344875, 81491.287984, 1558.515853),
    (708.15, -8444.676815, 624.033993, 787.163481, 7774.939698),
    (274.20, 2600.009459, 1251.136893, 1251.296102, -2219.534038),
    (241.45, 2755.175630, -1102.212834, -1257.950837, -2523.969396),
    (2309.00, -167.659835, -2660.664980, -2966.799730, 247.850422),
    (492.20, 871.855056, 699.291817, 639.744522, -846.485643),
    (396.10, 44.769698, 153.167220, 131.600209, -1393.124055),
    (288.90, -512.313065, -950.865637, -445.040117, 368.526116),
    (231.10, -819.415595, 499.754645, 584.522874, 749.045012),
    (1610.00, -538.071099, -145.188210, -89.756563, 444.704518),
    (620.00, -189.793622, 558.116553, 524.429630, 235.934465),
    (157.87, -402.922932, -23.923029, -13.549067, 374.049623),
    (220.30, 179.516345, -165.405086, -210.157124, -171.330180),
    (1200.00, -9.814756, 9.344131, -44.919798, -22.899655),
)

# Polynomial coefficients for ecliptic pole (P_A, Q_A) in arcseconds
_PQPOL = (
    (5851.607687, -0.1189000, -0.00028913, 0.000000101),
    (-1600.886300, 1.1689818, -0.00000020, -0.000000437),
)

# Periodic terms for ecliptic pole (period_centuries, Pc, Qc, Ps, Qs)
_PQPER = (
    (708.15, -5486.751211, -684.661560, 667.666730, -5523.863691),
    (2309.00, -17.127623, 2446.283880, -2354.886252, -549.747450),
    (1620.00, -617.517403, 399.671049, -428.152441, -310.998056),
    (492.20, 413.442940, -356.652376, 376.202861, 421.535876),
    (1183.00, 78.614193, -186.387003, 184.778874, -36.776172),
    (622.00, -180.732815, -316.800070, 335.321713, -145.278396),
    (882.00, -87.676083, 198.296701, -185.138669, -34.744450),
    (547.00, 46.140315, 101.135679, -120.972830, 22.885731),
)


def equator_pole_j2000(t_centuries: float) -> np.ndarray:
    """Return unit vector of mean equator pole of date in J2000.0 frame."""
    x = 0.0
    y = 0.0
    w = D2PI * t_centuries
    for period, xc, yc, xs, ys in _XYPER:
        a = w / period
        s = math.sin(a)
        c = math.cos(a)
        x += c * xc + s * xs
        y += c * yc + s * ys
    pw = 1.0
    for i in range(4):
        x += _XYPOL[0][i] * pw
        y += _XYPOL[1][i] * pw
        pw *= t_centuries
    x *= AS2R
    y *= AS2R
    z2 = 1.0 - x * x - y * y
    z = 0.0 if z2 < 0.0 else math.sqrt(z2)
    v = np.array([x, y, z], dtype=np.float64)
    return v / np.linalg.norm(v)


def ecliptic_pole_j2000(t_centuries: float) -> np.ndarray:
    """Return unit vector of mean ecliptic pole of date in J2000.0 frame."""
    p = 0.0
    q = 0.0
    w = D2PI * t_centuries
    for period, pc, qc, ps, qs in _PQPER:
        a = w / period
        s = math.sin(a)
        c = math.cos(a)
        p += c * pc + s * ps
        q += c * qc + s * qs
    pw = 1.0
    for i in range(4):
        p += _PQPOL[0][i] * pw
        q += _PQPOL[1][i] * pw
        pw *= t_centuries
    p *= AS2R
    q *= AS2R
    w2 = 1.0 - p * p - q * q
    r = 0.0 if w2 < 0.0 else math.sqrt(w2)
    s0 = math.sin(EPS0_RAD)
    c0 = math.cos(EPS0_RAD)
    v = np.array([p, -q * c0 - r * s0, -q * s0 + r * c0], dtype=np.float64)
    return v / np.linalg.norm(v)


def precession_matrices(t_centuries: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Compute orthonormal rotation matrices from J2000.0 to mean-of-date frames.

    Returns:
      (R_equ, R_ecl, obliquity_deg)
      - R_equ: transforms J2000 unit vector -> mean equator & equinox of date
      - R_ecl: transforms J2000 unit vector -> mean ecliptic & equinox of date
      - obliquity_deg: mean obliquity of the ecliptic of date (degrees)
    """
    p_vec = equator_pole_j2000(t_centuries)
    q_vec = ecliptic_pole_j2000(t_centuries)

    # Mean vernal equinox of date: cross(p, q) normalized
    x_vec = np.cross(p_vec, q_vec)
    x_vec = x_vec / np.linalg.norm(x_vec)

    # Equatorial triad (x, y_equ, p)
    y_equ = np.cross(p_vec, x_vec)
    y_equ = y_equ / np.linalg.norm(y_equ)
    r_equ = np.vstack([x_vec, y_equ, p_vec])

    # Ecliptic triad (x, y_ecl, q)
    y_ecl = np.cross(q_vec, x_vec)
    y_ecl = y_ecl / np.linalg.norm(y_ecl)
    r_ecl = np.vstack([x_vec, y_ecl, q_vec])

    dot_pq = float(np.clip(np.dot(p_vec, q_vec), -1.0, 1.0))
    obliquity_deg = math.degrees(math.acos(dot_pq))
    return r_equ, r_ecl, obliquity_deg


def model_label_for_year(astro_year: int) -> str:
    if abs(astro_year - 2000) <= 200_000:
        return "vondrak_2011"
    return "vondrak_2011_extrapolated_beyond_200kyr"
