"""Data til «Brukes nå» og grafene på leietakersiden.

«Brukes nå» leses direkte fra sensorene hver gang siden bygges, så tallet er alltid ferskt.
Grafene trenger timesstatistikk fra recorder, som må hentes asynkront. Den hentes derfor
høyst én gang per fem minutter og ligger i en buffer som den synkrone sidebyggingen leser fra.
Feiler eller henger statistikken, beholdes forrige buffer (opptil tre timer), og siden bygges
likevel. Grafene er bare pynt rundt tallene leietaker skal betale for, så de skal aldri kunne
stoppe siden.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .bruk import bruk_na, les_maling
from .const import CONF_ENT_EFFEKT, CONF_ENT_IMPORT, CONF_ENT_LADER_EFFEKT
from .grafer import TIME, dagsserie, effektserie

_LOGGER = logging.getLogger(__name__)

GRAF_TTL = timedelta(minutes=5)  # så sjelden hentes statistikken på nytt
GRAF_MAKS_ALDER = timedelta(hours=3)  # eldre buffer vises ikke
GRAF_TIDSGRENSE = 5.0  # sekunder før siden bygges uten ferske grafer


class SidedataMixin:
    """Metoder for StromregnskapCoordinator."""

    _graf_rader: dict[str, list[dict[str, Any]]] | None = None
    _graf_hentet: datetime | None = None  # når bufferen ble fylt
    _graf_forsokt: datetime | None = None  # siste forsøk, vellykket eller ikke
    _graf_laas: asyncio.Lock | None = None

    # ------------------------------------------------------------------ brukes nå

    def _bruk_na(self) -> dict[str, Any] | None:
        """Leilighetens effekt nå pluss laderens, når laderen er med og har en effektsensor."""
        c = self.cfg
        lader_sensor = c.get(CONF_ENT_LADER_EFFEKT) if self.lader_aktiv else None
        hus = les_maling(self._tilstand(c.get(CONF_ENT_EFFEKT)), "W")
        lader = les_maling(self._tilstand(lader_sensor), "kW")
        return bruk_na(hus, lader, lader_aktiv=bool(lader_sensor))

    def _tilstand(self, entitet: str | None):
        return self.hass.states.get(entitet) if entitet else None

    # ------------------------------------------------------------------ grafer

    async def _hent_statistikk(self, naa: datetime) -> dict[str, list[dict[str, Any]]] | None:
        """Timesstatistikk for effekt (kW) og målerstand (kWh) siden månedsstart og siste døgn.

        None når recorder ikke er lastet.
        """
        if "recorder" not in self.hass.config.components:
            return None
        c = self.cfg
        ider = {e for e in (c.get(CONF_ENT_EFFEKT), c.get(CONF_ENT_IMPORT)) if e}
        if not ider:
            return None
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
            statistics_during_period,
        )

        # Fra timen før månedsstart (gir målerstanden ved midnatt), men minst siste døgn, med en
        # time ekstra for tiden rett etter hel time da siste time ennå ikke er regnet ut.
        maaned = dt_util.start_of_local_day(naa.date().replace(day=1)) - timedelta(hours=1)
        doegn = int(naa.timestamp() // TIME * TIME) - 25 * TIME
        start = dt_util.utc_from_timestamp(min(maaned.timestamp(), doegn))
        resultat = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            None,
            ider,
            "hour",
            {"power": "kW", "energy": "kWh"},
            {"mean", "state"},
        )
        return {entitet: resultat.get(entitet, []) for entitet in ider}

    def _graf_ferske(self, naa: datetime) -> bool:
        forsokt = self._graf_forsokt
        return forsokt is not None and timedelta(0) <= naa - forsokt < GRAF_TTL

    async def async_oppdater_grafer(self, naa: datetime) -> None:
        """Fyller bufferen hvis den er eldre enn fem minutter. Feiler aldri."""
        if self._graf_ferske(naa):
            return
        if self._graf_laas is None:
            self._graf_laas = asyncio.Lock()
        async with self._graf_laas:
            if self._graf_ferske(naa):  # en annen forespørsel rakk å hente mens vi ventet
                return
            try:
                async with asyncio.timeout(GRAF_TIDSGRENSE):
                    rader = await self._hent_statistikk(naa)
            except Exception:  # noqa: BLE001 - grafene skal aldri stoppe siden
                _LOGGER.debug("Kunne ikke hente statistikk til grafene", exc_info=True)
                rader = None
            # Først nå, slik at forespørsler som kom mens vi hentet ventet på låsen og fikk
            # bufferen, i stedet for å bygge siden uten grafer. Et avbrutt forsøk teller ikke.
            self._graf_forsokt = naa
            if rader is not None:
                self._graf_rader, self._graf_hentet = rader, naa

    def _graf_ctx(self, naa: datetime) -> dict[str, Any]:
        """Seriene til de tre grafene fra bufferen. ``None`` betyr at det ikke finnes data."""
        c = self.cfg
        rader, hentet = self._graf_rader, self._graf_hentet
        ctx: dict[str, Any] = {"effekt": None, "dager": None, "har_lader": self.lader_aktiv}
        if rader is None or hentet is None or naa - hentet > GRAF_MAKS_ALDER:
            return ctx
        ctx["effekt"] = effektserie(rader.get(c.get(CONF_ENT_EFFEKT), []), naa)
        ctx["dager"] = dagsserie(
            rader.get(c.get(CONF_ENT_IMPORT), []),
            naa,
            self._lagret_stand(naa.date().replace(day=1)),
            self.kilder.float_tilstand(c[CONF_ENT_IMPORT]),
        )
        return ctx

    async def async_bygg_side_html(self, naa: datetime) -> str:
        """Siden med ferske tall og grafer fra bufferen (som fylles først ved behov)."""
        await self.async_oppdater_grafer(naa)
        return self.bygg_side_html(naa)
