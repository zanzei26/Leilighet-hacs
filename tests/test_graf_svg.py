"""Inline SVG for grafene: struktur, tilgjengelighet, hull og skalering. Oppdiktede tall."""

import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import pytest

from custom_components.stromregnskap_leietaker.graf_svg import (
    dager_svg,
    effekt_svg,
    maaned_svg,
)
from custom_components.stromregnskap_leietaker.grafer import Dag, DagsSerie, EffektPunkt

from .data import OSLO

START = datetime(2026, 12, 2, 14, tzinfo=OSLO)


def _punkter(verdier):
    return [EffektPunkt(START + timedelta(hours=i), v) for i, v in enumerate(verdier)]


def _tre(svg: str) -> ET.Element:
    return ET.fromstring(svg)  # må være velformet XML


def _klasse(rot: ET.Element, tag: str, klasse: str) -> list[ET.Element]:
    return [e for e in rot.iter(tag) if klasse in (e.get("class") or "").split()]


def _tekster(rot: ET.Element) -> list[str]:
    return [e.text for e in rot.iter("text")]


def _tall(d: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", d)]


def _serie(akk_og_kwh, *, i_dag=None, andel=0.5, antall=31):
    """``akk_og_kwh``: liste av (kwh, akk) fra den 1. i måneden."""
    dager = [Dag(date(2026, 12, n), k, a) for n, (k, a) in enumerate(akk_og_kwh, start=1)]
    return DagsSerie(date(2026, 12, 1), antall, i_dag or len(dager), andel, dager)


DESEMBER = _serie([(12.5, 12.5), (10.5, 23.0), (6.5, 29.5)], andel=0.6)


# --------------------------------------------------------------------------- felles


@pytest.mark.parametrize(
    ("svg", "prefiks"),
    [
        (effekt_svg(_punkter([0.5] * 24), "Tittel", "Beskrivelse"), "graf-effekt"),
        (dager_svg(DESEMBER, "Tittel", "Beskrivelse"), "graf-dager"),
        (maaned_svg(DESEMBER, "Tittel", "Beskrivelse"), "graf-maaned"),
    ],
)
def test_alle_grafer_er_tilgjengelige_og_uten_eksterne_ressurser(svg, prefiks):
    rot = _tre(svg)
    assert rot.tag == "svg"
    assert rot.get("role") == "img"
    assert "graf" in rot.get("class").split()
    assert rot.get("viewBox")
    etiketter = rot.get("aria-labelledby").split()
    ider = {e.get("id"): e for e in rot.iter() if e.get("id")}
    assert etiketter == [f"{prefiks}-t", f"{prefiks}-d"]
    assert ider[f"{prefiks}-t"].tag == "title" and ider[f"{prefiks}-t"].text == "Tittel"
    assert ider[f"{prefiks}-d"].tag == "desc" and ider[f"{prefiks}-d"].text == "Beskrivelse"
    liten = svg.lower()
    for forbudt in ("<script", "http", "href", "xlink", "<image", "<use", "onload", "url("):
        assert forbudt not in liten
    # ingen faste farger: lys og mørk drakt styres av CSS-variablene på siden
    assert "#" not in svg and "rgb" not in liten and "fill=" not in liten
    assert "style=" not in liten


def test_tittel_og_beskrivelse_escapes():
    svg = effekt_svg(_punkter([1.0, 2.0]), 'a <b> & "c"', "<script>x</script>")
    rot = _tre(svg)
    assert next(rot.iter("title")).text == 'a <b> & "c"'
    assert "<script" not in svg


def test_uten_gyldige_punkter_gis_ingen_graf():
    assert effekt_svg(_punkter([None] * 24), "t", "d") is None
    assert effekt_svg([], "t", "d") is None
    tom = _serie([(None, None), (None, None)])
    assert dager_svg(tom, "t", "d") is None
    assert maaned_svg(tom, "t", "d") is None


# --------------------------------------------------------------------------- graf 1


def test_effekt_en_sammenhengende_linje_og_flate():
    rot = _tre(effekt_svg(_punkter([0.4 + 0.05 * (i % 5) for i in range(24)]), "t", "d"))
    assert len(_klasse(rot, "path", "linje")) == 1
    assert len(_klasse(rot, "path", "flate")) == 1
    assert _klasse(rot, "circle", "punkt") == []
    d = _klasse(rot, "path", "linje")[0].get("d")
    assert d.count("M") == 1 and d.count("L") == 23


def test_effekt_hull_deler_linjen_og_trekker_ingen_strek_over_hullet():
    verdier = [1.0, 1.2, 1.1, None, None, 0.8, 0.9, 1.0]
    rot = _tre(effekt_svg(_punkter(verdier), "t", "d"))
    linjer = _klasse(rot, "path", "linje")
    assert len(linjer) == 2
    x_forste = _tall(linjer[0].get("d"))[0::2]
    x_andre = _tall(linjer[1].get("d"))[0::2]
    assert max(x_forste) < min(x_andre)
    # hullet på to timer er to timer bredt i tegningen
    steg = (x_forste[-1] - x_forste[0]) / 2
    assert min(x_andre) - max(x_forste) == pytest.approx(3 * steg, abs=0.3)


def test_effekt_enkeltpunkt_mellom_hull_tegnes_som_prikk():
    rot = _tre(effekt_svg(_punkter([1.0, 1.0, None, 2.0, None, 1.5, 1.5]), "t", "d"))
    assert len(_klasse(rot, "circle", "punkt")) == 1
    assert len(_klasse(rot, "path", "linje")) == 2


def test_effekt_null_effekt_gir_linje_pa_nullinjen_ikke_hull():
    rot = _tre(effekt_svg(_punkter([0.0, 0.0, 0.0, 0.0]), "t", "d"))
    d = _klasse(rot, "path", "linje")[0].get("d")
    ys = _tall(d)[1::2]
    assert len(set(ys)) == 1


def test_effekt_aksen_har_pene_verdier_og_hoyeste_verdi_er_innenfor():
    rot = _tre(effekt_svg(_punkter([0.2, 2.35, 1.0]), "t", "d"))
    tekster = _tekster(rot)
    assert {"0", "1,5", "3", "kW"} <= set(tekster)
    ys = _tall(_klasse(rot, "path", "linje")[0].get("d"))[1::2]
    ramme = [float(e.get("y1")) for e in _klasse(rot, "line", "rutenett")]
    assert min(ys) >= min(ramme) - 0.01 and max(ys) <= max(ramme) + 0.01


def test_effekt_liten_effekt_far_passende_akse():
    tekster = _tekster(_tre(effekt_svg(_punkter([0.05, 0.12, 0.08]), "t", "d")))
    assert {"0", "0,08", "0,16", "kW"} <= set(tekster)


def test_effekt_klokkeslett_pa_aksen_hver_sjette_time():
    tekster = _tekster(_tre(effekt_svg(_punkter([0.5] * 24), "t", "d")))
    klokkeslett = [t for t in tekster if re.fullmatch(r"\d\d:00", t)]
    assert sorted(klokkeslett) == ["00:00", "06:00", "12:00", "18:00"]  # ikke flere, ikke færre


# --------------------------------------------------------------------------- graf 2


def test_dager_en_stolpe_per_dag_med_data_og_i_dag_er_markert():
    rot = _tre(dager_svg(DESEMBER, "t", "d"))
    stolper = _klasse(rot, "rect", "stolpe")
    assert len(stolper) == 3
    assert "idag" in stolper[-1].get("class").split()
    assert all("idag" not in s.get("class").split() for s in stolper[:-1])
    hoyder = [float(s.get("height")) for s in stolper]
    assert hoyder[0] > hoyder[1] > hoyder[2] > 0
    assert hoyder[0] / hoyder[1] == pytest.approx(12.5 / 10.5, rel=0.01)


def test_dager_manglende_dag_blir_tom_plass():
    serie = _serie([(12.5, 12.5), (None, None), (6.5, 29.5)])
    rot = _tre(dager_svg(serie, "t", "d"))
    stolper = _klasse(rot, "rect", "stolpe")
    assert len(stolper) == 2
    x = [float(s.get("x")) for s in stolper]
    bredde = float(stolper[0].get("width"))
    assert x[1] - x[0] > 2 * bredde  # det står en hel dag tom mellom dem


def test_dager_aksen_dekker_hele_maaneden():
    rot = _tre(dager_svg(DESEMBER, "t", "d"))
    stolper = _klasse(rot, "rect", "stolpe")
    rutenett = _klasse(rot, "line", "rutenett")
    venstre = min(float(r.get("x1")) for r in rutenett)
    hoyre = max(float(r.get("x2")) for r in rutenett)
    siste_x = float(stolper[-1].get("x")) + float(stolper[-1].get("width"))
    assert siste_x < venstre + (hoyre - venstre) * 4 / 31  # tre dager av 31, resten er tomt
    tekster = _tekster(rot)
    assert {"1", "5", "10", "15", "20", "25", "30"} <= set(tekster)
    assert "kWh" in tekster


def test_dager_null_forbruk_gir_ingen_synlig_stolpe_men_ingen_feil():
    rot = _tre(dager_svg(_serie([(0.0, 0.0), (0.0, 0.0)]), "t", "d"))
    assert all(float(s.get("height")) == 0 for s in _klasse(rot, "rect", "stolpe"))


# --------------------------------------------------------------------------- graf 3


def test_maaned_kurven_starter_i_null_og_slutter_ved_i_dag_midt_i_maaneden():
    rot = _tre(maaned_svg(DESEMBER, "t", "d"))
    linjer = _klasse(rot, "path", "linje")
    assert len(linjer) == 1
    tall = _tall(linjer[0].get("d"))
    xs, ys = tall[0::2], tall[1::2]
    assert len(xs) == 4  # 0, slutten av dag 1, slutten av dag 2 og nå
    rutenett = _klasse(rot, "line", "rutenett")
    venstre = min(float(r.get("x1")) for r in rutenett)
    hoyre = max(float(r.get("x2")) for r in rutenett)
    bredde = hoyre - venstre
    assert xs[0] == pytest.approx(venstre, abs=0.1)
    assert xs[1] == pytest.approx(venstre + bredde * 1 / 31, abs=0.1)
    assert xs[2] == pytest.approx(venstre + bredde * 2 / 31, abs=0.1)
    assert xs[3] == pytest.approx(venstre + bredde * 2.6 / 31, abs=0.1)  # 2 dager + 0,6 av i dag
    assert ys == sorted(ys, reverse=True)  # kurven stiger (y går nedover i SVG)
    assert max(xs) < venstre + bredde / 2  # måneden er ikke over, resten står tomt


def test_maaned_hull_i_kurven_gir_to_deler():
    serie = _serie([(12.5, 12.5), (None, None), (6.5, 29.5)])
    rot = _tre(maaned_svg(serie, "t", "d"))
    assert len(_klasse(rot, "path", "linje")) == 1  # 0 og dag 1
    assert len(_klasse(rot, "circle", "punkt")) == 1  # i dag står alene etter hullet


def test_maaned_uten_maanedsstart_er_det_ingen_kurve():
    serie = _serie([(None, None), (10.5, None), (6.5, None)])
    assert maaned_svg(serie, "t", "d") is None


def test_maaned_aksen_dekker_sluttverdien():
    rot = _tre(maaned_svg(_serie([(60.0, 60.0), (45.0, 105.0)]), "t", "d"))
    assert {"0", "60", "120", "kWh"} <= set(_tekster(rot))
