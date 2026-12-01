"""Godkjenning av stoppede oppgjør: saken i Reparasjoner viser tallene, og mobilvarselet åpner
Reparasjoner. Alle tall her er oppfunnet (offentlig repo)."""

import logging
from datetime import timedelta

import pytest
import voluptuous as vol
from homeassistant.core import ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir

from custom_components.stromregnskap_leietaker.const import DOMAIN
from custom_components.stromregnskap_leietaker.mail import SmtpFeil

from .data import NOV_HUS, OKT_HUS, SEP_HUS, sett_kilder

# 250,0 kWh × 3,50 over grensen for snittpris: oppgjøret stopper og venter på godkjenning.
STOPPET_NOV = {**NOV_HUS, "snitt": 3.5}


def _issue(hass, issue_id):
    return ir.async_get(hass).async_get_issue(DOMAIN, issue_id)


async def _stopp_november(hass, o):
    sett_kilder(hass, maneder=[SEP_HUS, OKT_HUS, STOPPET_NOV])
    await o.coordinator.async_refresh()
    assert o.lager.finn("2026-11")["status"] == "venter_godkjenning"


# --- saken i Reparasjoner -----------------------------------------------------------------


async def test_saken_i_reparasjoner_viser_regnestykke_forfall_og_aarsak(hass, oppsett):
    o = oppsett
    await _stopp_november(hass, o)
    ph = _issue(hass, "venter_godkjenning_2026-11").translation_placeholders
    assert ph["regnestykke"] == "250,0 kWh × 3,5000 = 875,00 kr"
    assert ph["forfall"] == "15.12.2026"
    assert "Snittprisen" in ph["detaljer"]
    assert ph["maned"] == "november 2026" and ph["periode"] == "2026-11"


async def test_saken_viser_ladertillegget_i_regnestykket(hass, oppsett):
    o = oppsett
    await _stopp_november(hass, o)
    p = o.lager.finn("2026-11")
    p.update(leilighet_belop=875.0, lader_kwh=10.0, lader_belop=35.0, belop=910.0)  # oppfunnet
    o.coordinator.varsler.synk_ventende()
    ph = _issue(hass, "venter_godkjenning_2026-11").translation_placeholders
    assert ph["regnestykke"] == (
        "250,0 kWh × 3,5000 = 875,00 kr + lader 10,0 kWh = 35,00 kr (totalt 910,00 kr)"
    )


async def test_saken_oppdateres_med_tallene_som_ligger_i_lageret(hass, oppsett):
    o = oppsett
    await _stopp_november(hass, o)
    p = o.lager.finn("2026-11")
    # rettet etter at saken ble laget
    p["snitt"], p["belop"], p["forfall"] = 3.6, 900.0, "2026-12-20"
    o.coordinator.varsler.synk_ventende()
    ph = _issue(hass, "venter_godkjenning_2026-11").translation_placeholders
    assert ph["regnestykke"] == "250,0 kWh × 3,6000 = 900,00 kr"
    assert ph["forfall"] == "20.12.2026"


# --- mobilvarselet --------------------------------------------------------------------------


async def test_godkjenningsvarselet_aapner_reparasjoner(hass, oppsett):
    o = oppsett
    await _stopp_november(hass, o)
    assert len(o.varsler) == 1
    kall = o.varsler[0].data
    assert "Strømoppgjør venter på godkjenning" == kall["title"]
    assert "250,0 kWh × 3,5000 = 875,00 kr" in kall["message"]
    assert kall["data"] == {"url": "/config/repairs", "clickAction": "/config/repairs"}


async def test_andre_varsler_faar_ingen_lenke(hass, oppsett):
    o = oppsett
    await o.coordinator.async_refresh()  # vellykket oppgjør: «Strømoppgjør sendt»
    assert len(o.varsler) == 1
    assert "data" not in o.varsler[0].data


def _erstatt_varseltjeneste(hass, handler, schema=None):
    hass.services.async_remove("notify", "varsle_utleier")
    hass.services.async_register("notify", "varsle_utleier", handler, schema=schema)


@pytest.mark.parametrize(
    "hvordan", ["skjema_avviser_data", "tjenesten_feiler_med_data", "tjenesten_gir_typeerror"]
)
async def test_varselet_sendes_uten_lenke_hvis_tjenesten_ikke_godtar_den(hass, oppsett, hvordan):
    o = oppsett
    mottatt: list[dict] = []

    async def handler(call: ServiceCall) -> None:
        if hvordan == "tjenesten_feiler_med_data" and "data" in call.data:
            raise ServiceValidationError("data støttes ikke")
        if hvordan == "tjenesten_gir_typeerror" and "data" in call.data:
            raise TypeError("uventet argument «data»")
        mottatt.append(dict(call.data))

    skjema = (
        vol.Schema({vol.Required("message"): str, vol.Optional("title"): str})
        if hvordan == "skjema_avviser_data"
        else None
    )
    _erstatt_varseltjeneste(hass, handler, skjema)
    await _stopp_november(hass, o)

    assert len(mottatt) == 1  # varselet gikk tapt ikke, og kom ikke to ganger
    assert "data" not in mottatt[0]
    assert mottatt[0]["title"] == "Strømoppgjør venter på godkjenning"
    assert "250,0 kWh × 3,5000 = 875,00 kr" in mottatt[0]["message"]
    assert "venter_godkjenning:2026-11" in o.lager.tilstand["varslet"]


async def test_varselet_uten_lenke_som_ogsaa_feiler_stopper_ikke_oppgjoeret(hass, oppsett, caplog):
    o = oppsett

    async def handler(call: ServiceCall) -> None:
        raise HomeAssistantError("ikke tilgjengelig")

    _erstatt_varseltjeneste(hass, handler)
    with caplog.at_level(logging.WARNING):
        await _stopp_november(hass, o)
    assert "Kunne ikke sende varsel" in caplog.text
    assert _issue(hass, "venter_godkjenning_2026-11") is not None


async def test_varselet_kommer_fortsatt_bare_en_gang(hass, oppsett):
    o = oppsett
    await _stopp_november(hass, o)
    o.freezer.tick(timedelta(hours=1))
    await o.coordinator.async_refresh()
    assert len(o.varsler) == 1


async def test_fallbacken_uten_lenke_logges_paa_debug_ikke_som_advarsel(hass, oppsett, caplog):
    o = oppsett

    async def handler(call: ServiceCall) -> None:
        if "data" in call.data:
            raise ServiceValidationError("data støttes ikke")

    _erstatt_varseltjeneste(hass, handler)
    with caplog.at_level(logging.DEBUG):
        await _stopp_november(hass, o)
    assert "godtok ikke lenken" in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.INFO and "lenken" in r.message]


# --- de andre varslene som har en fiksbar sak i Reparasjoner ---------------------------------


async def test_epostfeil_varselet_aapner_reparasjoner(hass, oppsett):
    o = oppsett
    o.epost.side_effect = SmtpFeil("auth", "avvist")
    await o.coordinator.async_refresh()
    kall = [c.data for c in o.varsler if c.data["title"] == "Strømoppgjør: e-post feilet"]
    assert len(kall) == 1
    assert kall[0]["data"] == {"url": "/config/repairs", "clickAction": "/config/repairs"}


async def test_etterslepvarselet_aapner_reparasjoner(hass, oppsett):
    o = oppsett
    o.lager.tilstand["opprettet"] = "2026-10-01T10:00:00+01:00"
    o.freezer.move_to("2026-12-07 08:30:00+01:00")  # vinduet for automatisk kjøring er over
    sett_kilder(hass, maneder=[])
    await o.coordinator.async_refresh()
    assert _issue(hass, "etterslep_2026-11").is_fixable is True
    kall = [c.data for c in o.varsler if c.data["title"] == "Strømoppgjør er ikke laget"]
    assert len(kall) == 1
    assert kall[0]["data"] == {"url": "/config/repairs", "clickAction": "/config/repairs"}


async def test_varsler_uten_fiksbar_sak_faar_ingen_lenke(hass, oppsett):
    o = oppsett
    o.freezer.move_to("2026-12-06 08:00:00+01:00")  # siste sjekkdag, ved varseltidspunktet
    sett_kilder(hass, maneder=[])
    await o.coordinator.async_refresh()
    kall = [c.data for c in o.varsler if c.data["title"] == "Strømoppgjør mangler data"]
    assert len(kall) == 1  # «mangler data» har en sak, men den kan ikke fikses fra Reparasjoner
    assert "data" not in kall[0]


# --- saken følger tallene når oppgjøret lages på nytt --------------------------------------


async def test_oppgjoeret_laget_paa_nytt_med_nye_tall_oppdaterer_saken(hass, oppsett):
    o = oppsett
    await _stopp_november(hass, o)
    await o.coordinator.async_slett_periode("2026-11", bekreft=True)
    assert _issue(hass, "venter_godkjenning_2026-11") is None

    sett_kilder(hass, maneder=[SEP_HUS, OKT_HUS, {**NOV_HUS, "snitt": 3.6}])
    o.freezer.tick(timedelta(hours=1))
    await o.coordinator.async_refresh()
    ph = _issue(hass, "venter_godkjenning_2026-11").translation_placeholders
    assert ph["regnestykke"] == "250,0 kWh × 3,6000 = 900,00 kr"
