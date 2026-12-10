"""Grafene mot en ekte recorder i minnet: radformat og enhetsomregning i Home Assistant."""

import logging
from datetime import datetime, timedelta

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.stromregnskap_leietaker.grafer import dagsserie, effektserie


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """recorder_mock må settes opp før hass, så denne tar over fra conftest i denne filen."""
    sql = logging.getLogger("sqlalchemy.engine")
    forrige = sql.level
    sql.setLevel(logging.WARNING)  # ellers skrives hver SQL-setning til konsollen
    yield
    sql.setLevel(forrige)


IMPORT = "sensor.minusmaler_leilighet_import"
EFFEKT = "sensor.minusmaler_leilighet_effekt"
NAA = datetime.fromisoformat("2026-12-03T08:30:00+01:00")


def _effekt_metadata(enhet):
    return {
        "has_sum": False,
        "mean_type": StatisticMeanType.ARITHMETIC,
        "name": None,
        "source": "recorder",
        "statistic_id": EFFEKT,
        "unit_class": "power",
        "unit_of_measurement": enhet,
    }


def _import_metadata():
    return {
        "has_sum": True,
        "mean_type": StatisticMeanType.NONE,
        "name": None,
        "source": "recorder",
        "statistic_id": IMPORT,
        "unit_class": "energy",
        "unit_of_measurement": "kWh",
    }


def _legg_inn(hass, effekt_enhet, effekt_per_time):
    """Timesstatistikk: effekt for de 24 hele timene før 08:00, og tellerstand 1.–3. desember."""
    siste = NAA.replace(minute=0, second=0, microsecond=0)
    effekt = [
        {"start": siste - timedelta(hours=24 - i), "mean": effekt_per_time(i)} for i in range(24)
    ]
    async_import_statistics(hass, _effekt_metadata(effekt_enhet), effekt)
    stand = {datetime.fromisoformat("2026-12-01T00:00:00+01:00"): 250.0}
    stand[datetime.fromisoformat("2026-12-02T00:00:00+01:00")] = 262.5
    stand[datetime.fromisoformat("2026-12-03T00:00:00+01:00")] = 273.0
    teller = [
        {"start": t - timedelta(hours=1), "state": s, "sum": s - 250.0} for t, s in stand.items()
    ]
    async_import_statistics(hass, _import_metadata(), teller)


@pytest.mark.parametrize(
    ("enhet", "per_time"),
    [("W", lambda i: 500.0 + 10 * i), ("kW", lambda i: 0.5 + 0.01 * i)],
    ids=["watt", "kilowatt"],
)
async def test_effekt_i_watt_og_kilowatt_gir_samme_kw_serie(hass, oppsett, enhet, per_time):
    o = oppsett
    hass.config.components.add("recorder")
    _legg_inn(hass, enhet, per_time)
    await async_wait_recording_done(hass)

    rader = await o.coordinator._hent_statistikk(NAA)

    assert set(rader) == {EFFEKT, IMPORT}
    serie = effektserie(rader[EFFEKT], NAA)
    assert len(serie) == 24 and all(p.kw is not None for p in serie)
    assert [p.kw for p in serie] == pytest.approx([0.5 + 0.01 * i for i in range(24)])

    dager = dagsserie(rader[IMPORT], NAA, start_stand=250.0, na_stand=279.5)
    assert [d.kwh for d in dager.dager] == pytest.approx([12.5, 10.5, 6.5])
    assert [d.akk for d in dager.dager] == pytest.approx([12.5, 23.0, 29.5])


async def test_hele_siden_med_ekte_statistikk(hass, oppsett):
    o = oppsett
    hass.config.components.add("recorder")
    _legg_inn(hass, "W", lambda i: 500.0 + 10 * i)
    await async_wait_recording_done(hass)
    hass.states.async_set(IMPORT, "279.5", {})

    html = await o.coordinator.async_bygg_side_html(NAA)

    assert html.count("<svg") == 3
    assert "Hittil i desember: 29,5 kWh." in html
    assert "Høyest 0,73 kW kl. 07:00." in html
