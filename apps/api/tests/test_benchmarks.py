"""Astronomical benchmark tests verifying Vondrák 2011 precession, aliases, and deep-time claims."""

from __future__ import annotations

import pytest

from sky_server.core.analysis import (
    compare_stars,
    find_equinox_solstice_alignment,
    find_leading_window,
    get_pole_star_history,
)
from sky_server.core.catalog import get_catalog
from sky_server.core.geometry import SkyEngine
from sky_server.core.precession import precession_matrices
from sky_server.core.time import AstroDate, format_historical_year, parse_date_input


@pytest.fixture(scope="module")
def engine() -> SkyEngine:
    return SkyEngine(get_catalog())


def test_year_formatting_and_parsing() -> None:
    assert format_historical_year(2000) == "2000 CE"
    assert format_historical_year(1) == "1 CE"
    assert format_historical_year(0) == "1 BCE"
    assert format_historical_year(-5560) == "5561 BCE"
    assert parse_date_input("5561 BCE").year == -5560
    assert parse_date_input("-12208-01-01T00:00Z").historical_label == "12209 BCE"


def test_j2000_obliquity_and_orthonormality() -> None:
    r_equ, r_ecl, obliq = precession_matrices(0.0)
    assert abs(obliq - 23.43929) < 0.001
    assert abs(float((r_equ @ r_equ.T)[0, 0]) - 1.0) < 1e-12
    assert abs(float((r_ecl @ r_ecl.T)[1, 1]) - 1.0) < 1e-12


def test_sanskrit_alias_resolution(engine: SkyEngine) -> None:
    assert engine.catalog.resolve("Arundhati").hip == 65477  # Alcor
    assert engine.catalog.resolve("Vasishtha").hip == 65378  # Mizar
    assert engine.catalog.resolve("Abhijit").hip == 91262  # Vega
    assert engine.catalog.resolve("Dhruva").hip == 11767  # Polaris
    assert engine.catalog.resolve("Rohini").hip == 21421  # Aldebaran


def test_historical_pole_stars(engine: SkyEngine) -> None:
    # Today (~2000 CE): Polaris within ~1° of NCP
    pol_2000 = engine.star_position(engine.catalog.resolve("Polaris"), AstroDate(2000))
    assert pol_2000["dec"] > 89.0

    # ~2787 BCE (-2786): Thuban within ~0.5° of NCP
    thu_2787 = engine.star_position(engine.catalog.resolve("Thuban"), AstroDate(-2786))
    assert thu_2787["dec"] > 89.0

    # ~12,000 BCE (-11999): Vega within ~6° of NCP
    vega_12k = engine.star_position(engine.catalog.resolve("Vega"), AstroDate(-11999))
    assert vega_12k["dec"] > 83.0


def test_arundhati_vasishtha_comparison_and_window(engine: SkyEngine) -> None:
    # In 2000 CE, Alcor & Mizar are separated by ~11.8 arcminutes
    c_now = compare_stars(engine, "Arundhati", "Vasishtha", AstroDate(2000), lat=29.97, lon=76.88)
    assert 11.0 < c_now["angular_separation_arcmin"] < 12.5
    # Today Mizar (smaller RA) leads Alcor in RA
    assert c_now["ra_leader"] == "Vasishtha" or c_now["ra_leader"] == "Mizar"

    # In 5561 BCE (-5560), check that Arundhati/Alcor leads Mizar in RA!
    c_5561 = compare_stars(engine, "Arundhati", "Vasishtha", AstroDate(-5560), lat=29.97, lon=76.88)
    assert c_5561["ra_leader"] in ("Arundhati", "Alcor")

    # Sweep the RA leading window — should bracket 5561 BCE cleanly
    win = find_leading_window(
        engine, "Arundhati", "Vasishtha", start_year=-15000, end_year=2000, metric="ra", step_years=200
    )
    assert len(win["windows"]) >= 1
    assert any(w["start_year"] <= -5560 <= w["end_year"] for w in win["windows"])


def test_pole_star_history_and_solstice_alignment(engine: SkyEngine) -> None:
    hist = get_pole_star_history(engine, start_year=-13500, end_year=2500, step_years=500, mag_limit=3.8)
    names = {r["star"] for r in hist["closest_approaches"]}
    assert "Polaris" in names
    assert "Thuban" in names
    assert "Vega" in names

    # Winter solstice near Pushya (Delta Cnc) in deep antiquity
    align = find_equinox_solstice_alignment(
        engine, "winter_solstice", "Pushya", start_year=-20000, end_year=2000, step_years=200
    )
    assert len(align["alignments"]) >= 1
