"""Norsk tallformat for siden, grafene og e-postene. Ren funksjon, ingen HA-avhengigheter."""

from __future__ import annotations

from .calc import avrund

NBSP = " "


def fmt_tall(verdi: float | int, desimaler: int = 2) -> str:
    """Norsk tallformat: mellomrom som tusenskille, komma som desimal."""
    v = avrund(verdi, desimaler)
    tekst = f"{abs(v):,.{desimaler}f}".replace(",", NBSP).replace(".", ",")
    return f"-{tekst}" if v < 0 else tekst


def fmt_kwh(verdi: float | int) -> str:
    """kWh med én desimal (halvt opp). Tilstrekkelig, og lett å kontrollere for hånd."""
    return fmt_tall(verdi, 1)


def fmt_effekt(watt: float | int) -> str:
    """Watt under 1 kW, ellers kilowatt med to desimaler. Rundes først, så «1 000 W» aldri vises."""
    hele = round(watt)
    if abs(hele) < 1000:
        return f"{fmt_tall(hele, 0)} W"
    return f"{fmt_tall(watt / 1000, 2)} kW"
