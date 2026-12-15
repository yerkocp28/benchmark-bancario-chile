"""Formato de números, montos y fechas en español de Chile."""

from __future__ import annotations

import numpy as np
import pandas as pd

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MENOS = "−"


def vacio(x) -> bool:
    return x is None or (isinstance(x, (float, np.floating, int, np.integer)) and not np.isfinite(float(x)))


def num(x, decimales: int = 1) -> str:
    """Número con punto de miles y coma decimal; el signo menos es tipográfico."""
    if vacio(x):
        return "–"
    texto = f"{float(x):,.{decimales}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    if texto.startswith("-"):
        cuerpo = texto[1:]
        return cuerpo if set(cuerpo) <= set("0,.") else MENOS + cuerpo
    return texto


def con_signo(x, decimales: int = 1, sufijo: str = "") -> str:
    """Número con signo explícito; el cero redondeado va sin signo."""
    if vacio(x):
        return "–"
    redondeado = round(float(x), decimales)
    signo = "+" if redondeado > 0 else MENOS if redondeado < 0 else ""
    return f"{signo}{num(abs(redondeado), decimales)}{sufijo}"


def pct(x, decimales: int = 1) -> str:
    return "–" if vacio(x) else f"{num(x, decimales)}%"


def monto(millones, decimales: int = 1) -> str:
    """Monto en millones de pesos como texto legible: billones (10¹²) o miles de millones de pesos."""
    if vacio(millones):
        return "–"
    x = float(millones)
    if abs(x) >= 1_000_000:
        return f"${num(x / 1_000_000, decimales)} billones"
    if abs(x) >= 1_000:
        return f"${num(x / 1_000, 0)} mil millones"
    return f"${num(x, 0)} millones"


def valor(x, unidad: str, decimales: int = 1) -> str:
    """Valor de un indicador según su unidad: %, veces o millones de pesos."""
    if unidad == "%":
        return pct(x, decimales)
    if unidad == "veces":
        return "–" if vacio(x) else f"{num(x, decimales)} veces"
    return monto(x)


def diferencia(x, unidad: str, decimales: int = 1) -> str:
    """Diferencia entre dos valores de un indicador: puntos porcentuales o veces."""
    if unidad == "%":
        return con_signo(x, decimales, " pp")
    if unidad == "veces":
        return con_signo(x, decimales, " veces")
    return con_signo(x / 1_000, 0, " mil millones") if not vacio(x) else "–"


def mes(fecha) -> str:
    """Mes como «septiembre de 2026»."""
    f = pd.Timestamp(fecha)
    return f"{MESES[f.month - 1]} de {f.year}"


def mes_corto(fecha) -> str:
    f = pd.Timestamp(fecha)
    return f"{MESES_CORTOS[f.month - 1]} {f.year}"
