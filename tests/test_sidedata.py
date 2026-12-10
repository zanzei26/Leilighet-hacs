"""«Brukes nå» og grafene i koordinatoren: live tall, buffer, feil og HTTP. Oppdiktede tall."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.util import dt as dt_util

from custom_components.stromregnskap_leietaker import sidedata
from custom_components.stromregnskap_leietaker.sidedata import GRAF_MAKS_ALDER, GRAF_TTL

from .test_init import SIDE, _sett_opp

IMPORT = "sensor.minusmaler_leilighet_import"
EFFEKT = "sensor.minusmaler_leilighet_effekt"
LADER_TELLER = "sensor.leilighet_levetidsforbruk"
LADER_EFFEKT = "sensor.test_lader_effekt"
NAA = datetime.fromisoformat("2026-12-03T08:30:00+01:00")


def _rader(naa=NAA):
    """Timesstatistikk: effekt siste døgn (0,5–0,73 kW) og målerstand ved midnatt 1.–3. desember."""
    forste = int(naa.timestamp() // 3600 * 3600) - 24 * 3600
    effekt = [{"start": forste + i * 3600, "mean": 0.5 + 0.01 * i} for i in range(24)]
    midnatt = [
        (datetime.fromisoformat(f"2026-12-0{d}T00:00:00+01:00").timestamp(), stand)
        for d, stand in ((1, 250.0), (2, 262.5), (3, 273.0))
    ]
    maaler = [{"start": t - 3600, "end": t, "state": s} for t, s in midnatt]
    return {EFFEKT: effekt, IMPORT: maaler}


def _med_grafer(o, rader=None):
    o.coordinator._hent_statistikk = AsyncMock(return_value=rader or _rader())
    return o.coordinator._hent_statistikk


def _slaa_paa_lader(hass, o, *, effekt_sensor=LADER_EFFEKT, aktiv=True):
    data = {**o.entry.data, "lader_aktiv": aktiv, "ent_lader": LADER_TELLER}
    if effekt_sensor:
        data["ent_lader_effekt"] = effekt_sensor
    hass.config_entries.async_update_entry(o.entry, data=data)
    hass.states.async_set(LADER_TELLER, "3101.04", {})


# --------------------------------------------------------------------------- Brukes nå (live)


async def test_brukes_na_leses_fra_sensoren_uten_buffer(hass, oppsett):
    o = oppsett
    hass.states.async_set(EFFEKT, "850", {"unit_of_measurement": "W"})
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == 850.0
    assert ctx["bruk_na"]["tid"] == dt_util.now()
    assert ctx["bruk_na"]["lader_watt"] is None
    assert "850 W" in o.coordinator.bygg_side_html(NAA)


async def test_tallet_endres_mellom_to_kall_uten_ventetid(hass, oppsett):
    o = oppsett
    hass.states.async_set(EFFEKT, "850", {"unit_of_measurement": "W"})
    forste = o.coordinator.bygg_side_html(NAA)
    hass.states.async_set(EFFEKT, "1500", {"unit_of_measurement": "W"})
    andre = o.coordinator.bygg_side_html(NAA)
    assert "850 W" in forste and "1,50 kW" not in forste
    assert "1,50 kW" in andre and "850 W" not in andre


async def test_effekt_i_kw_fra_sensoren_regnes_om_til_watt(hass, oppsett):
    hass.states.async_set(EFFEKT, "0.85", {"unit_of_measurement": "kW"})
    ctx = oppsett.coordinator._side_ctx(NAA, oppsett.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == pytest.approx(850.0)


@pytest.mark.parametrize("tilstand", ["unavailable", "unknown", "", "ikke et tall"])
async def test_uten_maaling_sier_siden_fra_og_feiler_ikke(hass, oppsett, tilstand):
    hass.states.async_set(EFFEKT, tilstand, {"unit_of_measurement": "W"})
    html = oppsett.coordinator.bygg_side_html(NAA)
    assert "Ingen måling akkurat nå" in html


async def test_sensor_som_mangler_helt_gir_ingen_maaling(hass, oppsett):
    hass.states.async_remove(EFFEKT)
    assert "Ingen måling akkurat nå" in oppsett.coordinator.bygg_side_html(NAA)


async def test_ukjent_enhet_gir_ingen_maaling_i_stedet_for_feil_tall(hass, oppsett):
    hass.states.async_set(EFFEKT, "850", {"unit_of_measurement": "kWh"})
    assert "Ingen måling akkurat nå" in oppsett.coordinator.bygg_side_html(NAA)


async def test_laderens_effekt_legges_til_naar_laderen_er_pa(hass, oppsett):
    o = oppsett
    _slaa_paa_lader(hass, o)
    hass.states.async_set(EFFEKT, "850", {"unit_of_measurement": "W"})
    hass.states.async_set(LADER_EFFEKT, "7.4", {"unit_of_measurement": "kW"})
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == pytest.approx(8250.0)
    assert ctx["bruk_na"]["lader_watt"] == pytest.approx(7400.0)
    html = o.coordinator.bygg_side_html(NAA)
    assert "8,25 kW" in html and "Herav elbil-lader: <strong>7,40 kW" in html


async def test_laderens_effekt_i_watt_gir_samme_sum(hass, oppsett):
    o = oppsett
    _slaa_paa_lader(hass, o)
    hass.states.async_set(LADER_EFFEKT, "7400", {"unit_of_measurement": "W"})
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["lader_watt"] == pytest.approx(7400.0)


async def test_laderens_effekt_tas_ikke_med_naar_laderen_er_av(hass, oppsett):
    o = oppsett
    _slaa_paa_lader(hass, o, aktiv=False)
    hass.states.async_set(LADER_EFFEKT, "7.4", {"unit_of_measurement": "kW"})
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == 850.0 and ctx["bruk_na"]["lader_watt"] is None


async def test_laderen_pa_uten_effektsensor_gir_bare_leilighetens_effekt(hass, oppsett):
    o = oppsett
    _slaa_paa_lader(hass, o, effekt_sensor=None)
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == 850.0
    assert ctx["bruk_na"]["uten_lader"] is False  # den er ikke valgt, så det mangler ikke en måling


async def test_laderens_effektsensor_uten_maaling_gir_advarsel_ikke_feil_sum(hass, oppsett):
    o = oppsett
    _slaa_paa_lader(hass, o)
    hass.states.async_set(LADER_EFFEKT, "unavailable", {"unit_of_measurement": "kW"})
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == 850.0 and ctx["bruk_na"]["uten_lader"] is True
    assert "så tallet kan være for lavt" in o.coordinator.bygg_side_html(NAA)


async def test_en_energiteller_valgt_som_effektsensor_blir_ikke_lest_som_effekt(hass, oppsett):
    o = oppsett
    _slaa_paa_lader(hass, o, effekt_sensor=LADER_TELLER)
    hass.states.async_set(LADER_TELLER, "3101.04", {"unit_of_measurement": "kWh"})
    ctx = o.coordinator._side_ctx(NAA, o.coordinator._bygg_data(NAA))
    assert ctx["bruk_na"]["watt"] == 850.0 and ctx["bruk_na"]["uten_lader"] is True


async def test_sensordata_har_verken_bruk_na_eller_grafer(oppsett):
    data = oppsett.coordinator._bygg_data(NAA)
    assert "bruk_na" not in data and "grafer" not in data


# --------------------------------------------------------------------------- grafer og buffer


async def test_grafene_bygges_fra_statistikken_og_viser_samme_sum_som_hittil(hass, oppsett):
    o = oppsett
    hass.states.async_set(IMPORT, "279.5", {})
    hent = _med_grafer(o)
    html = await o.coordinator.async_bygg_side_html(NAA)
    hent.assert_awaited_once()
    assert html.count("<svg") == 3
    assert "Hittil i desember: 29,5 kWh." in html  # 279,5 minus lagret månedsstart 250,0
    data = o.coordinator._bygg_data(NAA)
    assert data["leilighet_kwh_hittil"] == pytest.approx(29.5)
    assert "I dag hittil: 6,5 kWh." in html
    assert "Største dag: 12,5 kWh (1. desember)." in html


async def test_statistikken_hentes_hoyst_en_gang_per_fem_minutter(hass, oppsett):
    o = oppsett
    hent = _med_grafer(o)
    for _ in range(4):
        await o.coordinator.async_bygg_side_html(NAA)
    assert hent.await_count == 1
    await o.coordinator.async_bygg_side_html(NAA + GRAF_TTL - timedelta(seconds=1))
    assert hent.await_count == 1
    await o.coordinator.async_bygg_side_html(NAA + GRAF_TTL)
    assert hent.await_count == 2


async def test_samtidige_foresporsler_gir_en_henting(hass, oppsett):
    o = oppsett
    port = asyncio.Event()

    async def treg(naa):
        await port.wait()  # klokken er frosset i testene, så vi venter på en hendelse, ikke tid
        return _rader()

    o.coordinator._hent_statistikk = AsyncMock(side_effect=treg)
    oppgaver = [asyncio.create_task(o.coordinator.async_bygg_side_html(NAA)) for _ in range(5)]
    for _ in range(5):
        await asyncio.sleep(0)  # la alle forespørslene nå låsen
    port.set()
    sider = await asyncio.gather(*oppgaver)
    assert o.coordinator._hent_statistikk.await_count == 1
    assert all(s.count("<svg") == 3 for s in sider)


async def test_feil_i_statistikken_beholder_forrige_grafer_og_prover_ikke_hvert_minutt(
    hass, oppsett
):
    o = oppsett
    hass.states.async_set(IMPORT, "279.5", {})
    hent = _med_grafer(o)
    forste = await o.coordinator.async_bygg_side_html(NAA)
    assert forste.count("<svg") == 3

    hent.side_effect = RuntimeError("databasen er opptatt")
    senere = NAA + GRAF_TTL
    side = await o.coordinator.async_bygg_side_html(senere)
    assert hent.await_count == 2
    assert side.count("<svg") == 3  # gamle tall er bedre enn ingen, og de er under tre timer gamle
    await o.coordinator.async_bygg_side_html(senere + timedelta(minutes=1))
    assert (
        hent.await_count == 2
    )  # nytt forsøk først etter fem minutter, ikke ved hver sideoppdatering
    await o.coordinator.async_bygg_side_html(senere + GRAF_TTL)
    assert hent.await_count == 3


async def test_gamle_grafer_vises_ikke_lenger_enn_tre_timer(hass, oppsett):
    o = oppsett
    hent = _med_grafer(o)
    await o.coordinator.async_bygg_side_html(NAA)
    hent.side_effect = RuntimeError("nede")
    for t in (timedelta(hours=1), GRAF_MAKS_ALDER, GRAF_MAKS_ALDER + timedelta(minutes=10)):
        side = await o.coordinator.async_bygg_side_html(NAA + t)
    assert side.count("<svg") == 0
    assert side.count("Grafen er ikke tilgjengelig akkurat nå.") == 3


async def test_hengende_statistikk_gir_siden_uten_grafer_innen_tidsgrensen(hass, oppsett):
    o = oppsett

    async def henger(naa):
        await asyncio.Event().wait()

    o.coordinator._hent_statistikk = AsyncMock(side_effect=henger)

    async def tikk():  # løkkeklokken er frosset av freezer, så vi flytter den selv
        for _ in range(200):
            await asyncio.sleep(0)
            o.freezer.tick(timedelta(seconds=1))

    ticker = asyncio.create_task(tikk())
    with patch.object(sidedata, "GRAF_TIDSGRENSE", 0.05):
        side = await o.coordinator.async_bygg_side_html(NAA)
    ticker.cancel()
    assert side.count("Grafen er ikke tilgjengelig akkurat nå.") == 3
    assert "Brukes nå" in side and "Denne måneden – hittil" in side  # resten av siden er intakt


async def test_uten_recorder_er_grafene_ikke_tilgjengelige_men_siden_virker(hass, oppsett):
    assert "recorder" not in hass.config.components
    side = await oppsett.coordinator.async_bygg_side_html(NAA)
    assert side.count("Grafen er ikke tilgjengelig akkurat nå.") == 3
    assert "Brukes nå" in side


async def test_synkron_bygging_leser_bare_bufferen_og_henter_ikke(hass, oppsett):
    o = oppsett
    hent = _med_grafer(o)
    o.coordinator.bygg_side_html(NAA)
    hent.assert_not_awaited()


async def test_publiseringen_henter_grafer_og_skriver_dem_til_filen(hass, oppsett):
    o = oppsett
    hass.states.async_set(IMPORT, "279.5", {})
    hent = _med_grafer(o)
    await o.coordinator._publiser(NAA)
    hent.assert_awaited_once()
    fil = (o.tmp / "www" / "testslug123" / "index.html").read_text(encoding="utf-8")
    assert fil.count("<svg") == 3 and "Brukes nå" in fil


# --------------------------------------------------------------------------- henting fra recorder


async def test_henter_en_samlet_statistikkforesporsel_med_riktige_argumenter(hass, oppsett):
    o = oppsett
    hass.config.components.add("recorder")
    utfall = {EFFEKT: [{"start": 1.0, "mean": 0.5}], IMPORT: [], "sensor.annet": [{"start": 0.0}]}
    spoerring = MagicMock(return_value=utfall)
    instans = MagicMock()
    instans.async_add_executor_job = AsyncMock(side_effect=lambda f, *a: f(*a))
    with (
        patch("homeassistant.components.recorder.get_instance", return_value=instans),
        patch("homeassistant.components.recorder.statistics.statistics_during_period", spoerring),
    ):
        rader = await o.coordinator._hent_statistikk(NAA)
    assert rader == {EFFEKT: utfall[EFFEKT], IMPORT: []}  # bare de to sensorene vi spurte om
    (hass_arg, start, slutt, ider, periode, enheter, typer) = spoerring.call_args.args
    assert hass_arg is hass and slutt is None
    assert ider == {EFFEKT, IMPORT} and periode == "hour"
    assert enheter == {"power": "kW", "energy": "kWh"}
    assert typer == {"mean", "state"}
    # fra timen før månedsstart: dekker både midnatt 1. desember og siste døgn
    assert start == dt_util.as_utc(datetime.fromisoformat("2026-11-30T23:00:00+01:00"))


async def test_starter_ved_siste_doegn_naar_det_er_tidlig_i_maaneden(hass, oppsett):
    o = oppsett
    hass.config.components.add("recorder")
    spoerring = MagicMock(return_value={})
    instans = MagicMock()
    instans.async_add_executor_job = AsyncMock(side_effect=lambda f, *a: f(*a))
    naa = datetime.fromisoformat("2026-12-20T14:32:00+01:00")
    with (
        patch("homeassistant.components.recorder.get_instance", return_value=instans),
        patch("homeassistant.components.recorder.statistics.statistics_during_period", spoerring),
    ):
        await o.coordinator._hent_statistikk(naa)
    start = spoerring.call_args.args[1]
    # månedsstart (2026-11-30T23:00+01:00) er tidligere enn siste døgn, så den styrer
    assert start == dt_util.as_utc(datetime.fromisoformat("2026-11-30T23:00:00+01:00"))
    naa = datetime.fromisoformat("2026-12-01T10:15:00+01:00")
    with (
        patch("homeassistant.components.recorder.get_instance", return_value=instans),
        patch("homeassistant.components.recorder.statistics.statistics_during_period", spoerring),
    ):
        await o.coordinator._hent_statistikk(naa)
    # tidlig 1. desember må vi også ha siste døgn (25 timer før hele timen), som starter i november
    assert spoerring.call_args.args[1] == dt_util.as_utc(
        datetime.fromisoformat("2026-11-30T09:00:00+01:00")
    )


# --------------------------------------------------------------------------- HTTP


async def test_siden_viser_nytt_tall_ved_hver_foresporsel(
    hass, hass_storage, http_klient, tmp_path, freezer
):
    await _sett_opp(hass, tmp_path, freezer)
    hass.states.async_set(EFFEKT, "850", {"unit_of_measurement": "W"})
    forste = await (await http_klient.get(SIDE)).text()
    hass.states.async_set(EFFEKT, "2350", {"unit_of_measurement": "W"})
    andre = await (await http_klient.get(SIDE)).text()
    assert "850 W" in forste and "2,35 kW" not in forste
    assert "2,35 kW" in andre and "850 W" not in andre
    for html in (forste, andre):
        assert "<h2>Brukes nå</h2>" in html and "<script" not in html


async def test_siden_henter_grafene_fra_statistikken_for_den_serveres(
    hass, hass_storage, http_klient, tmp_path, freezer
):
    entry = await _sett_opp(hass, tmp_path, freezer)
    naa = datetime.fromisoformat("2026-11-10T12:00:00+01:00")
    hent = AsyncMock(return_value=_rader(naa))
    entry.runtime_data.coordinator._hent_statistikk = hent
    freezer.tick(timedelta(minutes=6))  # bufferen fra oppstarten er da utløpt
    html = await (await http_klient.get(SIDE)).text()
    hent.assert_awaited_once()
    assert 'id="graf-effekt-t"' in html and "Høyest" in html


async def test_siden_hentes_ogsa_naar_statistikken_feiler(
    hass, hass_storage, http_klient, tmp_path, freezer
):
    entry = await _sett_opp(hass, tmp_path, freezer)
    koordinator = entry.runtime_data.coordinator
    koordinator._hent_statistikk = AsyncMock(side_effect=RuntimeError("nede"))
    freezer.tick(timedelta(minutes=6))
    svar = await http_klient.get(SIDE)
    assert svar.status == 200
    html = await svar.text()
    assert "Brukes nå" in html and "Historikk" in html
