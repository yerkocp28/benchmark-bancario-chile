"""Indicadores financieros por banco a partir del panel mensual.

Convenciones:

- Los resultados del Banco Central vienen acumulados en el año calendario. Se
  convierten a **flujos de 12 meses**: lo acumulado en el año, más lo del año
  anterior completo, menos lo acumulado hasta el mismo mes del año anterior.
- Los saldos de balance se promedian en los últimos 13 cierres de mes, para que
  un indicador como el ROE compare el resultado de 12 meses con el patrimonio
  promedio del mismo período.
- Los gastos y las pérdidas crediticias se expresan como montos positivos.
- Las razones van en porcentaje; las participaciones de mercado, también.

Cada indicador es una tabla con una fila por mes y una columna por banco, más la
columna ``Z`` del sistema bancario.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from benchmark import fuentes

SISTEMA = fuentes.SISTEMA


@dataclass(frozen=True)
class Indicador:
    clave: str
    nombre: str
    dimension: str
    unidad: str  # "%" o "MM$" o "veces"
    mejor: str | None  # "alto", "bajo" o None si no hay un sentido de mejor
    formula: str
    corto: str
    decimales: int = 1


DIMENSIONES = ["Tamaño y mercado", "Rentabilidad", "Eficiencia", "Riesgo de crédito", "Solvencia", "Fondeo y liquidez",
               "Modelo de negocio"]

INDICADORES = [
    # Tamaño y mercado
    Indicador("activos", "Activos", "Tamaño y mercado", "MM$", None, "Activos totales a fin de mes", "Tamaño del balance.", 0),
    Indicador("cuota_activos", "Participación en activos", "Tamaño y mercado", "%", None, "Activos / activos del sistema",
              "Peso del banco en el sistema."),
    Indicador("cuota_colocaciones", "Participación en colocaciones", "Tamaño y mercado", "%", None,
              "Colocaciones / colocaciones del sistema", "Peso del banco en el crédito."),
    Indicador("cuota_depositos", "Participación en depósitos", "Tamaño y mercado", "%", None,
              "Depósitos / depósitos del sistema", "Peso del banco en las captaciones."),
    Indicador("crecimiento_colocaciones", "Crecimiento real de colocaciones", "Tamaño y mercado", "%", "alto",
              "Variación en 12 meses de las colocaciones, descontada la variación de la UF",
              "Cuánto crece el crédito por sobre la inflación."),
    Indicador("crecimiento_activos", "Crecimiento real de activos", "Tamaño y mercado", "%", None,
              "Variación en 12 meses de los activos, descontada la variación de la UF", "Expansión del balance."),
    # Rentabilidad
    Indicador("roe", "ROE", "Rentabilidad", "%", "alto", "Resultado de 12 meses / patrimonio promedio",
              "Rentabilidad para los accionistas."),
    Indicador("roa", "ROA", "Rentabilidad", "%", "alto", "Resultado de 12 meses / activos promedio",
              "Rentabilidad de cada peso de activos.", 2),
    Indicador("margen", "Margen de intereses (NIM)", "Rentabilidad", "%", "alto",
              "Margen de intereses y reajustes de 12 meses / activos promedio",
              "Lo que gana el banco por prestar y captar, por peso de activos.", 2),
    Indicador("comisiones_ingresos", "Comisiones sobre ingresos", "Rentabilidad", "%", None,
              "Comisiones netas / ingresos operacionales", "Peso de los servicios en los ingresos."),
    Indicador("financiero_ingresos", "Resultado financiero sobre ingresos", "Rentabilidad", "%", None,
              "Resultado financiero neto / ingresos operacionales", "Peso de la tesorería en los ingresos."),
    # Eficiencia
    Indicador("eficiencia", "Eficiencia", "Eficiencia", "%", "bajo", "Gastos operacionales / ingresos operacionales",
              "Cuántos pesos de gasto cuesta generar 100 de ingreso: menor es mejor."),
    Indicador("gastos_activos", "Gastos sobre activos", "Eficiencia", "%", "bajo",
              "Gastos operacionales de 12 meses / activos promedio", "Costo de operar cada peso de balance.", 2),
    # Riesgo de crédito
    Indicador("costo_riesgo", "Costo de riesgo", "Riesgo de crédito", "%", "bajo",
              "Gasto por pérdidas crediticias de 12 meses / colocaciones promedio",
              "Pérdida crediticia del año como porcentaje del crédito.", 2),
    Indicador("riesgo_ingresos", "Pérdidas crediticias sobre ingresos", "Riesgo de crédito", "%", "bajo",
              "Gasto por pérdidas crediticias / ingresos operacionales", "Cuánto del ingreso se va en riesgo de crédito."),
    Indicador("mora90", "Morosidad de 90 días o más", "Riesgo de crédito", "%", "bajo",
              "Colocaciones con mora de 90 días o más / colocaciones (CMF)", "Cartera con atrasos graves.", 2),
    Indicador("deteriorada", "Cartera deteriorada", "Riesgo de crédito", "%", "bajo",
              "Cartera deteriorada / colocaciones a costo amortizado (CMF)", "Crédito con problemas de pago.", 2),
    Indicador("provisiones", "Provisiones sobre colocaciones", "Riesgo de crédito", "%", None,
              "Provisiones por riesgo de crédito / colocaciones a costo amortizado (CMF)",
              "Colchón contable para pérdidas esperadas.", 2),
    Indicador("cobertura", "Cobertura de la morosidad", "Riesgo de crédito", "veces", "alto",
              "Provisiones / cartera con mora de 90 días o más", "Cuántas veces las provisiones cubren la mora.", 2),
    # Solvencia
    Indicador("solvencia", "Patrimonio efectivo sobre APR", "Solvencia", "%", "alto",
              "Patrimonio efectivo / activos ponderados por riesgo (CMF)", "Índice de adecuación de capital."),
    Indicador("capital_basico", "Capital básico sobre APR", "Solvencia", "%", "alto",
              "Capital básico (CET1) / activos ponderados por riesgo (CMF)", "Capital de mejor calidad."),
    Indicador("patrimonio_activos", "Patrimonio sobre activos", "Solvencia", "%", "alto",
              "Patrimonio contable / activos", "Apalancamiento simple, sin ponderar por riesgo."),
    # Fondeo y liquidez
    Indicador("colocaciones_depositos", "Colocaciones sobre depósitos", "Fondeo y liquidez", "%", None,
              "Colocaciones / depósitos totales", "Sobre 100%, el crédito se financia también con otras fuentes."),
    Indicador("vista_depositos", "Depósitos a la vista", "Fondeo y liquidez", "%", None,
              "Depósitos a la vista / depósitos y captaciones", "Fondeo barato y estable, aunque exigible."),
    Indicador("bonos_pasivos", "Bonos sobre pasivos", "Fondeo y liquidez", "%", None,
              "Instrumentos de deuda emitidos / pasivos", "Fondeo de mercado de largo plazo."),
    Indicador("moneda_extranjera_depositos", "Captaciones en moneda extranjera", "Fondeo y liquidez", "%", None,
              "Captaciones en moneda extranjera / captaciones", "Exposición del fondeo al dólar."),
    Indicador("inversiones_activos", "Inversiones sobre activos", "Fondeo y liquidez", "%", None,
              "Instrumentos de deuda en cartera / activos", "Activos líquidos de renta fija."),
    # Modelo de negocio
    Indicador("colocaciones_activos", "Colocaciones sobre activos", "Modelo de negocio", "%", None,
              "Colocaciones / activos", "Cuánto del balance es crédito."),
    Indicador("mix_comercial", "Colocaciones comerciales", "Modelo de negocio", "%", None,
              "Colocaciones comerciales y de comercio exterior / colocaciones por tipo de deudor", "Crédito a empresas."),
    Indicador("mix_consumo", "Colocaciones de consumo", "Modelo de negocio", "%", None,
              "Colocaciones de consumo / colocaciones por tipo de deudor", "Crédito a personas, sin vivienda."),
    Indicador("mix_vivienda", "Colocaciones de vivienda", "Modelo de negocio", "%", None,
              "Colocaciones de vivienda / colocaciones por tipo de deudor", "Crédito hipotecario."),
]
POR_CLAVE = {i.clave: i for i in INDICADORES}


# --- Transformaciones -------------------------------------------------------------------


def tablas(panel: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Panel largo a un diccionario variable → tabla mensual (fecha × banco), con meses completos."""
    resultado = {}
    for variable, grupo in panel.groupby("variable"):
        tabla = grupo.pivot_table(index="fecha", columns="banco", values="valor", aggfunc="last")
        indice = pd.date_range(tabla.index.min(), tabla.index.max(), freq="MS")
        resultado[variable] = tabla.reindex(indice).rename_axis("fecha")
    return resultado


def flujo_12m(acumulado: pd.DataFrame) -> pd.DataFrame:
    """Flujo de 12 meses desde resultados acumulados en el año calendario.

    F₁₂(año a, mes m) = acumulado(a, m) + acumulado(a − 1, diciembre) − acumulado(a − 1, m).
    En diciembre es simplemente el acumulado del año.
    """
    indice = acumulado.index
    diciembre_anterior = pd.DatetimeIndex([pd.Timestamp(year=f.year - 1, month=12, day=1) for f in indice])
    anterior = acumulado.reindex(diciembre_anterior).set_axis(indice)
    hace_un_anio = acumulado.reindex(indice - pd.DateOffset(years=1)).set_axis(indice)
    flujo = acumulado + anterior - hace_un_anio
    diciembre = indice.month == 12
    flujo.loc[diciembre] = acumulado.loc[diciembre]
    return flujo


def promedio_12m(saldo: pd.DataFrame) -> pd.DataFrame:
    """Promedio de los últimos 13 cierres de mes (el saldo de hoy y el de hace un año incluidos)."""
    return saldo.rolling(13, min_periods=13).mean()


def _razon(numerador: pd.DataFrame, denominador: pd.DataFrame, escala: float = 100.0) -> pd.DataFrame:
    """Razón con el denominador positivo; se descarta cuando el denominador es cero o negativo."""
    denominador = denominador.where(denominador > 0)
    return escala * numerador / denominador


def variacion_real_12m(saldo: pd.DataFrame, uf: pd.Series) -> pd.DataFrame:
    """Variación porcentual en 12 meses descontada la variación de la UF.

    Se omite en el primer año de un banco (el primer mes suele ser parcial) y en los 12
    meses siguientes a una fusión, porque ahí el crecimiento no refleja actividad propia.
    """
    nominal = saldo / saldo.shift(12)
    inflacion = (uf / uf.shift(12)).reindex(saldo.index)
    variacion = 100 * (nominal.div(inflacion, axis=0) - 1)
    variacion = variacion.where(saldo.shift(13).notna())
    for banco, inicio in fuentes.FUSIONES.items():
        if banco in variacion.columns:
            desde = pd.Timestamp(inicio)
            variacion.loc[desde:desde + pd.DateOffset(months=11), banco] = np.nan
    return variacion


def promedio_ponderado(tabla: pd.DataFrame, pesos: pd.DataFrame) -> pd.Series:
    """Promedio de los bancos ponderado por un saldo, con los bancos que tienen ambos datos cada mes."""
    bancos = [c for c in tabla.columns if c != SISTEMA]
    valores = tabla[bancos]
    w = pesos.reindex(index=tabla.index, columns=bancos)
    hay = valores.notna() & w.notna() & (w > 0)
    return (valores.where(hay) * w.where(hay)).sum(axis=1, min_count=1) / w.where(hay).sum(axis=1, min_count=1)


def calcular(panel: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Todos los indicadores de ``INDICADORES``, más los componentes del árbol de rentabilidad."""
    t = tablas(panel)
    vacia = pd.DataFrame(index=t["TAC"].index, columns=t["TAC"].columns, dtype=float)
    g = lambda v: t.get(v, vacia).reindex(index=vacia.index, columns=vacia.columns)  # noqa: E731

    flujos = {v: flujo_12m(g(v)) for v in ("MIR", "INC", "RFN", "OIN", "IOP", "TGO", "ROPC", "GPCR", "ROAI", "REC")}
    gastos = flujos["TGO"].abs()
    perdidas = -flujos["GPCR"]  # el gasto viene con signo negativo; positivo significa pérdida
    activos_prom, patrimonio_prom = promedio_12m(g("TAC")), promedio_12m(g("TPAT"))
    colocaciones_prom = promedio_12m(g("COL"))
    uf = g("uf")[SISTEMA] if "uf" in t else pd.Series(np.nan, index=vacia.index)

    sistema = lambda tabla: tabla[[SISTEMA]].values  # noqa: E731
    captaciones = g("DEP1").fillna(0) + g("DEP2").fillna(0)
    captaciones = captaciones.where(captaciones > 0)
    vista = g("DEPOV1").fillna(0) + g("DEV2").fillna(0)

    r = {
        "activos": g("TAC"),
        "cuota_activos": 100 * g("TAC") / sistema(g("TAC")),
        "cuota_colocaciones": 100 * g("COL") / sistema(g("COL")),
        "cuota_depositos": 100 * g("DTO") / sistema(g("DTO")),
        "crecimiento_colocaciones": variacion_real_12m(g("COL"), uf),
        "crecimiento_activos": variacion_real_12m(g("TAC"), uf),
        "roe": _razon(flujos["REC"], patrimonio_prom),
        "roa": _razon(flujos["REC"], activos_prom),
        "margen": _razon(flujos["MIR"], activos_prom),
        "comisiones_ingresos": _razon(flujos["INC"], flujos["IOP"]),
        "financiero_ingresos": _razon(flujos["RFN"], flujos["IOP"]),
        "eficiencia": _razon(gastos, flujos["IOP"]),
        "gastos_activos": _razon(gastos, activos_prom),
        "costo_riesgo": _razon(perdidas, colocaciones_prom),
        "riesgo_ingresos": _razon(perdidas, flujos["IOP"]),
        "mora90": g("mora90"),
        "deteriorada": g("deteriorada"),
        "provisiones": g("provisiones"),
        "cobertura": _razon(g("provisiones"), g("mora90"), 1.0),
        "solvencia": g("solvencia"),
        "capital_basico": g("capital_basico"),
        "patrimonio_activos": _razon(g("TPAT"), g("TAC")),
        "colocaciones_depositos": _razon(g("COL"), g("DTO")),
        "vista_depositos": _razon(vista, captaciones),
        "bonos_pasivos": _razon(g("IFDE"), g("TPA")),
        "moneda_extranjera_depositos": _razon(g("DEP2"), captaciones),
        "inversiones_activos": _razon(g("IFD"), g("TAC")),
        "colocaciones_activos": _razon(g("COL"), g("TAC")),
        "mix_comercial": _razon(g("COMBI").fillna(0) + g("CMXBI").fillna(0), g("CTOBI")),
        "mix_consumo": _razon(g("CONBI"), g("CTOBI")),
        "mix_vivienda": _razon(g("VIVBI"), g("CTOBI")),
    }
    # La CMF no publica el sistema en sus cuadros de riesgo de crédito: se pondera cada banco por sus colocaciones.
    for clave in ("mora90", "deteriorada", "provisiones"):
        if SISTEMA not in r[clave].columns or r[clave][SISTEMA].isna().all():
            r[clave] = r[clave].copy()
            r[clave][SISTEMA] = promedio_ponderado(r[clave], g("COL"))
    r["cobertura"] = _razon(r["provisiones"], r["mora90"], 1.0)
    # El sistema de las partidas del Banco Central sin total publicado (depósitos, mezcla) es la suma de los bancos.
    for clave, (num, den) in {"vista_depositos": (vista, captaciones),
                              "moneda_extranjera_depositos": (g("DEP2").fillna(0), captaciones)}.items():
        bancos = [c for c in vacia.columns if c != SISTEMA]
        r[clave][SISTEMA] = 100 * num[bancos].sum(axis=1, min_count=1) / captaciones[bancos].sum(axis=1, min_count=1)
    # Árbol de rentabilidad: cada componente como porcentaje de los activos promedio.
    r["arbol"] = {
        "Margen de intereses": _razon(flujos["MIR"], activos_prom),
        "Comisiones": _razon(flujos["INC"], activos_prom),
        "Resultado financiero": _razon(flujos["RFN"], activos_prom),
        "Otros ingresos": _razon(flujos["OIN"], activos_prom),
        "Gastos operacionales": -_razon(gastos, activos_prom),
        "Pérdidas crediticias": -_razon(perdidas, activos_prom),
        "Impuestos y otros": _razon(flujos["REC"] - flujos["ROAI"], activos_prom),
        "ROA": _razon(flujos["REC"], activos_prom),
        "Apalancamiento": activos_prom / patrimonio_prom.where(patrimonio_prom > 0),
    }
    r["flujos"] = flujos
    return r


# --- Comparación con pares ---------------------------------------------------------------


def corte(tabla: pd.DataFrame, fecha, bancos: list[str]) -> pd.Series:
    """Valor de cada banco en una fecha (el último dato hasta esa fecha, como máximo tres meses antes)."""
    hasta = tabla.loc[:pd.Timestamp(fecha)].tail(3)
    columnas = [b for b in bancos if b in hasta.columns]
    return hasta[columnas].ffill().iloc[-1] if len(hasta) else pd.Series(dtype=float)


def percentil(valores: pd.Series, banco: str, mejor: str | None) -> float:
    """Posición del banco entre sus pares, de 0 (peor) a 100 (mejor). Sin sentido de mejor, de menor a mayor."""
    valores = valores.dropna()
    if banco not in valores.index or len(valores) < 2:
        return np.nan
    rango = valores.rank(pct=True, method="average")
    posicion = (rango[banco] - 1 / len(valores)) / (1 - 1 / len(valores))
    return float(100 * (1 - posicion if mejor == "bajo" else posicion))


def resumen_pares(tablas_ind: dict, fecha, banco: str, pares: list[str]) -> pd.DataFrame:
    """Para cada indicador: valor del banco, mediana y cuartiles de los pares, sistema y percentil del banco."""
    filas = []
    grupo = sorted(set(pares) | {banco})
    for ind in INDICADORES:
        tabla = tablas_ind[ind.clave]
        valores = corte(tabla, fecha, grupo)
        sistema_valor = corte(tabla, fecha, [SISTEMA])
        filas.append({
            "clave": ind.clave, "indicador": ind.nombre, "dimension": ind.dimension, "unidad": ind.unidad,
            "mejor": ind.mejor, "banco": valores.get(banco, np.nan),
            "mediana": valores.drop(banco, errors="ignore").median(),
            "p25": valores.drop(banco, errors="ignore").quantile(0.25),
            "p75": valores.drop(banco, errors="ignore").quantile(0.75),
            "sistema": sistema_valor.get(SISTEMA, np.nan),
            "percentil": percentil(valores, banco, ind.mejor),
        })
    return pd.DataFrame(filas).set_index("clave")


def herfindahl(cuotas: pd.DataFrame) -> pd.Series:
    """Índice de Herfindahl-Hirschman de concentración (0 a 10.000) con las cuotas en porcentaje."""
    bancos = [c for c in cuotas.columns if c != SISTEMA]
    return (cuotas[bancos] ** 2).sum(axis=1, min_count=1)


def descomponer_brecha_roe(arbol: dict, fecha, banco: str, pares: list[str]) -> pd.Series:
    """Contribución de cada componente del ROA, y del apalancamiento, a la diferencia de ROE con la mediana de los pares.

    ROE = ROA × apalancamiento. Cada componente del ROA (por activos) se compara con la
    mediana de los pares y se multiplica por el apalancamiento del banco; el efecto del
    apalancamiento es la mediana del ROA de los pares por la diferencia de apalancamiento.
    Los términos suman la brecha exacta entre el ROE del banco y el que tendría un banco
    con los componentes medianos de los pares.
    """
    componentes = [c for c in arbol if c not in ("ROA", "Apalancamiento")]
    grupo = [p for p in pares if p != banco]
    valores = {c: corte(arbol[c], fecha, [banco] + grupo) for c in componentes + ["Apalancamiento"]}
    apal_banco = valores["Apalancamiento"].get(banco, np.nan)
    apal_pares = valores["Apalancamiento"].drop(banco, errors="ignore").median()
    medianas = {c: valores[c].drop(banco, errors="ignore").median() for c in componentes}
    contribuciones = {c: (valores[c].get(banco, np.nan) - medianas[c]) * apal_banco for c in componentes}
    contribuciones["Apalancamiento"] = sum(medianas.values()) * (apal_banco - apal_pares)
    return pd.Series(contribuciones)
