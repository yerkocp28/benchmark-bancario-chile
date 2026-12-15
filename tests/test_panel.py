import pandas as pd
import pytest

from benchmark import actualizar, fuentes


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(actualizar, "CARPETA", tmp_path)
    (tmp_path / "bde").mkdir()
    (tmp_path / "cmf").mkdir()
    fechas = pd.date_range("2024-01-01", periods=3, freq="MS")
    pd.DataFrame({"BDCH": [100.0, 110.0, 120.0], "BSAN": [50.0, 55.0, 60.0], "Z": [999.0, 999.0, 999.0]},
                 index=fechas).rename_axis("fecha").to_csv(tmp_path / "bde" / "TAC.csv")
    # Colocaciones de consumo en miles de millones de pesos.
    pd.DataFrame({"BDCH": [2.0, 2.5, 3.0]}, index=fechas).rename_axis("fecha").to_csv(tmp_path / "bde" / "CONBI.csv")
    # Depósitos en moneda extranjera en millones de dólares.
    pd.DataFrame({"BDCH": [1.0, 1.0, 1.0]}, index=fechas).rename_axis("fecha").to_csv(tmp_path / "bde" / "DEP2.csv")
    diarias = pd.date_range("2024-01-01", "2024-03-31", freq="D")
    pd.DataFrame({"uf": 37_000.0, "dolar": [900.0 + i for i in range(len(diarias))]}, index=diarias) \
        .rename_axis("fecha").to_csv(tmp_path / "bde" / "apoyo.csv")
    pd.DataFrame({"fecha": ["2024-01-01", "2024-01-01", "2024-01-01"],
                  "codigo_serie": ["CMF_BCOS_IND_BASILEA3_PATEFE_APR_AGIFI_BCHI_STO_RAZ_PORC_MONT",
                                   "CMF_BCOS_IND_BASILEA3_PATEFE_APR_AGIFI_BKCH_STO_RAZ_PORC_MONT",
                                   "CMF_BCOS_IND_BASILEA3_PATEFE_APR_AGIFI_SISTBANC_STO_RAZ_PORC_MONT"],
                  "nombre": ["Banco de Chile", "Bank of China", "Sistema"], "valor": [17.0, 300.0, 16.5]}) \
        .to_csv(tmp_path / "cmf" / "solvencia.csv", index=False)
    return tmp_path


def test_el_sistema_es_la_suma_de_los_bancos(carpeta):
    panel = actualizar.panel_bde()
    tac = panel[panel["variable"] == "TAC"].pivot(index="fecha", columns="banco", values="valor")
    assert tac[fuentes.SISTEMA].tolist() == [150.0, 165.0, 180.0]


def test_unidades_a_millones_de_pesos(carpeta):
    panel = actualizar.panel_bde()
    consumo = panel[(panel["variable"] == "CONBI") & (panel["banco"] == "BDCH")]["valor"].tolist()
    assert consumo == [2_000.0, 2_500.0, 3_000.0]
    dolares = panel[(panel["variable"] == "DEP2") & (panel["banco"] == "BDCH")].set_index("fecha")["valor"]
    # Un millón de dólares por el dólar del último día de cada mes.
    assert dolares.loc["2024-01-01"] == pytest.approx(900.0 + 30)


def test_codigos_de_la_cmf_se_asignan_al_banco_correcto(carpeta):
    panel = actualizar.panel_cmf()
    por_banco = panel.set_index("banco")["valor"]
    # En la CMF, BCHI es el Banco de Chile; en el Banco Central, BCHI es Bank of China.
    assert por_banco["BDCH"] == 17.0
    assert por_banco["BCHI"] == 300.0
    assert por_banco[fuentes.SISTEMA] == 16.5


def test_tramos_anuales():
    from datetime import date
    assert actualizar._tramos_anuales(date(2022, 3, 1), date(2024, 5, 31)) == [
        (date(2022, 3, 1), date(2022, 12, 31)), (date(2023, 1, 1), date(2023, 12, 31)),
        (date(2024, 1, 1), date(2024, 5, 31))]
