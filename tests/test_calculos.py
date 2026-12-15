import numpy as np
import pandas as pd
import pytest

from benchmark import agrupamiento as ag
from benchmark import indicadores as ind
from benchmark.formato import con_signo, monto, num


def test_flujo_de_12_meses_desde_resultados_acumulados():
    # Un banco que gana 10 cada mes: el acumulado del año sube de 10 a 120 y vuelve a 10 en enero.
    fechas = pd.date_range("2020-01-01", "2022-12-01", freq="MS")
    acumulado = pd.DataFrame({"A": [10.0 * f.month for f in fechas]}, index=fechas)
    flujo = ind.flujo_12m(acumulado)
    assert flujo.loc["2021-01-01":, "A"].eq(120.0).all()
    assert flujo.loc["2020-01-01":"2020-11-01", "A"].isna().all()
    assert flujo.loc["2020-12-01", "A"] == 120.0
    # Si el resultado mensual crece, el flujo de 12 meses suma exactamente los últimos 12 meses.
    mensual = pd.Series(np.arange(1, len(fechas) + 1, dtype=float), index=fechas)
    acumulado = pd.DataFrame({"A": mensual.groupby(fechas.year).cumsum()})
    esperado = mensual.rolling(12).sum()
    assert ind.flujo_12m(acumulado)["A"].loc["2021-01-01":].to_numpy() == pytest.approx(esperado.loc["2021-01-01":].to_numpy())


def test_promedio_y_variacion_real():
    fechas = pd.date_range("2020-01-01", "2021-12-01", freq="MS")
    saldo = pd.DataFrame({"A": np.linspace(100, 123, len(fechas))}, index=fechas)
    assert ind.promedio_12m(saldo)["A"].iloc[12] == pytest.approx(saldo["A"].iloc[:13].mean())
    uf = pd.Series(np.linspace(30_000, 31_500, len(fechas)), index=fechas)
    real = ind.variacion_real_12m(saldo, uf)["A"].iloc[-1]
    esperado = 100 * ((saldo["A"].iloc[-1] / saldo["A"].iloc[-13]) / (uf.iloc[-1] / uf.iloc[-13]) - 1)
    assert real == pytest.approx(esperado)


def test_percentil_respeta_el_sentido_de_mejor():
    valores = pd.Series({"A": 10.0, "B": 20.0, "C": 30.0, "D": 40.0, "E": 50.0})
    assert ind.percentil(valores, "E", "alto") == pytest.approx(100.0)
    assert ind.percentil(valores, "E", "bajo") == pytest.approx(0.0)
    assert ind.percentil(valores, "C", None) == pytest.approx(50.0)


def test_herfindahl():
    cuotas = pd.DataFrame({"A": [50.0], "B": [30.0], "C": [20.0], "Z": [100.0]})
    assert ind.herfindahl(cuotas).iloc[0] == pytest.approx(2_500 + 900 + 400)


def test_brecha_de_roe_suma_la_diferencia_con_un_banco_mediano():
    fecha = pd.Timestamp("2026-01-01")
    componentes = {"Margen": {"A": 3.0, "B": 2.5, "C": 2.0}, "Gastos": {"A": -1.5, "B": -1.8, "C": -1.2},
                   "Riesgo": {"A": -0.5, "B": -0.4, "C": -0.9}}
    apalancamiento = {"A": 12.0, "B": 10.0, "C": 11.0}
    arbol = {c: pd.DataFrame(v, index=[fecha]) for c, v in componentes.items()}
    arbol["Apalancamiento"] = pd.DataFrame(apalancamiento, index=[fecha])
    arbol["ROA"] = sum(pd.DataFrame(v, index=[fecha]) for v in componentes.values())
    brecha = ind.descomponer_brecha_roe(arbol, fecha, "A", ["A", "B", "C"])
    roe_a = sum(v["A"] for v in componentes.values()) * apalancamiento["A"]
    medianas = {c: np.median([v["B"], v["C"]]) for c, v in componentes.items()}
    roe_mediano = sum(medianas.values()) * np.median([apalancamiento["B"], apalancamiento["C"]])
    assert brecha.sum() == pytest.approx(roe_a - roe_mediano)


def test_kmeans_recupera_grupos_separados_y_la_silueta_es_alta():
    rng = np.random.default_rng(1)
    centros = np.array([[0, 0], [8, 0], [0, 8]])
    puntos = np.vstack([c + rng.normal(0, 0.5, (15, 2)) for c in centros])
    z = pd.DataFrame(puntos, columns=["x", "y"], index=[f"b{i}" for i in range(len(puntos))])
    modelo = ag.kmeans(z, 3)
    etiquetas = modelo["etiquetas"].to_numpy()
    for j in range(3):
        assert len(set(etiquetas[15 * j:15 * (j + 1)])) == 1
    assert ag.silueta(z, modelo["etiquetas"]).mean() > 0.8
    assert ag.evaluar_k(z, range(2, 6))["silueta"].idxmax() == 3


def test_silueta_de_un_ejemplo_a_mano():
    z = pd.DataFrame({"x": [0.0, 1.0, 10.0, 11.0]}, index=list("abcd"))
    etiquetas = pd.Series([0, 0, 1, 1], index=z.index)
    # Para a: distancia media a su grupo 1; al otro grupo (10 + 11) / 2 = 10,5.
    assert ag.silueta(z, etiquetas)["a"] == pytest.approx((10.5 - 1) / 10.5)


def test_componentes_principales_y_alineacion_de_grupos():
    rng = np.random.default_rng(2)
    x = rng.normal(size=(30, 3)) * np.array([5.0, 1.0, 0.2])
    z = pd.DataFrame(x, columns=["a", "b", "c"])
    cp = ag.componentes_principales(z, 2)
    assert cp["varianza"].iloc[0] > 0.8
    assert abs(cp["cargas"].loc["a", "CP1"]) > 0.95
    referencia = pd.DataFrame({"a": [0.0, 10.0], "b": [0.0, 0.0]})
    nuevos = pd.DataFrame({"a": [9.5, 0.3], "b": [0.1, -0.2]})
    assert ag.alinear(nuevos, referencia) == {0: 1, 1: 0}


def test_formato_chileno():
    assert num(1234567.891, 2) == "1.234.567,89"
    assert con_signo(-0.04, 1, " pp") == "0,0 pp"
    assert con_signo(-0.26, 1, " pp") == "−0,3 pp"
    assert monto(412_345_678) == "$412,3 billones"
    assert monto(5_432) == "$5 mil millones"
