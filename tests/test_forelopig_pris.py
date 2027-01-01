"""Mens måneden er sperret kan leietakersiden vise en foreløpig pris. Den er bare til visning og
skal aldri nå oppgjør, øyeblikksbilder eller sensorene. Tallene er oppdiktede."""

import pytest
from homeassistant.util import dt as dt_util

from custom_components.stromregnskap_leietaker.const import ENT_FORELOPIG_SNITT
from custom_components.stromregnskap_leietaker.generering import ManglerData

from .data import DENNE_DES, NOV_HUS, OKT_HUS, SEP_HUS, sett_kilder

SPERRET_DES = {**DENNE_DES, "snitt": None, "leilighet_kr": None, "sperre": "nettleie avviker"}
MERKE = "Foreløpig pris"


def _side(o):
    return o.coordinator.bygg_side_html(dt_util.now())


async def test_sperret_maaned_viser_merket_forelopig_pris(hass, oppsett):
    sett_kilder(hass, denne=SPERRET_DES)
    hass.states.async_set(ENT_FORELOPIG_SNITT, "7.5")
    html = _side(oppsett)
    assert MERKE in html and "7,5000 kr/kWh" in html
    data = oppsett.coordinator._bygg_data(dt_util.now())
    assert data["snitt_hittil"] is None and data["kostnad_hittil"] is None
    hittil = oppsett.coordinator._side_ctx(dt_util.now(), data)["hittil"]
    assert hittil["kr"] == round(hittil["kwh"] * 7.5, 2)


async def test_uten_sperre_brukes_regnskapets_pris(hass, oppsett):
    hass.states.async_set(ENT_FORELOPIG_SNITT, "7.5")
    html = _side(oppsett)
    assert MERKE not in html and "3,4000 kr/kWh" in html


@pytest.mark.parametrize("verdi", [None, "unknown", "unavailable", "0", "-1"])
async def test_uten_gyldig_forelopig_pris_vises_strek(hass, oppsett, verdi):
    sett_kilder(hass, denne=SPERRET_DES)
    if verdi is not None:
        hass.states.async_set(ENT_FORELOPIG_SNITT, verdi)
    html = _side(oppsett)
    assert MERKE not in html and '<div class="tall">–</div>' in html


async def test_sperret_rad_for_en_annen_maaned_gir_ingen_pris(hass, oppsett):
    sett_kilder(hass, denne={**SPERRET_DES, "mnd": "2026-11"})
    hass.states.async_set(ENT_FORELOPIG_SNITT, "7.5")
    assert MERKE not in _side(oppsett)


async def test_oppgjoret_for_forrige_maaned_er_uendret_og_bildet_tas_ikke(hass, oppsett):
    o = oppsett
    sett_kilder(hass, denne=SPERRET_DES)
    hass.states.async_set(ENT_FORELOPIG_SNITT, "7.5")
    await o.coordinator.async_refresh()
    nov = o.lager.finn("2026-11")
    assert nov is not None and nov["snitt"] == NOV_HUS["snitt"]
    assert "2026-12" not in o.lager.data["snapshots"]


async def test_sperret_forrige_maaned_kan_ikke_gjores_opp_med_forelopig_pris(hass, oppsett):
    o = oppsett
    sperret = {**NOV_HUS, "snitt": None, "leilighet_kr": None, "sperre": "nettleie avviker"}
    sett_kilder(hass, maneder=[SEP_HUS, OKT_HUS, sperret], denne=SPERRET_DES)
    hass.states.async_set(ENT_FORELOPIG_SNITT, "7.5")
    await o.coordinator.async_refresh()
    assert o.lager.finn("2026-11") is None
    with pytest.raises(ManglerData):
        await o.coordinator.async_generer_oppgjor("2026-11", tving=True, send_epost=False)
