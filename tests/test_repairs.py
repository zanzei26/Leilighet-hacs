"""Tester for Repairs-fiksflytene, gjennom HAs ekte repairs-API."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.stromregnskap_leietaker.const import DOMAIN
from custom_components.stromregnskap_leietaker.mail import SmtpFeil
from custom_components.stromregnskap_leietaker.page import fmt_kwh, fmt_tall

from .data import NOV_HUS, OKT_HUS, SEP_HUS, sett_kilder

KAT = Path(__file__).parent.parent / "custom_components" / "stromregnskap_leietaker"


async def _kall(hass, tjeneste, data):
    return await hass.services.async_call(DOMAIN, tjeneste, data, blocking=True)


def _issue(hass, issue_id):
    return ir.async_get(hass).async_get_issue(DOMAIN, issue_id)


async def _start_fiks(hass, issue_id):
    assert await async_setup_component(hass, "repairs", {})
    manager = repairs_flow_manager(hass)
    return manager, await manager.async_init(DOMAIN, data={"issue_id": issue_id})


async def _bekreft(manager, flow_id):
    return await manager.async_configure(flow_id, {})


async def _ventende_periode(hass):
    sett_kilder(
        hass,
        maneder=[SEP_HUS, OKT_HUS, {**NOV_HUS, "snitt": 3.5}],
        denne={"mnd": "2026-11", "snitt": 1.5, "leilighet_kr": 40.0},
        utility="30.25",
    )
    await _kall(hass, "generer_oppgjor", {"periode": "2026-11"})


async def test_godkjenn_via_repairs_sender_oppgjoeret_og_fjerner_issue(hass, integrasjon):
    await _ventende_periode(hass)
    assert _issue(hass, "venter_godkjenning_2026-11").is_fixable is True
    assert integrasjon.epost.call_count == 0

    manager, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    assert steg["type"] is FlowResultType.FORM and steg["step_id"] == "confirm"
    assert steg["description_placeholders"]["periode"] == "2026-11"

    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.CREATE_ENTRY
    assert integrasjon.entry.runtime_data.lager.finn("2026-11")["status"] == "ikke_betalt"
    assert integrasjon.epost.call_count == 1
    assert _issue(hass, "venter_godkjenning_2026-11") is None


async def test_bekreftelsesvinduet_viser_regnestykke_forfall_og_aarsak(hass, integrasjon):
    await _ventende_periode(hass)
    manager, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    assert steg["type"] is FlowResultType.FORM and steg["step_id"] == "confirm"
    ph = steg["description_placeholders"]
    p = integrasjon.entry.runtime_data.lager.finn("2026-11")
    assert ph["regnestykke"].endswith(f"× 3,5000 = {fmt_tall(p['belop'])} kr")
    assert ph["regnestykke"].startswith(f"{fmt_kwh(p['leilighet_kwh'])} kWh ×")
    assert ph["forfall"] == "15.12.2026"
    assert "Snittprisen" in ph["detaljer"]
    assert ph["periode"] == "2026-11" and ph["maned"] == "november 2026"


async def test_bekreftelsesvinduet_viser_ladertillegget_og_totalen(hass, integrasjon):
    await _ventende_periode(hass)
    p = integrasjon.entry.runtime_data.lager.finn("2026-11")
    p.update(leilighet_belop=875.0, lader_kwh=10.0, lader_belop=35.0, belop=910.0)  # oppfunnet
    _, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    regnestykke = steg["description_placeholders"]["regnestykke"]
    assert regnestykke.endswith("= 875,00 kr + lader 10,0 kWh = 35,00 kr (totalt 910,00 kr)")


@pytest.mark.parametrize("spraak", ["nb", "en"])
async def test_teksten_i_vinduet_og_saken_blir_ferdig_utfylt(hass, integrasjon, spraak):
    """Hver plassholder i oversettelsen må ha en verdi, ellers står «{forfall}» i klartekst."""
    await _ventende_periode(hass)
    t = json.loads((KAT / "translations" / f"{spraak}.json").read_text(encoding="utf-8"))
    t = t["issues"]["venter_godkjenning"]
    _, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    vindu_ph = steg["description_placeholders"]
    sak_ph = _issue(hass, "venter_godkjenning_2026-11").translation_placeholders
    vindu = t["fix_flow"]["step"]["confirm"]["description"].format(**vindu_ph)
    sak = t["description"].format(**sak_ph)
    for tekst in (vindu, sak):
        assert "november 2026" in tekst and "× 3,5000 =" in tekst
        assert "15.12.2026" in tekst and "Snittprisen" in tekst
        assert "{" not in tekst


async def test_tallene_i_vinduet_hentes_naar_det_aapnes_ikke_fra_saken(hass, integrasjon):
    await _ventende_periode(hass)
    p = integrasjon.entry.runtime_data.lager.finn("2026-11")
    # Saken i Reparasjoner ble laget med de gamle tallene. Perioden er rettet siden.
    p["snitt"], p["belop"], p["forfall"] = 3.6, 912.0, "2026-12-20"
    _, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    ph = steg["description_placeholders"]
    assert "× 3,6000 = 912,00 kr" in ph["regnestykke"]
    assert ph["forfall"] == "20.12.2026"


async def test_vinduet_avbrytes_naar_oppgjoeret_allerede_er_sendt(hass, integrasjon):
    await _ventende_periode(hass)
    coordinator = integrasjon.entry.runtime_data.coordinator
    p = integrasjon.entry.runtime_data.lager.finn("2026-11")
    p["status"] = "ikke_betalt"  # sendt på annen måte, men saken er ennå ikke ryddet bort
    with patch.object(coordinator, "async_godkjenn_oppgjor", AsyncMock()) as godkjenn:
        _, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    godkjenn.assert_not_called()
    assert steg["type"] is FlowResultType.ABORT and steg["reason"] == "allerede_sendt"
    assert integrasjon.epost.call_count == 0
    assert coordinator.lager.finn("2026-11")["status"] == "ikke_betalt"
    assert _issue(hass, "venter_godkjenning_2026-11") is None  # den foreldede saken ryddes bort


async def test_godkjenning_i_et_vindu_som_ble_aapnet_for_sendingen_sender_ikke_to_ganger(
    hass, integrasjon
):
    await _ventende_periode(hass)
    manager, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    assert steg["type"] is FlowResultType.FORM
    await _kall(hass, "godkjenn_oppgjor", {"periode": "2026-11"})  # godkjent andre steder
    assert integrasjon.epost.call_count == 1

    coordinator = integrasjon.entry.runtime_data.coordinator
    with patch.object(coordinator, "async_godkjenn_oppgjor", AsyncMock()) as godkjenn:
        ferdig = await _bekreft(manager, steg["flow_id"])
    godkjenn.assert_not_called()
    assert ferdig["type"] is FlowResultType.ABORT and ferdig["reason"] == "allerede_sendt"
    assert integrasjon.epost.call_count == 1  # ikke sendt på nytt


async def test_vinduet_uten_avbrudd_sender_noeyaktig_en_gang(hass, integrasjon):
    await _ventende_periode(hass)
    manager, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.CREATE_ENTRY
    assert integrasjon.epost.call_count == 1


async def test_send_pa_nytt_via_repairs_etter_48_timers_epostfeil(hass, integrasjon):
    integrasjon.epost.side_effect = SmtpFeil("auth", "avvist")
    await _kall(hass, "generer_oppgjor", {"periode": "2026-11"})
    integrasjon.freezer.tick(timedelta(hours=49))
    await integrasjon.entry.runtime_data.coordinator.async_refresh()
    assert _issue(hass, "epost_feilet_2026-11").is_fixable is True

    integrasjon.epost.side_effect = None
    manager, steg = await _start_fiks(hass, "epost_feilet_2026-11")
    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.CREATE_ENTRY
    assert integrasjon.entry.runtime_data.lager.finn("2026-11")["epost_sendt"] is not None
    assert _issue(hass, "epost_feilet_2026-11") is None


async def test_fiks_som_feiler_avbrytes_med_forklaring_og_issue_blir(hass, integrasjon):
    integrasjon.epost.side_effect = SmtpFeil("auth", "avvist")
    await _kall(hass, "generer_oppgjor", {"periode": "2026-11"})
    integrasjon.freezer.tick(timedelta(hours=49))
    await integrasjon.entry.runtime_data.coordinator.async_refresh()

    manager, steg = await _start_fiks(hass, "epost_feilet_2026-11")
    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.ABORT and ferdig["reason"] == "handling_feilet"
    assert "auth" in ferdig["description_placeholders"]["feil"]
    assert _issue(hass, "epost_feilet_2026-11") is not None


async def test_fiks_etter_at_perioden_er_slettet_avbrytes(hass, integrasjon):
    await _ventende_periode(hass)
    manager, steg = await _start_fiks(hass, "venter_godkjenning_2026-11")
    await _kall(hass, "slett_periode", {"periode": "2026-11", "bekreft": True})
    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.ABORT and ferdig["reason"] == "handling_feilet"


async def test_etterslep_repareres_med_en_fiksflyt_som_lager_oppgjoeret(hass, integrasjon):
    from datetime import timedelta  # noqa: F401

    coordinator = integrasjon.entry.runtime_data.coordinator
    integrasjon.entry.runtime_data.lager.tilstand["opprettet"] = "2026-10-01T10:00:00+01:00"
    integrasjon.freezer.move_to("2026-12-07 08:30:00+01:00")  # vinduet 3.–6. er over
    await coordinator.async_refresh()
    issue = _issue(hass, "etterslep_2026-11")
    assert issue is not None and issue.is_fixable is True
    assert integrasjon.entry.runtime_data.lager.finn("2026-11") is None

    manager, steg = await _start_fiks(hass, "etterslep_2026-11")
    assert steg["type"] is FlowResultType.FORM
    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.CREATE_ENTRY
    p = integrasjon.entry.runtime_data.lager.finn("2026-11")
    assert p is not None and p["status"] == "ikke_betalt"
    assert _issue(hass, "etterslep_2026-11") is None


async def test_etterslep_fiksflyt_uten_data_avbrytes_med_forklaring(hass, integrasjon):
    coordinator = integrasjon.entry.runtime_data.coordinator
    integrasjon.entry.runtime_data.lager.tilstand["opprettet"] = "2026-10-01T10:00:00+01:00"
    integrasjon.freezer.move_to("2026-12-07 08:30:00+01:00")
    sett_kilder(hass, maneder=[])
    await coordinator.async_refresh()
    manager, steg = await _start_fiks(hass, "etterslep_2026-11")
    ferdig = await _bekreft(manager, steg["flow_id"])
    assert ferdig["type"] is FlowResultType.ABORT and ferdig["reason"] == "handling_feilet"
    assert _issue(hass, "etterslep_2026-11") is not None
