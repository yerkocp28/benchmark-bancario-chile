"""Descarga los datos por banco y arma el panel mensual que lee la aplicación.

Uso:

    python -m benchmark.actualizar              # actualiza los últimos meses
    python -m benchmark.actualizar --completo   # descarga todo desde 2008 (Banco Central) y 2021 (CMF)

Las claves se leen desde variables de entorno o desde un archivo .env en la raíz:
BCCH_TOKEN para el Banco Central y CMF_API_KEY para la CMF. La aplicación nunca
descarga datos: solo lee ``datos/panel.csv.gz``, así que no necesita claves.

La API de la CMF permite 100 consultas al día y cada una cubre hasta doce meses.
La actualización normal pide solo los últimos doce meses de cada cuadro.
"""

from __future__ import annotations

import argparse
import json
import warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from benchmark import fuentes

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "datos"
PANEL = CARPETA / "panel.csv.gz"
METADATOS = CARPETA / "actualizacion.json"
INICIO_BDE = date(2008, 1, 1)
INICIO_CMF = date(2021, 11, 1)


# --- Descarga ---------------------------------------------------------------------------


def _combinar(anterior: pd.DataFrame | None, nuevo: pd.DataFrame) -> pd.DataFrame:
    """Une una tabla guardada con datos nuevos: los datos nuevos reemplazan a los anteriores en las mismas fechas."""
    if anterior is None or anterior.empty:
        return nuevo.sort_index()
    return nuevo.combine_first(anterior).sort_index()


def descargar_bde(inicio: date, fin: date, completo: bool = False) -> None:
    """Descarga cada partida para todos los bancos y el sistema, y la guarda en ``datos/bde/<partida>.csv``."""
    from dsaplicado import bcch

    carpeta = CARPETA / "bde"
    carpeta.mkdir(parents=True, exist_ok=True)
    cliente = bcch.ClienteBCCh(token=bcch.leer_token(RAIZ), pausa=0.4)
    entidades = [b.codigo for b in fuentes.BANCOS if b.vigente or completo] + [fuentes.SISTEMA]
    for partida in fuentes.PARTIDAS:
        ruta = carpeta / f"{partida.codigo}.csv"
        anterior = pd.read_csv(ruta, index_col="fecha", parse_dates=True) if ruta.exists() else None
        columnas = {}
        for entidad in entidades:
            if anterior is not None and not completo and entidad not in anterior.columns:
                continue
            try:
                serie = cliente.serie(f"F022.{partida.codigo}.STO.Z.{entidad}.CLP.M", inicio, fin)
            except bcch.ErrorBCCh as error:
                warnings.warn(f"Se omite {partida.codigo} de {entidad}: {error}", stacklevel=2)
                continue
            if len(serie):
                columnas[entidad] = serie
        nuevo = pd.DataFrame(columnas)
        nuevo.index.name = "fecha"
        _combinar(anterior, nuevo).to_csv(ruta)
    apoyo = {nombre: cliente.serie(codigo, inicio, fin) for codigo, nombre in fuentes.APOYO.items()}
    ruta = carpeta / "apoyo.csv"
    anterior = pd.read_csv(ruta, index_col="fecha", parse_dates=True) if ruta.exists() else None
    _combinar(anterior, pd.DataFrame(apoyo).rename_axis("fecha")).to_csv(ruta)


def _tramos_anuales(inicio: date, fin: date) -> list[tuple[date, date]]:
    """Años calendario entre dos fechas: cada tramo es una consulta a la API de la CMF."""
    return [(max(inicio, date(a, 1, 1)), min(fin, date(a, 12, 31))) for a in range(inicio.year, fin.year + 1)]


def descargar_cmf(inicio: date, fin: date, reintentos: int = 3, espera: float = 60.0,
                  cuadros: dict[str, str] | None = None) -> list[str]:
    """Descarga los cuadros de la CMF por año calendario y guarda cada tramo apenas llega.

    Un año que ya está completo en ``datos/cmf/<nombre>.csv`` no se vuelve a pedir,
    salvo el último, que puede tener meses nuevos. Si la API falla (responde con error
    500 cuando está caída), espera y reintenta; si sigue fallando, pasa al siguiente
    tramo sin perder lo ya guardado. Devuelve los tramos que no se pudieron descargar.
    """
    import time

    from dsaplicado import cmf

    carpeta = CARPETA / "cmf"
    carpeta.mkdir(parents=True, exist_ok=True)
    cliente = cmf.ClienteCMF(clave=cmf.leer_clave(RAIZ))
    pendientes = []
    for nombre, tag in (cuadros or {**fuentes.CUADROS_CMF, **fuentes.CUADROS_LIQUIDEZ}).items():
        ruta = carpeta / f"{nombre}.csv"
        for desde, hasta in _tramos_anuales(inicio, fin):
            guardado = pd.read_csv(ruta, parse_dates=["fecha"]) if ruta.exists() else pd.DataFrame(columns=["fecha"])
            meses = guardado.loc[guardado["fecha"].dt.year == desde.year, "fecha"].dt.month.nunique() if len(guardado) else 0
            if hasta.year < fin.year and meses == 12:
                continue
            for intento in range(reintentos):
                try:
                    nuevo = cliente.cuadro(tag, desde, hasta)
                    break
                except (cmf.ErrorCMF, OSError) as error:  # OSError incluye las conexiones cortadas por el servidor
                    if "404" in str(error) or "no existe" in str(error):
                        nuevo = pd.DataFrame()
                        break
                    if intento == reintentos - 1:
                        pendientes.append(f"{nombre} {desde.year}")
                        nuevo = None
                    else:
                        time.sleep(espera * (intento + 1))
            if nuevo is None or nuevo.empty:
                continue
            combinado = pd.concat([guardado, nuevo]) if len(guardado) else nuevo
            combinado = combinado.drop_duplicates(["fecha", "codigo_serie"], keep="last")
            combinado.sort_values(["codigo_serie", "fecha"]).to_csv(ruta, index=False)
    if pendientes:
        warnings.warn("Tramos sin descargar de la CMF: " + ", ".join(pendientes), stacklevel=2)
    return pendientes


# --- Panel ------------------------------------------------------------------------------


def _fin_de_mes(serie: pd.Series) -> pd.Series:
    """Último dato de cada mes, fechado el primer día del mes como las series mensuales."""
    mensual = serie.dropna().resample("MS").last()
    return mensual


def leer_apoyo() -> pd.DataFrame:
    tabla = pd.read_csv(CARPETA / "bde" / "apoyo.csv", index_col="fecha", parse_dates=True)
    return pd.DataFrame({c: _fin_de_mes(tabla[c]) for c in tabla.columns})


def panel_bde() -> pd.DataFrame:
    """Partidas del Banco Central en millones de pesos, en formato largo: fecha, banco, variable, valor."""
    apoyo = leer_apoyo()
    partes = []
    for partida in fuentes.PARTIDAS:
        ruta = CARPETA / "bde" / f"{partida.codigo}.csv"
        if not ruta.exists():
            continue
        tabla = pd.read_csv(ruta, index_col="fecha", parse_dates=True)
        if partida.unidad == "MMUS$":
            tabla = tabla.mul(apoyo["dolar"].reindex(tabla.index), axis=0)
        else:
            tabla = tabla * fuentes.FACTOR_A_MM[partida.unidad]
        # El sistema es la suma de los bancos: así es consistente en todas las partidas. El código del sistema
        # de la BDE coincide con esa suma en las partidas de la CMF, salvo en colocaciones, que es otra serie.
        bancos = [c for c in tabla.columns if c != fuentes.SISTEMA]
        tabla[fuentes.SISTEMA] = tabla[bancos].sum(axis=1, min_count=1)
        larga = tabla.rename_axis("banco", axis=1).stack().rename("valor").reset_index()
        larga["variable"] = partida.codigo
        partes.append(larga)
    return pd.concat(partes, ignore_index=True)


def panel_cmf() -> pd.DataFrame:
    """Indicadores por banco de la CMF, en porcentaje, con el código de banco del Banco Central."""
    from dsaplicado.cmf import codigo_institucion

    por_best = {b.best: b.codigo for b in fuentes.BANCOS if b.best}
    por_best["SISTBANC"] = fuentes.SISTEMA
    partes = []
    for nombre in fuentes.CUADROS_CMF:
        ruta = CARPETA / "cmf" / f"{nombre}.csv"
        if not ruta.exists():
            continue
        tabla = pd.read_csv(ruta, parse_dates=["fecha"])
        tabla["banco"] = [por_best.get(codigo_institucion(c) or "", None) for c in tabla["codigo_serie"]]
        tabla = tabla.dropna(subset=["banco"])
        tabla["variable"] = nombre
        partes.append(tabla[["fecha", "banco", "variable", "valor"]])
    for nombre in fuentes.CUADROS_LIQUIDEZ:
        ruta = CARPETA / "cmf" / f"{nombre}.csv"
        if not ruta.exists():
            continue
        tabla = pd.read_csv(ruta, parse_dates=["fecha"])
        estadistico = tabla["codigo_serie"].str.extract(r"_(PP|P25|P50|P75)_STO")[0].str.lower()
        tabla["variable"] = nombre + "_" + estadistico
        tabla["banco"] = fuentes.SISTEMA
        partes.append(tabla.dropna(subset=["variable"])[["fecha", "banco", "variable", "valor"]])
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=["fecha", "banco", "variable", "valor"])


def armar_panel() -> pd.DataFrame:
    apoyo = leer_apoyo().rename_axis("fecha").reset_index().melt("fecha", var_name="variable", value_name="valor")
    apoyo["banco"] = fuentes.SISTEMA
    panel = pd.concat([panel_bde(), panel_cmf(), apoyo], ignore_index=True).dropna(subset=["valor"])
    panel = panel[panel["fecha"] >= pd.Timestamp(INICIO_BDE)]
    return panel.sort_values(["variable", "banco", "fecha"]).reset_index(drop=True)[["fecha", "banco", "variable", "valor"]]


def guardar(panel: pd.DataFrame) -> None:
    panel.to_csv(PANEL, index=False, float_format="%.6g", date_format="%Y-%m-%d", compression="gzip")
    bde = panel[panel["variable"] == "TAC"]["fecha"].max()
    cmf = panel[panel["variable"] == "solvencia"]["fecha"].max()
    METADATOS.write_text(json.dumps({
        "actualizado": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "ultimo_mes_balance": f"{bde:%Y-%m}" if pd.notna(bde) else None,
        "ultimo_mes_cmf": f"{cmf:%Y-%m}" if pd.notna(cmf) else None,
        "filas": int(len(panel)),
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--completo", action="store_true", help="descarga toda la historia")
    parser.add_argument("--sin-cmf", action="store_true", help="no consulta la API de la CMF")
    args = parser.parse_args()
    hoy = date.today()
    if args.completo:
        descargar_bde(INICIO_BDE, hoy, completo=True)
    else:
        descargar_bde(hoy - timedelta(days=730), hoy)
    if not args.sin_cmf:
        descargar_cmf(INICIO_CMF if args.completo else hoy - timedelta(days=364), hoy)
    panel = armar_panel()
    guardar(panel)
    print(f"Panel: {len(panel):,} filas, {panel['banco'].nunique()} entidades, {panel['variable'].nunique()} variables.")


if __name__ == "__main__":
    main()
