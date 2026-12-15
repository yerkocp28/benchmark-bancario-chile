"""Textos de la aplicación: metodología, glosario, fuentes y lecturas automáticas."""

from __future__ import annotations

import numpy as np
import pandas as pd

from benchmark import fuentes
from benchmark.formato import con_signo, diferencia, mes, num, pct, valor
from benchmark.indicadores import INDICADORES, POR_CLAVE

METODOLOGIA = [
    ("Resultados de 12 meses",
     "Los estados de resultados vienen acumulados en el año calendario. Para comparar cualquier mes con cualquier "
     "otro, cada resultado se lleva a 12 meses: lo acumulado en el año, más el año anterior completo, menos lo "
     "acumulado hasta el mismo mes del año anterior. Así, el ROE de marzo usa el resultado de abril del año "
     "anterior a marzo, y no un trimestre multiplicado por cuatro."),
    ("Saldos promedio",
     "Las razones que dividen un flujo por un saldo usan el promedio de los últimos 13 cierres de mes del saldo: el "
     "ROE divide el resultado de 12 meses por el patrimonio promedio de esos 12 meses."),
    ("Sistema bancario",
     "El sistema es la suma de todos los bancos en cada mes, incluidos los que ya no existen, como Corpbanca, BBVA "
     "o Penta. Coincide con el total que publica el Banco Central. La CMF no publica el sistema en sus cuadros de "
     "morosidad, cartera deteriorada y provisiones: ahí el sistema es el promedio de los bancos ponderado por sus "
     "colocaciones."),
    ("Pares",
     "Cada banco se compara con un grupo de pares: los de su segmento, todos los bancos, los más parecidos según su "
     "modelo de negocio o una lista propia. El percentil va de 0 (el peor del grupo) a 100 (el mejor), según si en "
     "ese indicador es mejor un valor alto o uno bajo. En los indicadores sin un sentido de mejor, como la mezcla de "
     "colocaciones, el percentil ordena de menor a mayor."),
    ("Crecimiento real",
     "La variación en 12 meses de un saldo se descuenta por la variación de la UF en el mismo período. En los meses "
     "de una fusión, el crecimiento del banco que absorbe no refleja actividad propia."),
    ("Árbol de rentabilidad",
     "El ROA se descompone en margen de intereses, comisiones, resultado financiero y otros ingresos, menos gastos, "
     "pérdidas crediticias e impuestos, todo dividido por los activos promedio. El ROE es el ROA por el "
     "apalancamiento: activos promedio sobre patrimonio promedio."),
    ("Grupos por modelo de negocio",
     "Los bancos se agrupan con k-means según qué prestan, cómo se financian, cuánto ganan por comisiones y su "
     "tamaño, no según sus resultados. Cada variable se estandariza con su mediana y su rango intercuartil. El número "
     "de grupos se elige con la silueta, que mide qué tan cerca está cada banco de su grupo frente al grupo vecino."),
]

FUENTES = [
    ("Banco Central de Chile, Base de Datos Estadísticos",
     "Estados de situación y de resultados por banco con datos de la CMF, colocaciones por tipo de deudor, depósitos "
     "e inversiones financieras, mensuales desde 2008. Además, la UF y el dólar observado.",
     "https://si3.bcentral.cl/siete"),
    ("CMF, Base Estadística en Series Temporales (BEST)",
     "Solvencia de Basilea III por banco (patrimonio efectivo, capital básico y capital nivel 1 sobre activos "
     "ponderados por riesgo), morosidad de 90 días o más, cartera deteriorada y provisiones por cartera, y la "
     "distribución del LCR y el NSFR del sistema.",
     "https://www.best-cmf.cl"),
]

LIMITACIONES = [
    "Los indicadores de la CMF parten en diciembre de 2021 (solvencia) y en enero de 2022 (riesgo de crédito y "
    "liquidez): antes solo hay datos del balance y de resultados.",
    "La CMF publica el LCR y el NSFR solo como distribución del sistema, no por banco.",
    "En 2022 cambió el Compendio de Normas Contables. Las series del Banco Central están empalmadas, pero algunas "
    "partidas pueden tener saltos en esa fecha.",
    "Las sucursales de bancos extranjeros (JP Morgan, Bank of China, China Construction Bank) tienen balances muy "
    "distintos y razones extremas: conviene compararlas solo entre ellas.",
    "Las fusiones cambian el tamaño de un banco de un mes a otro: Itaú con Corpbanca en abril de 2016, Scotiabank "
    "con BBVA en septiembre de 2018 y Bice con Security en noviembre de 2025. En los 12 meses siguientes, el "
    "crecimiento del banco que absorbe se omite.",
    "Es una herramienta de análisis con datos públicos. No es una calificación de riesgo ni una recomendación.",
]


def glosario() -> dict[str, list]:
    """Indicadores agrupados por dimensión, para la guía."""
    grupos: dict[str, list] = {}
    for ind in INDICADORES:
        grupos.setdefault(ind.dimension, []).append(ind)
    return grupos


def diagnostico(resumen: pd.DataFrame, nombre: str, umbral_alto: float = 75, umbral_bajo: float = 25) -> dict:
    """Fortalezas y debilidades de un banco frente a sus pares, según el percentil de cada indicador con sentido de mejor."""
    con_sentido = resumen[resumen["mejor"].notna() & resumen["percentil"].notna()]
    fortalezas, debilidades = [], []
    for clave, fila in con_sentido.sort_values("percentil", ascending=False).iterrows():
        ind = POR_CLAVE[clave]
        texto = (f"{valor(fila['banco'], ind.unidad, ind.decimales)} frente a "
                 f"{valor(fila['mediana'], ind.unidad, ind.decimales)} de la mediana de los pares")
        if fila["percentil"] >= umbral_alto:
            fortalezas.append((ind.nombre, texto, fila["percentil"]))
        elif fila["percentil"] <= umbral_bajo:
            debilidades.append((ind.nombre, texto, fila["percentil"]))
    debilidades.sort(key=lambda x: x[2])
    return {"fortalezas": fortalezas[:5], "debilidades": debilidades[:5]}


def cambios_destacados(tablas_ind: dict, fecha, bancos: list[str], nombres: dict, claves: list[str], meses: int = 12,
                       n: int = 4) -> list[tuple[str, str]]:
    """Los mayores cambios en 12 meses entre los bancos, para la lectura del sistema."""
    frases = []
    fecha = pd.Timestamp(fecha)
    for clave in claves:
        ind = POR_CLAVE[clave]
        tabla = tablas_ind[clave]
        if fecha not in tabla.index:
            continue
        ahora = tabla.loc[fecha, [b for b in bancos if b in tabla.columns]]
        antes = tabla.loc[:fecha - pd.DateOffset(months=meses)].tail(1)
        if antes.empty:
            continue
        cambio = (ahora - antes.iloc[0].reindex(ahora.index)).dropna()
        if cambio.empty:
            continue
        sube, baja = cambio.idxmax(), cambio.idxmin()
        frases.append((ind.nombre,
                       f"En 12 meses, el mayor aumento fue de {nombres.get(sube, sube)} "
                       f"({diferencia(cambio[sube], ind.unidad, ind.decimales)}) y la mayor caída, de "
                       f"{nombres.get(baja, baja)} ({diferencia(cambio[baja], ind.unidad, ind.decimales)})."))
    return frases[:n]


def lectura_sistema(tablas_ind: dict, fecha) -> list[tuple[str, str]]:
    """Frases sobre el sistema en la fecha: rentabilidad, eficiencia, riesgo y crecimiento, con su cambio en 12 meses."""
    fecha = pd.Timestamp(fecha)
    frases = []

    def dato(clave, meses_atras=0):
        tabla = tablas_ind[clave]
        serie = tabla[fuentes.SISTEMA].loc[:fecha - pd.DateOffset(months=meses_atras)].dropna()
        return (serie.iloc[-1], serie.index[-1]) if len(serie) else (np.nan, None)

    for clave, tema in [("roe", "Rentabilidad"), ("eficiencia", "Eficiencia"), ("costo_riesgo", "Riesgo de crédito"),
                        ("crecimiento_colocaciones", "Crédito"), ("mora90", "Morosidad"), ("solvencia", "Solvencia")]:
        ind = POR_CLAVE[clave]
        actual, f_actual = dato(clave)
        anterior, _ = dato(clave, 12)
        if f_actual is None or not np.isfinite(actual):
            continue
        texto = f"{ind.nombre} del sistema de {valor(actual, ind.unidad, ind.decimales)} a {mes(f_actual)}"
        if np.isfinite(anterior):
            texto += f", {diferencia(actual - anterior, ind.unidad, ind.decimales)} en 12 meses"
        frases.append((tema, texto + "."))
    return frases
