"""«Brukes nå» og de tre grafene på leietakersiden. Alle tall er oppdiktede."""

import re
from datetime import date, datetime, timedelta

import pytest

from custom_components.stromregnskap_leietaker.grafer import Dag, DagsSerie, EffektPunkt
from custom_components.stromregnskap_leietaker.page import CSS, render_side

from .data import OSLO, side_ctx

NAA = datetime(2026, 12, 3, 14, 32, tzinfo=OSLO)


def _bruk(**over):
    d = {
        "watt": 1250.0,
        "tid": NAA - timedelta(seconds=40),
        "lader_watt": None,
        "uten_lader": False,
        "uten_maaler": False,
    }
    d.update(over)
    return d


def _effekt(verdier):
    start = datetime(2026, 12, 2, 14, tzinfo=OSLO)
    return [EffektPunkt(start + timedelta(hours=i), v) for i, v in enumerate(verdier)]


def _dager(rader, *, antall=31, andel=0.6):
    dager = [Dag(date(2026, 12, n), k, a) for n, (k, a) in enumerate(rader, start=1)]
    return DagsSerie(date(2026, 12, 1), antall, len(dager), andel, dager)


EFFEKT = _effekt([0.5] * 10 + [2.35] + [0.9] * 13)  # 2,35 kW kl. 00:00 (indeks 10 = 00:00)
DAGER = _dager([(12.5, 12.5), (10.5, 23.0), (6.5, 29.5)])


def _grafer(**over):
    g = {"effekt": EFFEKT, "dager": DAGER, "har_lader": False}
    g.update(over)
    return g


def _side(**over):
    ctx = side_ctx(oppdatert=NAA, **over)
    return render_side(ctx)


def _tekst(html: str) -> str:
    """Synlig tekst: uten tagger, med forkortede mellomrom."""
    uten_svg = re.sub(r"<svg.*?</svg>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", uten_svg).replace(" ", " "))


# --------------------------------------------------------------------------- uten nytt innhold


def test_gammel_kontekst_uten_nokler_gir_ingen_nye_seksjoner():
    html = _side()
    assert "Brukes nå" not in html
    assert "<svg" not in html
    assert "Effekt siste 24 timer" not in html


# --------------------------------------------------------------------------- Brukes nå


def test_brukes_na_viser_effekt_i_kw_og_klokkeslett():
    html = _side(bruk_na=_bruk())
    t = _tekst(html)
    assert "Brukes nå" in t
    assert "1,25 kW" in t
    assert "Målt kl. 14:31" in t


def test_brukes_na_under_1_kw_vises_i_watt():
    t = _tekst(_side(bruk_na=_bruk(watt=850.0)))
    assert "850 W" in t
    assert "kW" not in t.split("Brukes nå")[1].split("Denne måneden")[0]


def test_brukes_na_med_malt_for_i_gar_viser_dato():
    gammel = datetime(2026, 12, 2, 23, 58, tzinfo=OSLO)
    t = _tekst(_side(bruk_na=_bruk(tid=gammel)))
    assert "Målt 02.12.2026 kl. 23:58" in t


def test_brukes_na_viser_laderen_som_egen_linje_naar_den_bruker_strom():
    t = _tekst(_side(bruk_na=_bruk(watt=8650.0, lader_watt=7400.0)))
    assert "8,65 kW" in t
    assert "Herav elbil-lader: 7,40 kW" in t


def test_brukes_na_skjuler_laderlinjen_naar_laderen_star():
    for lader_watt in (None, 0.0):
        assert "Herav elbil-lader" not in _tekst(_side(bruk_na=_bruk(lader_watt=lader_watt)))


def test_brukes_na_sier_fra_naar_laderen_mangler():
    t = _tekst(_side(bruk_na=_bruk(uten_lader=True)))
    assert "Elbil-laderen gir ingen måling akkurat nå, så tallet kan være for lavt." in t


def test_brukes_na_sier_fra_naar_leilighetens_maaler_mangler():
    t = _tekst(_side(bruk_na=_bruk(watt=7400.0, lader_watt=7400.0, uten_maaler=True)))
    assert "Leilighetens måler gir ingen måling akkurat nå. Tallet viser bare elbil-laderen." in t


def test_brukes_na_uten_noen_maaling():
    html = _side(bruk_na=None)
    t = _tekst(html)
    assert "Brukes nå" in t and "Ingen måling akkurat nå" in t
    assert "Målt kl." not in t
    assert html.index("Brukes nå") < html.index("Denne måneden")


def test_brukes_na_staar_over_hittil_og_etter_betaling():
    html = _side(bruk_na=_bruk())
    assert html.index("<h2>Betaling</h2>") < html.index("<h2>Brukes nå</h2>")
    assert html.index("<h2>Brukes nå</h2>") < html.index("Denne måneden – hittil")


# --------------------------------------------------------------------------- grafene


def test_tre_grafer_i_rekkefolge_mellom_kortene():
    html = _side(bruk_na=_bruk(), grafer=_grafer())
    steder = [
        html.index(x)
        for x in (
            "<h2>Brukes nå</h2>",
            'id="graf-effekt-t"',
            "Denne måneden – hittil",
            'id="graf-dager-t"',
            'id="graf-maaned-t"',
            "<h2>Historikk</h2>",
        )
    ]
    assert steder == sorted(steder)
    assert html.count("<svg") == 3


def test_overskriftene_nevner_maaneden_og_innholdet():
    t = _tekst(_side(grafer=_grafer()))
    assert "Effekt siste 24 timer" in t
    assert "Forbruk per dag i desember" in t
    assert "Samlet forbruk i desember" in t


def test_effektgrafen_har_tekstsammendrag_og_samme_tekst_i_desc():
    html = _side(grafer=_grafer())
    t = _tekst(html)
    assert "Høyest 2,35 kW kl. 00:00." in t
    assert "Gjennomsnitt 0,79 kW." in t
    assert "mangler" not in t.split("Effekt siste 24 timer")[1].split("Denne måneden")[0]
    desc = re.search(r'<desc id="graf-effekt-d">(.*?)</desc>', html).group(1)
    assert "Høyest 2,35 kW kl. 00:00." in desc


def test_effektgrafen_teller_manglende_timer():
    verdier = [0.5] * 24
    verdier[3] = verdier[4] = None
    t = _tekst(_side(grafer=_grafer(effekt=_effekt(verdier))))
    assert "2 timer mangler måledata." in t
    verdier[4] = 0.5
    t = _tekst(_side(grafer=_grafer(effekt=_effekt(verdier))))
    assert "1 time mangler måledata." in t


def test_effektgrafen_uten_noen_verdier_forklarer_i_stedet_for_a_tegne():
    html = _side(grafer=_grafer(effekt=_effekt([None] * 24)))
    assert 'id="graf-effekt-t"' not in html
    assert "Ingen måledata for de siste 24 timene." in _tekst(html)


def test_grafer_uten_statistikk_forklarer():
    html = _side(grafer=_grafer(effekt=None, dager=None))
    assert html.count("<svg") == 0
    t = _tekst(html)
    assert t.count("Grafen er ikke tilgjengelig akkurat nå.") == 3


def test_dagsgrafen_har_sammendrag_for_hele_dager_og_i_dag():
    t = _tekst(_side(grafer=_grafer()))
    assert "I dag hittil: 6,5 kWh." in t
    assert "Største dag: 12,5 kWh (1. desember)." in t
    assert "Gjennomsnitt: 11,5 kWh per dag." in t  # bare ferdige dager: (12,5 + 10,5) / 2


def test_dagsgrafen_teller_dager_uten_data_og_utelater_dem_fra_snittet():
    dager = _dager([(12.5, 12.5), (None, None), (6.5, 19.0)])
    t = _tekst(_side(grafer=_grafer(dager=dager)))
    assert "1 dag mangler måledata." in t
    assert "Gjennomsnitt: 12,5 kWh per dag." in t


def test_dagsgrafen_forste_i_maaneden_har_bare_i_dag():
    dager = _dager([(1.1, 1.1)], andel=0.01)
    t = _tekst(_side(grafer=_grafer(dager=dager)))
    assert "I dag hittil: 1,1 kWh." in t
    assert "Gjennomsnitt:" not in t and "Største dag" not in t


def test_dagsgrafen_uten_verdier_forklarer():
    dager = _dager([(None, None), (None, None)])
    html = _side(grafer=_grafer(dager=dager))
    assert 'id="graf-dager-t"' not in html and 'id="graf-maaned-t"' not in html
    assert _tekst(html).count("Ingen måledata for denne måneden.") == 2


def test_maanedsgrafen_forklarer_tolkningen_og_viser_summen_hittil():
    t = _tekst(_side(grafer=_grafer()))
    assert "Hittil i desember: 29,5 kWh." in t
    assert "Kurven viser summen fra den 1. til nå. Resten av måneden er ikke anslått." in t


def test_maanedsgrafen_med_hull_i_midten_teller_dagene():
    dager = _dager([(12.5, 12.5), (None, None), (6.5, 29.5)])
    t = _tekst(_side(grafer=_grafer(dager=dager)))
    seksjon = t.split("Samlet forbruk i desember")[1].split("Historikk")[0]
    assert "1 dag mangler måledata." in seksjon


def test_elbil_laderen_er_ikke_med_i_grafene_og_det_staar_det():
    t = _tekst(_side(grafer=_grafer(har_lader=True)))
    assert t.count("Elbil-laderen er ikke med i grafen.") == 3
    t = _tekst(_side(grafer=_grafer(har_lader=False)))
    assert "ikke med i grafen" not in t


def test_siden_med_grafer_har_fortsatt_ingen_script_eller_eksterne_ressurser():
    html = _side(bruk_na=_bruk(), grafer=_grafer())
    assert "<script" not in html
    assert "http://" not in html and "https://" not in html
    assert 'src="' not in html
    assert 'http-equiv="refresh" content="60"' in html


def test_graffargen_finnes_for_lys_og_morkt_tema():
    lys, mork = CSS.split("@media (prefers-color-scheme: dark)")
    assert "--graf:" in lys
    assert "--graf:" in mork.split("}")[0] + "}"
    assert ".graf .linje" in CSS and "var(--graf)" in CSS


@pytest.mark.parametrize("grafer", [None, {}])
def test_ukjent_eller_tom_grafnokkel_gir_ingen_grafkort(grafer):
    html = _side(grafer=grafer)
    assert "<svg" not in html
