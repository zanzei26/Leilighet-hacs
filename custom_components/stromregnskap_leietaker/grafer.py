"""Tallserier til grafene på leietakersiden.

Rene funksjoner over timesstatistikk fra Home Assistant (rader med ``start``, ``end``, ``mean``
og ``state``). Alt som mangler eller er ugyldig blir ``None``, aldri en gjettet verdi, slik at
tegningen kan la det stå tomt i stedet for å trekke en feil strek.
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Iterable
from datetime import date, datetime, time
from typing import Any, NamedTuple

TIME = 3600
# Så lenge etter hel time regner vi med at timesstatistikken for timen som nettopp sluttet
# ikke er ferdig regnet ut (Home Assistant gjør det i løpet av få minutter).
STATISTIKK_FRIST = 600


class EffektPunkt(NamedTuple):
    start: datetime  # starten på timen, i lokal tid
    kw: float | None  # middeleffekt i timen


class Dag(NamedTuple):
    dag: date
    kwh: float | None  # forbruk denne dagen (for i dag: hittil i dag)
    akk: float | None  # sum fra månedsstart til slutten av dagen (for i dag: til nå)


class DagsSerie(NamedTuple):
    maaned: date  # første dag i måneden
    antall: int  # dager i måneden
    i_dag: int  # dagens nummer i måneden
    i_dag_andel: float  # hvor stor del av i dag som er gått (0–1)
    dager: list[Dag]  # fra den 1. til og med i dag


def _tid(verdi: Any) -> float:
    return verdi.timestamp() if isinstance(verdi, datetime) else float(verdi)


def _tall(verdi: Any) -> float | None:
    try:
        tall = float(verdi)
    except (TypeError, ValueError):
        return None
    return tall if math.isfinite(tall) else None


def _per_tid(rader: Iterable[dict[str, Any]], tidsfelt: str, verdifelt: str) -> dict[int, float]:
    """Gyldige verdier etter tidspunkt (hele sekunder)."""
    ut: dict[int, float] = {}
    for rad in rader:
        tid, verdi = rad.get(tidsfelt), _tall(rad.get(verdifelt))
        if tid is not None and verdi is not None:
            ut[round(_tid(tid))] = verdi
    return ut


def effektserie(rader: list[dict[str, Any]], naa: datetime, timer: int = 24) -> list[EffektPunkt]:
    """Middeleffekt (kW) per hele time de siste ``timer`` timene. Timen som pågår er ikke med."""
    effekt = _per_tid(rader, "start", "mean")
    slutt = int(naa.timestamp() // TIME * TIME)
    if naa.timestamp() - slutt < STATISTIKK_FRIST and (slutt - TIME) not in effekt:
        slutt -= TIME
    punkter = []
    for k in range(timer, 0, -1):
        start = slutt - k * TIME
        kw = effekt.get(start)
        if kw is not None and kw < 0:
            kw = None  # en negativ effekt er en målefeil for en leilighet uten produksjon
        punkter.append(EffektPunkt(datetime.fromtimestamp(start, naa.tzinfo), kw))
    return punkter


def dagsserie(
    rader: list[dict[str, Any]],
    naa: datetime,
    start_stand: float | None,
    na_stand: float | None,
) -> DagsSerie:
    """Forbruk per dag og akkumulert denne måneden, fra målerstander ved midnatt.

    ``rader`` er timesstatistikk for måleren: raden som slutter ved midnatt gir målerstanden da.
    ``start_stand`` er den lagrede målerstanden ved månedsskiftet (den samme som «Hittil»
    bruker) og går foran statistikken. ``na_stand`` er målerstanden nå.
    """
    stand = _per_tid(rader, "end", "state")
    i_dag = naa.date()
    maaned = i_dag.replace(day=1)

    def midnatt(dag: date) -> datetime:
        return datetime.combine(dag, time.min, tzinfo=naa.tzinfo)

    def avlesning(dag: date) -> float | None:
        return stand.get(round(midnatt(dag).timestamp()))

    base = start_stand if start_stand is not None else avlesning(maaned)
    dager = []
    for nr in range(1, i_dag.day + 1):
        dag = maaned.replace(day=nr)
        fra = base if nr == 1 else avlesning(dag)
        til = na_stand if nr == i_dag.day else avlesning(dag.replace(day=nr + 1))
        kwh = til - fra if fra is not None and til is not None and til >= fra else None
        akk = til - base if base is not None and til is not None and til >= base else None
        dager.append(Dag(dag, kwh, akk))

    start_i_dag = midnatt(i_dag).timestamp()
    neste = midnatt(date.fromordinal(i_dag.toordinal() + 1)).timestamp()
    andel = min(max((naa.timestamp() - start_i_dag) / (neste - start_i_dag), 0.0), 1.0)
    antall = calendar.monthrange(maaned.year, maaned.month)[1]
    return DagsSerie(maaned, antall, i_dag.day, andel, dager)
