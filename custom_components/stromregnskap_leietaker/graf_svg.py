"""Inline SVG til grafene på leietakersiden.

Ren funksjon: tall inn, SVG-tekst ut. Siden skal ikke ha JavaScript eller eksterne ressurser,
så grafene er bare former med klassenavn. Farger og tekststørrelse kommer fra CSS-variablene på
siden, slik at lys og mørk drakt følger resten av siden (se ``CSS`` i page.py).

Manglende verdier tegnes ikke: en linje deles ved hull, og en stolpe uteblir. Finnes det ingen
gyldige verdier i det hele tatt, returneres ``None``, og siden forklarer det med tekst i stedet.
"""

from __future__ import annotations

import math
from html import escape

from .grafer import DagsSerie, EffektPunkt
from .tallformat import fmt_tall

BREDDE, HOYDE = 340, 190
X0, X1 = 36.0, 322.0  # plottområdet, i viewBox-enheter
Y0, Y1 = 22.0, 164.0
AKSE_Y = 182.0  # grunnlinjen for tekst under aksen
PENE_MAKS = (1.0, 1.2, 1.6, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0)  # slik at midten også blir et pent tall


def _f(tall: float) -> str:
    return f"{tall:.1f}"


def _pen_maks(verdi: float) -> float:
    """Øvre grense på aksen: litt over største verdi, og et tall som deler seg pent i to."""
    if verdi <= 0:
        return 1.0
    onsket = verdi * 1.05
    grunn = 10.0 ** math.floor(math.log10(onsket))
    for m in PENE_MAKS:
        if m * grunn >= onsket * (1 - 1e-9):
            return round(m * grunn, 10)
    return round(10 * grunn, 10)  # pragma: no cover - 10 × grunn er alltid nok


def _akse_tall(verdi: float) -> str:
    for desimaler in range(4):
        skalert = verdi * 10**desimaler
        if abs(skalert - round(skalert)) < 1e-6:
            return fmt_tall(verdi, desimaler)
    return fmt_tall(verdi, 3)  # pragma: no cover - aksen deles alltid pent


def _y(verdi: float, maks: float) -> float:
    return Y1 - verdi / maks * (Y1 - Y0)


def _ramme(maks: float, enhet: str) -> str:
    """Rutenett ved 0, halvparten og toppen, med tall og enhet på venstre side."""
    ut = ['<g class="rutenett">']
    tekst = [f'<text class="enhet" x="2" y="12">{escape(enhet)}</text>']
    for verdi in (0.0, maks / 2, maks):
        y = _y(verdi, maks)
        ut.append(f'<line class="rutenett" x1="{_f(X0)}" y1="{_f(y)}" x2="{_f(X1)}" y2="{_f(y)}"/>')
        tekst.append(
            f'<text class="akse" x="{_f(X0 - 4)}" y="{_f(y + 4)}" text-anchor="end">'
            f"{_akse_tall(verdi)}</text>"
        )
    ut.append("</g>")
    return "".join(ut + tekst)


def _akseetikett(x: float, tekst: str) -> str:
    return f'<text class="akse" x="{_f(x)}" y="{_f(AKSE_Y)}" text-anchor="middle">{tekst}</text>'


def _linjer(punkter: list[tuple[float, float] | None]) -> str:
    """Linje og flate for hver sammenhengende strekning. ``None`` er et hull.

    En strekning på ett punkt blir en prikk, siden en linje trenger to.
    """
    strekninger: list[list[tuple[float, float]]] = [[]]
    for p in punkter:
        if p is None:
            if strekninger[-1]:
                strekninger.append([])
        else:
            strekninger[-1].append(p)
    ut = []
    for s in (s for s in strekninger if s):
        if len(s) == 1:
            ut.append(f'<circle class="punkt" cx="{_f(s[0][0])}" cy="{_f(s[0][1])}" r="2.5"/>')
            continue
        d = "M" + " L".join(f"{_f(x)},{_f(y)}" for x, y in s)
        bunn = f"L{_f(s[-1][0])},{_f(Y1)} L{_f(s[0][0])},{_f(Y1)} Z"
        ut.append(f'<path class="flate" d="{d} {bunn}"/>')
        ut.append(f'<path class="linje" d="{d}"/>')
    return "".join(ut)


def _svg(prefiks: str, tittel: str, beskrivelse: str, innhold: str) -> str:
    return (
        f'<svg class="graf" viewBox="0 0 {BREDDE} {HOYDE}" role="img" '
        f'aria-labelledby="{prefiks}-t {prefiks}-d">'
        f'<title id="{prefiks}-t">{escape(tittel)}</title>'
        f'<desc id="{prefiks}-d">{escape(beskrivelse)}</desc>'
        f"{innhold}</svg>"
    )


def effekt_svg(punkter: list[EffektPunkt], tittel: str, beskrivelse: str) -> str | None:
    """Middeleffekt per time som linje med flate under. ``None`` hvis ingen time har verdi."""
    gyldige = [p.kw for p in punkter if p.kw is not None]
    if not gyldige:
        return None
    maks = _pen_maks(max(gyldige))
    steg = (X1 - X0) / max(len(punkter) - 1, 1)
    xy = [None if p.kw is None else (X0 + i * steg, _y(p.kw, maks)) for i, p in enumerate(punkter)]
    etiketter = "".join(
        _akseetikett(X0 + i * steg, f"{p.start.hour:02d}:00")
        for i, p in enumerate(punkter)
        if p.start.hour % 6 == 0
    )
    innhold = _ramme(maks, "kW") + _linjer(xy) + etiketter
    return _svg("graf-effekt", tittel, beskrivelse, innhold)


def _dagsetiketter(antall: int) -> str:
    """Dagsnummer midt under hver dag: den 1. og hver femte dag."""
    bredde = (X1 - X0) / antall
    return "".join(
        _akseetikett(X0 + (nr - 0.5) * bredde, str(nr))
        for nr in range(1, antall + 1)
        if nr == 1 or nr % 5 == 0
    )


def dager_svg(serie: DagsSerie, tittel: str, beskrivelse: str) -> str | None:
    """Forbruk per dag som stolper over hele måneden. ``None`` hvis ingen dag har verdi."""
    verdier = [d.kwh for d in serie.dager if d.kwh is not None]
    if not verdier:
        return None
    maks = _pen_maks(max(verdier))
    bredde = (X1 - X0) / serie.antall
    stolper = []
    for nr, dag in enumerate(serie.dager, start=1):
        if dag.kwh is None:
            continue
        hoyde = dag.kwh / maks * (Y1 - Y0)
        klasse = "stolpe idag" if nr == serie.i_dag else "stolpe"
        stolper.append(
            f'<rect class="{klasse}" x="{_f(X0 + (nr - 1) * bredde + bredde * 0.15)}" '
            f'y="{_f(Y1 - hoyde)}" width="{_f(bredde * 0.7)}" height="{_f(hoyde)}"/>'
        )
    innhold = _ramme(maks, "kWh") + "".join(stolper) + _dagsetiketter(serie.antall)
    return _svg("graf-dager", tittel, beskrivelse, innhold)


def maaned_svg(serie: DagsSerie, tittel: str, beskrivelse: str) -> str | None:
    """Akkumulert forbruk fra den 1. til nå, over en akse som dekker hele måneden.

    ``None`` uten gyldig kWh-sum (for eksempel når månedsstarten mangler).
    """
    summer = [d.akk for d in serie.dager if d.akk is not None]
    if not summer:
        return None
    maks = _pen_maks(max(summer))
    bredde = (X1 - X0) / serie.antall
    # (dager fra månedsstart, kWh): null ved start, slutten av hver dag, og nå for i dag
    verdier = [(0.0, 0.0)] + [
        (nr if nr < serie.i_dag else serie.i_dag - 1 + serie.i_dag_andel, dag.akk)
        for nr, dag in enumerate(serie.dager, start=1)
    ]
    xy = [None if akk is None else (X0 + x * bredde, _y(akk, maks)) for x, akk in verdier]
    innhold = _ramme(maks, "kWh") + _linjer(xy) + _dagsetiketter(serie.antall)
    return _svg("graf-maaned", tittel, beskrivelse, innhold)
