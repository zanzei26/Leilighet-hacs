"""Rendering av leietakersiden som én selvstendig HTML-fil.

Ren funksjon: tar en dict og returnerer en streng. Ingen HA-avhengigheter,
ingen eksterne ressurser og ingen JavaScript.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from html import escape
from typing import Any

from .calc import (
    STATUS_BETALT,
    STATUS_VENTER,
    har_lader,
    leilighet_belop,
    utestaaende,
)
from .filnavn import REGNSKAPSNAVN, fakturanavn
from .graf_svg import dager_svg, effekt_svg, maaned_svg
from .grafer import DagsSerie, EffektPunkt
from .tallformat import fmt_effekt, fmt_kwh, fmt_tall

MAANEDER = (
    "januar", "februar", "mars", "april", "mai", "juni",
    "juli", "august", "september", "oktober", "november", "desember",
)  # fmt: skip


def fmt_dato(iso: str) -> str:
    """ISO-dato (YYYY-MM-DD) til dd.mm.åååå."""
    return date.fromisoformat(iso).strftime("%d.%m.%Y")


def maaned_tekst(periode_id: str) -> str:
    """«2026-10» → «oktober 2026»."""
    aar, mnd = periode_id.split("-")
    return f"{MAANEDER[int(mnd) - 1]} {aar}"


def sammendrag(p: dict[str, Any]) -> str:
    """Regnestykket for et oppgjør på én linje: kWh × snittpris = beløp (+ lader)."""
    tekst = (
        f"{fmt_kwh(p['leilighet_kwh'])} kWh × {fmt_tall(p['snitt'], 4)} "
        f"= {fmt_tall(leilighet_belop(p), 2)} kr"
    )
    if p.get("lader_kwh") is not None:
        tekst += (
            f" + lader {fmt_kwh(p['lader_kwh'])} kWh = {fmt_tall(p['lader_belop'], 2)} kr "
            f"(totalt {fmt_tall(p['belop'], 2)} kr)"
        )
    return tekst


def periode_tekst(p: dict[str, Any]) -> str:
    """Månedsnavn, og datointervall hvis perioden ikke starter den 1."""
    tekst = maaned_tekst(p["id"])
    start = date.fromisoformat(p["start"])
    if start.day != 1:
        siste = date.fromisoformat(p["slutt"]) - timedelta(days=1)
        tekst += f" ({start.strftime('%d.%m.')}–{siste.strftime('%d.%m.')})"
    return tekst


def _e(verdi: Any) -> str:
    return escape(str(verdi), quote=True)


def _status_tekst(status: str) -> str:
    return "Betalt" if status == STATUS_BETALT else "Ikke betalt"


def _tidspunkt(dt: datetime) -> str:
    return dt.strftime("%d.%m.%Y %H:%M")


CSS = """
:root { color-scheme: light dark; --bg:#f6f7f9; --kort:#fff; --tekst:#1b1f24; --dempet:#5c6670;
  --linje:#e1e5ea; --ok:#1a7f45; --ok-bg:#e3f4ea; --advarsel:#a4560b; --advarsel-bg:#fdf0e1;
  --graf:#2563eb; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#14171a; --kort:#1e2227; --tekst:#e8ebee; --dempet:#9aa4ae; --linje:#2e343b;
    --ok:#5fd18b; --ok-bg:#16301f; --advarsel:#f0a45a; --advarsel-bg:#3a2a14; --graf:#6ea8fe; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--tekst);
  font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
main { max-width:720px; margin:0 auto; padding:16px; }
h1 { font-size:1.4rem; margin:8px 0 2px; }
h2 { font-size:1.05rem; margin:0 0 8px; }
.sub { color:var(--dempet); margin:0 0 16px; }
.kort { background:var(--kort); border:1px solid var(--linje); border-radius:12px;
  padding:16px; margin:0 0 16px; }
.stor { font-size:2rem; font-weight:700; line-height:1.2; }
.merke { display:inline-block; padding:2px 10px; border-radius:999px; font-size:.85rem;
  font-weight:600; vertical-align:middle; margin-left:8px; }
.merke.ok { background:var(--ok-bg); color:var(--ok); }
.merke.ubetalt { background:var(--advarsel-bg); color:var(--advarsel); }
.tre { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; text-align:center; }
.tre .tall { font-size:1.35rem; font-weight:700; }
.tre .tekst { color:var(--dempet); font-size:.85rem; }
.liten { color:var(--dempet); font-size:.875rem; }
dl { display:grid; grid-template-columns:auto 1fr; gap:4px 16px; margin:8px 0; }
dt { color:var(--dempet); }
dd { margin:0; font-weight:600; }
table { width:100%; border-collapse:collapse; font-size:.9rem; }
th, td { padding:6px 4px; text-align:right; border-bottom:1px solid var(--linje); }
th:first-child, td:first-child { text-align:left; }
tfoot td { font-weight:700; border-bottom:0; }
.rull { overflow-x:auto; }
summary { cursor:pointer; font-weight:600; }
.knapp { display:inline-block; margin-top:4px; padding:4px 10px; border:1px solid var(--linje); border-radius:8px;
  text-decoration:none; color:var(--tekst); font-weight:600; font-size:.85rem; }
.knapp:hover { background:var(--bg); }
.nb { white-space:nowrap; }
@media (max-width: 360px) { main { padding:10px; } .kort { padding:12px; }
  table { font-size:.8rem; } th, td { padding:6px 2px; } .knapp { padding:3px 7px; } }
.knapp.stor { padding:8px 14px; font-size:.95rem; }
.graf { display:block; width:100%; max-width:520px; height:auto; margin:8px 0; }
.graf text { fill:var(--dempet); font-size:12px; font-family:inherit; }
.graf .rutenett { stroke:var(--linje); stroke-width:1; }
.graf .linje { fill:none; stroke:var(--graf); stroke-width:2; stroke-linejoin:round;
  stroke-linecap:round; }
.graf .flate { fill:var(--graf); fill-opacity:.15; stroke:none; }
.graf .punkt, .graf .stolpe { fill:var(--graf); }
.graf .stolpe.idag { fill-opacity:.35; stroke:var(--graf); stroke-width:1.5; stroke-dasharray:3 2; }
"""


def _prisforklaring(est: dict[str, Any]) -> str:
    """Hvilken pris anslaget bruker: husets forventede snittpris, eller forrige måneds snittpris."""
    if est.get("pris") is None:
        return ""
    pris = f"{fmt_tall(est['pris'], 4)} kr/kWh"
    if est.get("pris_kilde") == "husets_prognose":
        tekst = (
            f"Prisen i anslaget er husets forventede snittpris for måneden, {pris} "
            "(husets forventede kostnad delt på forventet forbruk)."
        )
    else:
        tekst = f"Prisen i anslaget er forrige måneds snittpris, {pris}."
    return f'\n  <p class="liten">{tekst}</p>'


def _hittil(ctx: dict[str, Any]) -> str:
    h = ctx.get("hittil")
    if h and h.get("kwh") is not None:
        kwh = f"{fmt_kwh(h['kwh'])} kWh"
    else:
        kwh = "–"
    snitt = f"{fmt_tall(h['snitt'], 4)} kr/kWh" if h and h.get("snitt") is not None else "–"
    kr = f"{fmt_tall(h['kr'], 2)} kr" if h and h.get("kr") is not None else "–"
    lader = ""
    if h and h.get("lader_kwh"):
        lader_kr = f" / {fmt_tall(h['lader_kr'], 2)} kr" if h.get("lader_kr") is not None else ""
        lader = (
            f'<p class="liten">Herav elbil-lader: <strong>{fmt_kwh(h["lader_kwh"])} kWh'
            f"{lader_kr}</strong></p>"
        )
    merke = ""
    forelopig = ""
    if h and h.get("forelopig"):
        merke = ' <span class="merke ubetalt">Foreløpig pris</span>'
        forelopig = (
            '<p class="liten">Prisen er foreløpig. Den er regnet ut med gjeldende satser mens '
            "tallene fra strømleverandøren kontrolleres. Oppgjøret lages først når de stemmer.</p>"
        )
    est = ctx.get("estimat")
    if est:
        estimat = (
            f"<p>Anslått for hele måneden: <strong>ca. {fmt_tall(est['kwh'], 0)} kWh / "
            f"ca. {fmt_tall(est['kr'], 0)} kr</strong></p>"
        )
        estimat += _prisforklaring(est)
    else:
        estimat = ""
    return f"""
<section class="kort">
  <h2>Denne måneden – hittil{merke}</h2>
  <div class="tre">
    <div><div class="tall">{kwh}</div><div class="tekst">Forbruk</div></div>
    <div><div class="tall">{snitt}</div><div class="tekst">Snittpris hittil</div></div>
    <div><div class="tall">{kr}</div><div class="tekst">Kostnad hittil</div></div>
  </div>
  {lader}{forelopig}
  <p class="liten">Snittpris og kostnad er høyere tidlig i måneden fordi de faste leddene
  fordeles på få kWh. Utover måneden synker snittprisen.</p>
  {estimat}
  <p class="liten">Oppdatert {_tidspunkt(ctx["oppdatert"])}</p>
</section>"""


def _klokkeslett(tid: datetime, naa: datetime) -> str:
    """«kl. 14:32», med dato foran hvis målingen ikke er fra i dag."""
    lokal = tid.astimezone(naa.tzinfo)
    klokke = f"kl. {lokal:%H:%M}"
    return klokke if lokal.date() == naa.date() else f"{lokal:%d.%m.%Y} {klokke}"


def _brukes_na(ctx: dict[str, Any]) -> str:
    """Effekten akkurat nå: leiligheten pluss elbil-laderen. Vises bare når nøkkelen finnes."""
    if "bruk_na" not in ctx:
        return ""
    b = ctx["bruk_na"]
    if b is None:
        return """
<section class="kort">
  <h2>Brukes nå</h2>
  <p>Ingen måling akkurat nå</p>
</section>"""
    merknader = []
    if b.get("lader_watt") is not None and round(b["lader_watt"]) > 0:
        merknader.append(
            f'<p class="liten">Herav elbil-lader: <strong>{fmt_effekt(b["lader_watt"])}</strong></p>'
        )
    if b.get("uten_lader"):
        merknader.append(
            '<p class="liten">Elbil-laderen gir ingen måling akkurat nå, '
            "så tallet kan være for lavt.</p>"
        )
    if b.get("uten_maaler"):
        merknader.append(
            '<p class="liten">Leilighetens måler gir ingen måling akkurat nå. '
            "Tallet viser bare elbil-laderen.</p>"
        )
    malt = _klokkeslett(b["tid"], ctx["oppdatert"])
    ekstra = "".join(f"\n  {m}" for m in merknader)
    return f"""
<section class="kort">
  <h2>Brukes nå</h2>
  <div class="stor">{fmt_effekt(b["watt"])}</div>
  <p class="liten">Målt {malt}. Siden oppdaterer seg selv hvert minutt.</p>{ekstra}
</section>"""


IKKE_TILGJENGELIG = "Grafen er ikke tilgjengelig akkurat nå."


def _mangler(antall: int, entall: str, flertall: str) -> str:
    if antall == 0:
        return ""
    return f"{antall} {entall if antall == 1 else flertall} mangler måledata."


def _graf_kort(
    overskrift: str,
    svg: str | None,
    sammendrag_tekst: str,
    tom_tekst: str,
    har_lader: bool,
    forklaring: str = "",
) -> str:
    """Et kort med overskrift, tegning og tekstsammendrag. Uten tegning står tom_tekst i stedet."""
    if svg is None:
        innhold = f"<p>{tom_tekst}</p>"
    else:
        lader = '\n  <p class="liten">Elbil-laderen er ikke med i grafen.</p>' if har_lader else ""
        innhold = f'{svg}\n  <p class="liten">{_e(sammendrag_tekst)}</p>{lader}'
    ekstra = f'\n  <p class="liten">{forklaring}</p>' if forklaring else ""
    return f"""
<section class="kort">
  <h2>{overskrift}</h2>{ekstra}
  {innhold}
</section>"""


def _effekt_tekst(punkter: list[EffektPunkt]) -> str:
    gyldige = [p for p in punkter if p.kw is not None]
    if not gyldige:
        return ""
    topp = max(gyldige, key=lambda p: p.kw)
    snitt = sum(p.kw for p in gyldige) / len(gyldige)
    tekst = (
        f"Høyest {fmt_tall(topp.kw, 2)} kW kl. {topp.start:%H:%M}. "
        f"Gjennomsnitt {fmt_tall(snitt, 2)} kW."
    )
    mangler = _mangler(len(punkter) - len(gyldige), "time", "timer")
    return f"{tekst} {mangler}".strip()


def _graf_effekt(ctx: dict[str, Any]) -> str:
    g = ctx.get("grafer")
    if not g:
        return ""
    punkter = g.get("effekt")
    tekst = _effekt_tekst(punkter) if punkter is not None else ""
    svg = (
        effekt_svg(punkter, "Effekt siste 24 timer, kW", tekst)
        if punkter is not None and tekst
        else None
    )
    tom = IKKE_TILGJENGELIG if punkter is None else "Ingen måledata for de siste 24 timene."
    return _graf_kort(
        "Effekt siste 24 timer",
        svg,
        tekst,
        tom,
        bool(g.get("har_lader")),
        forklaring="Gjennomsnitt per hele time.",
    )


def _dager_tekst(serie: DagsSerie) -> str:
    maaned = MAANEDER[serie.maaned.month - 1]
    i_dag = serie.dager[serie.i_dag - 1] if len(serie.dager) >= serie.i_dag else None
    ferdige = [d for d in serie.dager[: serie.i_dag - 1] if d.kwh is not None]
    deler = []
    if i_dag is not None and i_dag.kwh is not None:
        deler.append(f"I dag hittil: {fmt_kwh(i_dag.kwh)} kWh.")
    if ferdige:
        topp = max(ferdige, key=lambda d: d.kwh)
        snitt = sum(d.kwh for d in ferdige) / len(ferdige)
        deler.append(f"Største dag: {fmt_kwh(topp.kwh)} kWh ({topp.dag.day}. {maaned}).")
        deler.append(f"Gjennomsnitt: {fmt_kwh(snitt)} kWh per dag.")
    deler.append(_mangler(sum(1 for d in serie.dager if d.kwh is None), "dag", "dager"))
    return " ".join(d for d in deler if d)


def _graf_dager(ctx: dict[str, Any]) -> str:
    g = ctx.get("grafer")
    if not g:
        return ""
    serie = g.get("dager")
    maaned = MAANEDER[ctx["oppdatert"].month - 1]
    tekst = _dager_tekst(serie) if serie is not None else ""
    svg = dager_svg(serie, f"Forbruk per dag i {maaned}, kWh", tekst) if serie else None
    tom = IKKE_TILGJENGELIG if serie is None else "Ingen måledata for denne måneden."
    return _graf_kort(f"Forbruk per dag i {maaned}", svg, tekst, tom, bool(g.get("har_lader")))


def _maaned_tekst(serie: DagsSerie) -> str:
    maaned = MAANEDER[serie.maaned.month - 1]
    i_dag = serie.dager[serie.i_dag - 1] if len(serie.dager) >= serie.i_dag else None
    deler = []
    if i_dag is not None and i_dag.akk is not None:
        deler.append(f"Hittil i {maaned}: {fmt_kwh(i_dag.akk)} kWh.")
    deler.append("Kurven viser summen fra den 1. til nå. Resten av måneden er ikke anslått.")
    deler.append(_mangler(sum(1 for d in serie.dager if d.akk is None), "dag", "dager"))
    return " ".join(d for d in deler if d)


def _graf_maaned(ctx: dict[str, Any]) -> str:
    g = ctx.get("grafer")
    if not g:
        return ""
    serie = g.get("dager")
    maaned = MAANEDER[ctx["oppdatert"].month - 1]
    tekst = _maaned_tekst(serie) if serie is not None else ""
    svg = maaned_svg(serie, f"Samlet forbruk i {maaned}, kWh", tekst) if serie else None
    tom = IKKE_TILGJENGELIG if serie is None else "Ingen måledata for denne måneden."
    return _graf_kort(f"Samlet forbruk i {maaned}", svg, tekst, tom, bool(g.get("har_lader")))


def _historikk(synlige: list[dict[str, Any]], ubetalt_sum: float, pdf_base: str | None) -> str:
    if not synlige:
        return """
<section class="kort">
  <h2>Historikk</h2>
  <p>Ingen oppgjør ennå.</p>
</section>"""

    def periodecelle(p: dict[str, Any]) -> str:
        tekst = _e(periode_tekst(p))
        if not pdf_base:
            return tekst
        href = _e(f"{pdf_base}/{fakturanavn(p['id'])}")
        # lenken ligger under periodenavnet, så den alltid er synlig, også på smale skjermer
        return (
            f'{tekst}<br><a class="knapp" href="{href}" '
            f'aria-label="Last ned fakturagrunnlag for {_e(maaned_tekst(p["id"]))} som PDF">'
            "Last ned PDF</a>"
        )

    def ladercelle(p: dict[str, Any]) -> str:
        if not har_lader(p):
            return ""
        # kan brytes foran tallet, ellers blir kolonnen bredere enn skjermen på en telefon
        return (
            '<br><span class="liten">+ elbil-lader '
            f'<span class="nb">{fmt_kwh(p["lader_kwh"])} kWh</span></span>'
        )

    rader = "\n".join(
        f"""      <tr>
        <td>{periodecelle(p)}</td>
        <td><span class="nb">{fmt_kwh(p["leilighet_kwh"])} kWh</span><br><span class="liten">× {fmt_tall(p["snitt"], 4)} kr/kWh</span>{ladercelle(p)}</td>
        <td>{fmt_tall(p["belop"], 2)}</td>
        <td><span class="nb">{_status_tekst(p["status"])}</span><br><span class="liten">forfall {fmt_dato(p["forfall"])}</span></td>
      </tr>"""
        for p in synlige
    )
    regnskap = ""
    if pdf_base:
        href = _e(f"{pdf_base}/{REGNSKAPSNAVN}")
        regnskap = (
            f'\n  <p><a class="knapp stor" href="{href}">Last ned hele regnskapet (PDF)</a></p>'
        )
    return f"""
<section class="kort">
  <h2>Historikk</h2>
  <div class="rull">
  <table>
    <thead><tr><th>Periode</th><th>Forbruk og pris</th><th>Beløp (kr)</th><th>Status</th></tr></thead>
    <tbody>
{rader}
    </tbody>
    <tfoot><tr><td colspan="2">Totalt utestående</td><td>{fmt_tall(ubetalt_sum, 2)}</td><td></td></tr></tfoot>
  </table>
  </div>{regnskap}
</section>"""


def _utregning(siste: dict[str, Any] | None) -> str:
    hus = ""
    lader = ""
    if siste and har_lader(siste):
        lader = (
            "\n  <p>Elbil-laderen har sin egen teller. Forbruket regnes på samme måte og med "
            "samme snittpris, og vises som egen linje på fakturagrunnlaget.</p>"
        )
    if siste:
        hus = f"""
  <p>Husets tall for <strong>{_e(maaned_tekst(siste["id"]))}</strong>:</p>
  <dl>
    <dt>Husets forbruk</dt><dd>{fmt_tall(siste["hus_kwh"], 2)} kWh</dd>
    <dt>Kraft</dt><dd>{fmt_tall(siste["kraft"], 2)} kr</dd>
    <dt>Nettleie</dt><dd>{fmt_tall(siste["nettleie"], 2)} kr</dd>
    <dt>Norgespris (fratrekk)</dt><dd>{fmt_tall(siste["norgespris"], 2)} kr</dd>
    <dt>Sum</dt><dd>{fmt_tall(siste["sum"], 2)} kr</dd>
    <dt>Snittpris</dt><dd>{fmt_tall(siste["snitt"], 4)} kr/kWh</dd>
  </dl>"""
    return f"""
<section class="kort">
<details>
  <summary>Slik er beløpet regnet ut</summary>
  <p>Beløpet er ditt målte strømforbruk (kWh) multiplisert med husets faktiske snittpris
  for samme kalendermåned.</p>
  <p>Husets snittpris er kraft pluss nettleie minus Norgespris, delt på husets samlede kWh.
  Alle ledd er med, inkludert mva og faste ledd.</p>{lader}{hus}
</details>
</section>"""


def _kontakt(ul: dict[str, Any]) -> str:
    """Valgfri kontaktlinje: «Spørsmål: <utleier>, <telefon>», med ringbar lenke hvis det er siffer."""
    telefon = str(ul.get("telefon") or "").strip()
    if not telefon:
        return ""
    siffer = "".join(t for t in telefon if t in "0123456789")
    visning = _e(telefon)
    if siffer:
        pluss = "+" if telefon.startswith("+") else ""
        visning = f'<a href="tel:{pluss}{siffer}">{visning}</a>'
    return f'<p class="liten">Spørsmål: {_e(ul["navn"])}, {visning}</p>\n'


def render_side(ctx: dict[str, Any]) -> str:
    """Bygger hele HTML-siden fra kontekst-dicten (se tests/data.py for formen)."""
    lt = ctx["leietaker"]
    ul = ctx["utleier"]
    synlige = sorted(
        (p for p in ctx["perioder"] if p["status"] != STATUS_VENTER),
        key=lambda p: p["id"],
        reverse=True,
    )
    ubetalt = utestaaende(synlige)
    merke = (
        '<span class="merke ubetalt">Ikke betalt</span>'
        if ubetalt > 0
        else '<span class="merke ok">Betalt</span>'
    )
    siste = synlige[0] if synlige else None
    merking = f"Strøm – {maaned_tekst(siste['id'])}" if siste else "Strøm"
    innflyttet = fmt_dato(lt["innflyttet"]) if lt.get("innflyttet") else "–"

    return f"""<!doctype html>
<html lang="nb">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta http-equiv="refresh" content="60">
<title>Strømregnskap · {_e(lt["adresse"])}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>Strømregnskap · leietaker</h1>
<p class="sub">{_e(lt["adresse"])}<br>
Leietaker: {_e(lt["navn"])} · Utleier: {_e(ul["navn"])}<br>
Leieforhold fra {innflyttet}</p>

<section class="kort">
  <h2>Utestående nå {merke}</h2>
  <div class="stor">{fmt_tall(ubetalt, 2)} kr</div>
</section>

<section class="kort">
  <h2>Betaling</h2>
  <dl>
    <dt>Kontonummer</dt><dd>{_e(ul["kontonummer"])}</dd>
    <dt>Til</dt><dd>{_e(ul["navn"])}</dd>
    <dt>Merking</dt><dd>{_e(merking)}</dd>
    <dt>Frist</dt><dd>Den {_e(ctx["forfallsdag"])}. hver måned</dd>
  </dl>
</section>{_brukes_na(ctx)}{_graf_effekt(ctx)}
{_hittil(ctx)}{_graf_dager(ctx)}{_graf_maaned(ctx)}
{_historikk(synlige, ubetalt, ctx.get("pdf_base"))}
{_utregning(siste)}
{_kontakt(ul)}<p class="liten">Generert av Home Assistant {_tidspunkt(ctx["oppdatert"])}</p>
</main>
</body>
</html>
"""
