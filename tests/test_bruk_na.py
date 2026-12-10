"""«Brukes nå»: leilighetens effekt pluss laderen, enhetssikkert. Alle tall er oppfunnet."""

from datetime import datetime

import pytest
from homeassistant.util import dt as dt_util

from custom_components.stromregnskap_leietaker.bruk import Maling, bruk_na, les_maling
from custom_components.stromregnskap_leietaker.page import fmt_effekt

EFFEKT = "sensor.testmaler_effekt"


def _stat(hass, tilstand, **attr):
    hass.states.async_set(EFFEKT, tilstand, attr)
    return hass.states.get(EFFEKT)


def _maling(watt, tid="2026-12-10 14:32:00+01:00"):
    return Maling(watt, datetime.fromisoformat(tid))


# --- formatering ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("watt", "tekst"),
    [
        (0, "0 W"),
        (850, "850 W"),
        (999.4, "999 W"),
        (999.6, "1,00 kW"),  # rundes først, så «1 000 W» aldri vises
        (1000, "1,00 kW"),
        (2350, "2,35 kW"),
        (7400, "7,40 kW"),
        (12340, "12,34 kW"),
    ],
)
def test_effekt_vises_i_watt_under_1_kw_og_ellers_i_kw(watt, tekst):
    assert fmt_effekt(watt) == tekst


# --- avlesning av en sensor ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("tilstand", "enhet", "forventet"),
    [
        ("850", "W", 850.0),
        ("0.85", "kW", 850.0),
        ("7.4", "kW", 7400.0),
        ("0.0012", "MW", 1200.0),
        ("850000", "mW", 850.0),
    ],
)
async def test_enheten_fra_sensoren_styrer_omregningen_til_watt(hass, tilstand, enhet, forventet):
    m = les_maling(_stat(hass, tilstand, unit_of_measurement=enhet), "W")
    assert m is not None and m.watt == pytest.approx(forventet)


@pytest.mark.parametrize(("standard", "forventet"), [("W", 850.0), ("kW", 850000.0)])
async def test_uten_enhet_brukes_standarden_for_sensoren(hass, standard, forventet):
    m = les_maling(_stat(hass, "850"), standard)
    assert m is not None and m.watt == pytest.approx(forventet)


@pytest.mark.parametrize("enhet", ["kWh", "VA", "%", "°C"])
async def test_ukjent_enhet_gir_ingen_maling_i_stedet_for_et_feil_tall(hass, enhet):
    assert les_maling(_stat(hass, "850", unit_of_measurement=enhet), "W") is None


@pytest.mark.parametrize(
    "tilstand", ["unavailable", "unknown", "", "abc", "nan", "inf", "-inf", "None"]
)
async def test_ubrukelige_tilstander_gir_ingen_maling(hass, tilstand):
    assert les_maling(_stat(hass, tilstand, unit_of_measurement="W"), "W") is None


def test_sensor_som_ikke_finnes_gir_ingen_maling():
    assert les_maling(None, "W") is None


async def test_tidspunktet_er_siste_maling_i_lokal_tid(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Oslo")
    freezer.move_to("2026-12-10 13:32:10+00:00")  # 14:32 i Oslo
    m = les_maling(_stat(hass, "850", unit_of_measurement="W"), "W")
    assert m is not None and m.tid.utcoffset() is not None
    assert (m.tid.hour, m.tid.minute) == (14, 32)
    assert m.tid == dt_util.now()


# --- summen -------------------------------------------------------------------------------


def test_bare_leilighetens_effekt_naar_laderen_er_av():
    r = bruk_na(_maling(850), None, lader_aktiv=False)
    assert r == {
        "watt": 850.0,
        "tid": _maling(850).tid,
        "lader_watt": None,
        "uten_lader": False,
        "uten_maaler": False,
    }


def test_laderen_regnes_ikke_med_naar_den_ikke_er_paa_selv_om_det_finnes_en_maling():
    r = bruk_na(_maling(850), _maling(7400), lader_aktiv=False)
    assert r["watt"] == 850.0 and r["lader_watt"] is None


def test_leilighet_og_lader_summeres_og_siste_maling_gjelder():
    hus = _maling(850, "2026-12-10 14:32:00+01:00")
    lader = _maling(7400, "2026-12-10 14:35:00+01:00")
    r = bruk_na(hus, lader, lader_aktiv=True)
    assert r["watt"] == 8250.0 and r["lader_watt"] == 7400.0
    assert r["tid"] == lader.tid
    assert not r["uten_lader"] and not r["uten_maaler"]


def test_lader_paa_men_uten_maling_viser_leiligheten_og_sier_fra():
    r = bruk_na(_maling(850), None, lader_aktiv=True)
    assert r["watt"] == 850.0 and r["uten_lader"] is True and r["lader_watt"] is None


def test_maaler_uten_maling_men_lader_med_viser_laderen_og_sier_fra():
    r = bruk_na(None, _maling(7400), lader_aktiv=True)
    assert r["watt"] == 7400.0 and r["uten_maaler"] is True and r["lader_watt"] == 7400.0


def test_ingen_kilder_gir_ingen_maling():
    assert bruk_na(None, None, lader_aktiv=True) is None
    assert bruk_na(None, None, lader_aktiv=False) is None
    assert bruk_na(None, _maling(7400), lader_aktiv=False) is None  # laderen er av
