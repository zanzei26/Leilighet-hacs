"""«Brukes nå»: leilighetens effekt akkurat nå, pluss laderen når den er på.

Rene funksjoner over tilstander fra Home Assistant. Måleren oppgir vanligvis watt og laderen
kilowatt, men enheten leses fra sensoren, og ukjente enheter gir ingen måling i stedet for et
tall som kan være feil med flere tierpotenser.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, NamedTuple

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import State
from homeassistant.util import dt as dt_util

# Faktor til watt for enhetene en effektsensor kan ha.
ENHET_TIL_WATT = {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0, "mW": 0.001}


class Maling(NamedTuple):
    watt: float
    tid: datetime  # når sensoren sist ga en måling, i lokal tid


def les_maling(stat: State | None, standard_enhet: str) -> Maling | None:
    """Effekten i watt fra en sensor, eller None hvis den ikke gir en brukbar måling.

    ``standard_enhet`` gjelder når sensoren ikke oppgir noen enhet.
    """
    if stat is None:
        return None
    try:
        verdi = float(stat.state)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(verdi):
        return None
    faktor = ENHET_TIL_WATT.get(stat.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or standard_enhet)
    if faktor is None:
        return None
    return Maling(verdi * faktor, dt_util.as_local(stat.last_reported or stat.last_updated))


def bruk_na(
    hus: Maling | None, lader: Maling | None, *, lader_aktiv: bool
) -> dict[str, Any] | None:
    """Summen av leilighetens effekt og laderen. None når ingen kilde gir en måling.

    Gir bare den ene kilden en måling, vises den, og ``uten_lader`` eller ``uten_maaler`` sier
    fra om at summen er ufullstendig. Tidspunktet er den siste målingen som er med.
    """
    if not lader_aktiv:
        lader = None
    kilder = [m for m in (hus, lader) if m is not None]
    if not kilder:
        return None
    return {
        "watt": sum(m.watt for m in kilder),
        "tid": max(m.tid for m in kilder),
        "lader_watt": lader.watt if lader is not None else None,
        "uten_lader": lader_aktiv and lader is None,
        "uten_maaler": hus is None,
    }
