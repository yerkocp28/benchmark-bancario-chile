"""Piezas de HTML: indicadores con percentil, tablas frente a pares y listas de diagnóstico.

Las tablas se arman a mano, sin el Styler de pandas, para controlar el formato
chileno y el color. El color nunca va solo: el percentil también se escribe.
"""

from __future__ import annotations

from html import escape

import numpy as np
import pandas as pd

from benchmark.formato import diferencia, num, vacio, valor
from benchmark.indicadores import POR_CLAVE


def clase_percentil(p) -> str:
    if vacio(p):
        return "neutro"
    return "bueno" if p >= 75 else "malo" if p <= 25 else "medio"


def insignia(p, mejor) -> str:
    """Insignia con el percentil: verde-azulado si es alto, roja si es bajo. Sin sentido de mejor, en gris."""
    if vacio(p):
        return '<span class="bk-insignia neutro">sin dato</span>'
    if mejor is None:
        return f'<span class="bk-insignia neutro">percentil {num(p, 0)}</span>'
    return f'<span class="bk-insignia {clase_percentil(p)}">percentil {num(p, 0)}</span>'


def barra_percentil(p, mejor) -> str:
    """Barra horizontal de 0 a 100 con una marca en el percentil del banco y la mediana al centro."""
    if vacio(p):
        return '<div class="bk-pbarra vacia"></div>'
    clase = "neutro" if mejor is None else clase_percentil(p)
    return (f'<div class="bk-pbarra" role="img" aria-label="percentil {num(p, 0)}">'
            f'<span class="bk-pbarra-mediana"></span><span class="bk-pbarra-marca {clase}" style="left:{p:.1f}%"></span></div>')


def tabla_pares(resumen: pd.DataFrame, nombre_banco: str, dimensiones: list[str] | None = None) -> str:
    """Tabla del banco frente a sus pares: valor, mediana y rango intercuartil de los pares, sistema y percentil."""
    filas = []
    actual = None
    for clave, fila in resumen.iterrows():
        if dimensiones and fila["dimension"] not in dimensiones:
            continue
        ind = POR_CLAVE[clave]
        if fila["dimension"] != actual:
            actual = fila["dimension"]
            filas.append(f"<tr class='bk-grupo'><td colspan='6'>{escape(actual)}</td></tr>")
        d = ind.decimales
        rango = ("–" if vacio(fila["p25"]) else
                 f"{valor(fila['p25'], ind.unidad, d)} a {valor(fila['p75'], ind.unidad, d)}")
        dif = fila["banco"] - fila["mediana"] if not (vacio(fila["banco"]) or vacio(fila["mediana"])) else np.nan
        filas.append(
            f"<tr><td><span class='bk-ind'>{escape(ind.nombre)}</span></td>"
            f"<td class='num fuerte'>{valor(fila['banco'], ind.unidad, d)}</td>"
            f"<td class='num'>{valor(fila['mediana'], ind.unidad, d)}<div class='bk-tenue'>{diferencia(dif, ind.unidad, d)}</div></td>"
            f"<td class='num bk-tenue'>{rango}</td>"
            f"<td class='num'>{valor(fila['sistema'], ind.unidad, d)}</td>"
            f"<td>{barra_percentil(fila['percentil'], ind.mejor)}<div class='bk-tenue'>{insignia_texto(fila['percentil'], ind.mejor)}</div></td></tr>")
    cabecera = (f"<thead><tr><th>Indicador</th><th class='num'>{escape(nombre_banco)}</th>"
                "<th class='num'>Mediana de los pares</th><th class='num'>Rango de los pares (p25 a p75)</th>"
                "<th class='num'>Sistema</th><th>Posición entre los pares</th></tr></thead>")
    return f"<div class='bk-tabla-marco'><table class='bk-tabla'>{cabecera}<tbody>{''.join(filas)}</tbody></table></div>"


def insignia_texto(p, mejor) -> str:
    if vacio(p):
        return "sin dato"
    if mejor is None:
        return f"percentil {num(p, 0)}, de menor a mayor"
    return f"percentil {num(p, 0)} de 100"


def lista_diagnostico(elementos: list[tuple], tipo: str) -> str:
    if not elementos:
        texto = ("Ningún indicador en el cuartil superior de los pares." if tipo == "fortalezas"
                 else "Ningún indicador en el cuartil inferior de los pares.")
        return f"<p class='bk-tenue'>{texto}</p>"
    items = "".join(f"<li><span class='bk-diag-nombre'>{escape(n)}</span> {insignia(p, 'alto')}"
                    f"<div class='bk-tenue'>{escape(t)}</div></li>" for n, t, p in elementos)
    return f"<ul class='bk-diagnostico {tipo}'>{items}</ul>"


def lectura(frases: list[tuple[str, str]]) -> str:
    elementos = "".join(f"<li><div><span class='bk-tema'>{escape(tema)}</span>{escape(texto)}</div></li>"
                        for tema, texto in frases)
    return f"<ul class='bk-lectura'>{elementos}</ul>"


def tabla_simple(tabla: pd.DataFrame, formatos: dict | None = None, resaltar: str | None = None) -> str:
    """Tabla genérica con formato por columna; ``resaltar`` marca la fila de un índice."""
    formatos = formatos or {}
    cabecera = "".join(f"<th class='{'num' if c in formatos else ''}'>{escape(str(c))}</th>" for c in tabla.columns)
    filas = []
    for indice, fila in tabla.iterrows():
        celdas = "".join(f"<td class='{'num' if c in formatos else ''}'>{formatos[c](fila[c]) if c in formatos else escape(str(fila[c]))}</td>"
                         for c in tabla.columns)
        clase = " class='resaltada'" if resaltar is not None and indice == resaltar else ""
        filas.append(f"<tr{clase}><td>{escape(str(indice))}</td>{celdas}</tr>")
    return (f"<div class='bk-tabla-marco'><table class='bk-tabla'><thead><tr><th></th>{cabecera}</tr></thead>"
            f"<tbody>{''.join(filas)}</tbody></table></div>")
