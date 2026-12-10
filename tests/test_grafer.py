"""Tallseriene bak grafene: effekt siste 24 timer og kWh per dag. Alle tall er oppdiktede."""

import math
from datetime import date, datetime, timedelta

import pytest

from custom_components.stromregnskap_leietaker.grafer import (
    Dag,
    EffektPunkt,
    dagsserie,
    effektserie,
)

from .data import OSLO

NAA = datetime(2026, 12, 3, 14, 32, tzinfo=OSLO)
TIME = timedelta(hours=1)


def _t(*args) -> datetime:
    return datetime(*args, tzinfo=OSLO)


def _effekt(start: datetime, kw, *, som_tidspunkt=False):
    return {"start": start if som_tidspunkt else start.timestamp(), "mean": kw}


def _timer(*, fra=None, til=None, verdi=lambda i: 0.5 + 0.01 * i):
    """Timesrader fra og med ``fra`` til (ikke med) ``til``."""
    fra = fra or _t(2026, 12, 2, 14)
    til = til or _t(2026, 12, 3, 14)
    rader, i, t = [], 0, fra
    while t < til:
        rader.append(_effekt(t, verdi(i)))
        i, t = i + 1, t + TIME
    return rader


# --------------------------------------------------------------------------- effektserie


def test_effekt_gir_24_hele_timer_og_utelater_timen_som_pagar():
    rader = _timer() + [_effekt(_t(2026, 12, 3, 14), 9.9)]  # 14:00 er ikke ferdig ennå
    serie = effektserie(rader, NAA)
    assert len(serie) == 24
    assert serie[0].start == _t(2026, 12, 2, 14)
    assert serie[-1].start == _t(2026, 12, 3, 13)
    assert [p.kw for p in serie] == pytest.approx([0.5 + 0.01 * i for i in range(24)])
    assert all(p.kw != 9.9 for p in serie)


def test_effekt_manglende_timer_blir_hull_og_ikke_interpolert():
    rader = [r for r in _timer() if r["start"] not in {_t(2026, 12, 3, 1).timestamp()}]
    serie = effektserie(rader, NAA)
    hull = [p.start.hour for p in serie if p.kw is None]
    assert hull == [1]
    assert len(serie) == 24


def test_effekt_null_er_en_gyldig_verdi_men_ugyldige_tall_er_hull():
    rader = _timer(verdi=lambda i: 0.0)
    rader[3]["mean"] = None
    rader[4]["mean"] = float("nan")
    rader[5]["mean"] = float("inf")
    rader[6]["mean"] = "abc"
    rader[7]["mean"] = -0.4  # en effekt kan ikke være negativ for en leilighet uten produksjon
    serie = effektserie(rader, NAA)
    assert [p.kw for p in serie[:3]] == [0.0, 0.0, 0.0]
    assert [p.kw for p in serie[3:8]] == [None] * 5
    assert serie[8].kw == 0.0


def test_effekt_tar_imot_datetime_som_starttid():
    rader = [_effekt(r["start"] and datetime.fromtimestamp(r["start"], OSLO), r["mean"],
                     som_tidspunkt=True) for r in _timer()]  # fmt: skip
    serie = effektserie(rader, NAA)
    assert [p.kw for p in serie] == pytest.approx([0.5 + 0.01 * i for i in range(24)])


def test_effekt_rett_etter_hel_time_venter_vi_pa_statistikken():
    """Timesstatistikk for timen som nettopp sluttet er ikke regnet ut de første minuttene."""
    naa = _t(2026, 12, 3, 14, 3)
    # 13:00-14:00 mangler ennå, og vinduet flyttes en time tilbake, så radene starter en time før
    uten_siste = _timer(fra=_t(2026, 12, 2, 13), til=_t(2026, 12, 3, 13))
    serie = effektserie(uten_siste, naa)
    assert len(serie) == 24
    assert serie[-1].start == _t(2026, 12, 3, 12)  # vinduet flyttes en time tilbake
    assert all(p.kw is not None for p in serie)


def test_effekt_senere_enn_ti_minutter_er_en_manglende_time_et_hull():
    naa = _t(2026, 12, 3, 14, 20)
    serie = effektserie(_timer(til=_t(2026, 12, 3, 13)), naa)
    assert serie[-1].start == _t(2026, 12, 3, 13)
    assert serie[-1].kw is None


def test_effekt_rett_etter_hel_time_med_statistikk_pa_plass_bruker_siste_time():
    naa = _t(2026, 12, 3, 14, 3)
    serie = effektserie(_timer(), naa)
    assert serie[-1].start == _t(2026, 12, 3, 13)
    assert serie[-1].kw is not None


def test_effekt_uten_rader_gir_bare_hull():
    serie = effektserie([], NAA)
    assert len(serie) == 24
    assert all(p == EffektPunkt(p.start, None) for p in serie)


# --------------------------------------------------------------------------- dagsserie


def _stand(dato: date, kwh: float):
    """Timesrad som slutter ved midnatt i starten av ``dato``: målerstanden da."""
    slutt = datetime(dato.year, dato.month, dato.day, tzinfo=OSLO)
    return {"start": (slutt - TIME).timestamp(), "end": slutt.timestamp(), "state": kwh}


def _maaler(*, drop=()):
    rader = [
        _stand(date(2026, 12, 1), 250.0),
        _stand(date(2026, 12, 2), 262.5),
        _stand(date(2026, 12, 3), 273.0),
    ]
    return [r for r in rader if datetime.fromtimestamp(r["end"], OSLO).date() not in drop]


def test_dager_forbruk_per_dag_og_akkumulert():
    s = dagsserie(_maaler(), NAA, start_stand=250.0, na_stand=279.5)
    assert (s.antall, s.i_dag, s.maaned) == (31, 3, date(2026, 12, 1))
    assert s.i_dag_andel == pytest.approx((14 * 60 + 32) / 1440)
    assert [d.dag for d in s.dager] == [date(2026, 12, d) for d in (1, 2, 3)]
    assert [d.kwh for d in s.dager] == pytest.approx([12.5, 10.5, 6.5])
    assert [d.akk for d in s.dager] == pytest.approx([12.5, 23.0, 29.5])


def test_dager_starter_fra_lagret_maanedsstart_foran_statistikken():
    """Samme grunnlag som «Hittil»: sluttverdien er målerstand nå minus lagret månedsstart."""
    rader = _maaler()
    rader[0]["state"] = 249.0  # statistikken avviker litt fra den lagrede avlesningen
    s = dagsserie(rader, NAA, start_stand=250.0, na_stand=279.5)
    assert s.dager[0].kwh == pytest.approx(12.5)
    assert s.dager[-1].akk == pytest.approx(29.5)


def test_dager_uten_lagret_start_brukes_statistikken():
    s = dagsserie(_maaler(), NAA, start_stand=None, na_stand=279.5)
    assert [d.akk for d in s.dager] == pytest.approx([12.5, 23.0, 29.5])


def test_dager_uten_noen_start_mangler_dag_1_og_akkumulert_men_ikke_resten():
    s = dagsserie(_maaler(drop={date(2026, 12, 1)}), NAA, start_stand=None, na_stand=279.5)
    assert [d.kwh for d in s.dager] == [None, pytest.approx(10.5), pytest.approx(6.5)]
    assert [d.akk for d in s.dager] == [None, None, None]


def test_dager_manglende_midnatt_gir_hull_bare_der_den_trengs():
    s = dagsserie(_maaler(drop={date(2026, 12, 2)}), NAA, start_stand=250.0, na_stand=279.5)
    assert [d.kwh for d in s.dager] == [None, None, pytest.approx(6.5)]
    # den akkumulerte verdien er målerstand minus månedsstart, så den trenger bare sin egen midnatt
    assert [d.akk for d in s.dager] == [None, pytest.approx(23.0), pytest.approx(29.5)]


def test_dager_uten_live_stand_mangler_i_dag():
    s = dagsserie(_maaler(), NAA, start_stand=250.0, na_stand=None)
    assert [d.kwh for d in s.dager] == [pytest.approx(12.5), pytest.approx(10.5), None]
    assert s.dager[-1].akk is None


def test_dager_synkende_teller_er_hull_og_aldri_negativt_forbruk():
    rader = _maaler()
    rader[2]["state"] = 100.0  # lavere enn dagen før: utskiftet måler eller feil, ikke forbruk
    s = dagsserie(rader, NAA, start_stand=250.0, na_stand=279.5)
    assert s.dager[1].kwh is None
    assert s.dager[1].akk is None
    assert all(d.kwh is None or d.kwh >= 0 for d in s.dager)
    assert all(d.akk is None or d.akk >= 0 for d in s.dager)


def test_dager_uendret_teller_er_null_forbruk_ikke_hull():
    rader = _maaler()
    rader[1]["state"] = 250.0
    s = dagsserie(rader, NAA, start_stand=250.0, na_stand=279.5)
    assert s.dager[0].kwh == 0.0


def test_dager_ugyldige_stander_i_statistikken_er_hull():
    rader = _maaler()
    rader[1]["state"] = None
    rader[2]["state"] = math.nan
    s = dagsserie(rader, NAA, start_stand=250.0, na_stand=279.5)
    assert [d.akk for d in s.dager] == [None, None, pytest.approx(29.5)]


def test_dager_forste_i_maaneden_har_bare_i_dag():
    naa = _t(2026, 12, 1, 0, 20)
    s = dagsserie([], naa, start_stand=250.0, na_stand=251.1)
    assert s.i_dag == 1
    assert s.i_dag_andel == pytest.approx(20 / 1440)
    assert s.dager == [Dag(date(2026, 12, 1), pytest.approx(1.1), pytest.approx(1.1))]


def test_dager_siste_dag_i_en_maaned_med_30_dager():
    naa = _t(2026, 11, 30, 23, 0)
    s = dagsserie([], naa, start_stand=100.0, na_stand=130.0)
    assert (s.antall, s.i_dag) == (30, 30)
    assert len(s.dager) == 30
    # midnattene mangler i statistikken, men siste dag har både live og månedsstart
    assert s.dager[-1].akk == pytest.approx(30.0)
    assert s.dager[-1].kwh is None


def test_dager_tar_imot_datetime_som_sluttid():
    rader = _maaler()
    for r in rader:
        r["end"] = datetime.fromtimestamp(r["end"], OSLO)
    s = dagsserie(rader, NAA, start_stand=250.0, na_stand=279.5)
    assert [d.kwh for d in s.dager] == pytest.approx([12.5, 10.5, 6.5])


def test_dager_live_stand_under_maanedsstart_er_hull():
    s = dagsserie(_maaler(), NAA, start_stand=250.0, na_stand=240.0)
    assert s.dager[-1].akk is None
    assert s.dager[-1].kwh is None
