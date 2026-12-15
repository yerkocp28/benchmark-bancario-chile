"""Fuentes de datos: partidas por banco del Banco Central, cuadros de la CMF y la ficha de cada banco.

El Banco Central publica en su Base de Datos Estadísticos (BDE) los estados
financieros mensuales de cada banco con datos de la CMF, desde 2008, en códigos
``F022.<partida>.STO.Z.<banco>.CLP.M``. Los saldos son de fin de mes y los
resultados vienen acumulados en el año calendario.

La CMF publica en su base BEST indicadores por banco que la BDE no tiene:
solvencia de Basilea III, morosidad de 90 días o más, cartera deteriorada y
provisiones, por cartera. Su API permite 100 consultas al día, así que los
cuadros se guardan en caché y se actualizan solo los últimos meses.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Partida:
    codigo: str
    nombre: str
    grupo: str
    unidad: str  # "MM$" (millones de pesos), "MMM$" (miles de millones de pesos) o "MMUS$" (millones de dólares)
    flujo: bool = False  # resultado acumulado en el año, no saldo


PARTIDAS = [
    # Estado de situación (CMF)
    Partida("TAC", "Activos totales", "balance", "MM$"),
    Partida("TPA", "Pasivos totales", "balance", "MM$"),
    Partida("TPAT", "Patrimonio", "balance", "MM$"),
    Partida("COL", "Colocaciones", "balance", "MM$"),
    Partida("DTO", "Depósitos totales", "balance", "MM$"),
    Partida("OCB", "Obligaciones con bancos", "balance", "MM$"),
    Partida("IFD", "Instrumentos de deuda (inversiones)", "balance", "MM$"),
    Partida("IFDE", "Instrumentos de deuda emitidos", "balance", "MM$"),
    Partida("IFCR", "Instrumentos de capital regulatorio emitidos", "balance", "MM$"),
    # Estado de resultados (CMF), acumulado en el año
    Partida("MIR", "Margen de intereses y reajustes", "resultados", "MM$", True),
    Partida("INC", "Comisiones netas", "resultados", "MM$", True),
    Partida("RFN", "Resultado financiero neto", "resultados", "MM$", True),
    Partida("OIN", "Otros ingresos", "resultados", "MM$", True),
    Partida("IOP", "Ingresos operacionales", "resultados", "MM$", True),
    Partida("TGO", "Gastos operacionales", "resultados", "MM$", True),
    Partida("ROPC", "Resultado operacional antes de pérdidas crediticias", "resultados", "MM$", True),
    Partida("GPCR", "Gasto por pérdidas crediticias", "resultados", "MM$", True),
    Partida("ROAI", "Resultado operacional", "resultados", "MM$", True),
    Partida("REC", "Resultado del ejercicio", "resultados", "MM$", True),
    Partida("RAP", "Resultado atribuible a los propietarios", "resultados", "MM$", True),
    # Colocaciones por tipo de deudor (Banco Central)
    Partida("CTOBI", "Colocaciones totales por tipo de deudor", "colocaciones", "MMM$"),
    Partida("COMBI", "Colocaciones comerciales", "colocaciones", "MMM$"),
    Partida("CEMP", "Colocaciones a empresas", "colocaciones", "MMM$"),
    Partida("CMXBI", "Colocaciones de comercio exterior", "colocaciones", "MMM$"),
    Partida("CONBI", "Colocaciones de consumo", "colocaciones", "MMM$"),
    Partida("VIVBI", "Colocaciones de vivienda", "colocaciones", "MMM$"),
    # Depósitos y otras captaciones (Banco Central)
    Partida("DEP1", "Depósitos y captaciones en moneda nacional", "captaciones", "MMM$"),
    Partida("DEPOV1", "Depósitos a la vista en moneda nacional", "captaciones", "MMM$"),
    Partida("DEPOC1", "Depósitos a plazo en moneda nacional", "captaciones", "MMM$"),
    Partida("DEPMN1", "Depósitos en moneda nacional", "captaciones", "MMM$"),
    Partida("DEP2", "Depósitos y captaciones en moneda extranjera", "captaciones", "MMUS$"),
    Partida("DEV2", "Depósitos a la vista en moneda extranjera", "captaciones", "MMUS$"),
    Partida("DPZ2", "Depósitos a plazo en moneda extranjera", "captaciones", "MMUS$"),
    Partida("DOL1", "Letras de crédito", "captaciones", "MMM$"),
    Partida("DVR1", "Ventas con pacto de retrocompra", "captaciones", "MMM$"),
    # Inversiones financieras (Banco Central)
    Partida("TIFN1", "Inversiones en moneda nacional", "inversiones", "MMM$"),
    Partida("TIFE2", "Inversiones en moneda extranjera", "inversiones", "MM$"),
    Partida("DBC1", "Documentos del Banco Central", "inversiones", "MMM$"),
    Partida("DTGR1", "Documentos de la Tesorería", "inversiones", "MMM$"),
    Partida("DIFP1", "Documentos de otras instituciones financieras", "inversiones", "MMM$"),
    Partida("DOIN1", "Otras inversiones en moneda nacional", "inversiones", "MMM$"),
    Partida("IFE2", "Inversiones en el exterior", "inversiones", "MM$"),
]
POR_CODIGO = {p.codigo: p for p in PARTIDAS}
FACTOR_A_MM = {"MM$": 1.0, "MMM$": 1_000.0}


@dataclass(frozen=True)
class Banco:
    codigo: str  # código del Banco Central
    nombre: str
    segmento: str
    best: str | None = None  # código de la institución en la base BEST de la CMF
    vigente: bool = True
    nota: str = ""


SEGMENTOS = ["Grandes", "Medianos", "Retail y consumo", "Mayoristas y extranjeros"]

BANCOS = [
    Banco("BDCH", "Banco de Chile", "Grandes", "BCHI"),
    Banco("BSAN", "Santander", "Grandes", "BSANT"),
    Banco("BEST", "BancoEstado", "Grandes", "BECH", nota="Banco del Estado: su mandato incluye inclusión financiera."),
    Banco("BBCI", "BCI", "Grandes", "BCI"),
    Banco("BIYC", "Itaú", "Grandes", "BITAUCORP", nota="Se fusionó con Corpbanca en abril de 2016."),
    Banco("BSCO", "Scotiabank", "Grandes", "BSCOT", nota="Absorbió a BBVA Chile en septiembre de 2018."),
    Banco("BBIC", "Bice", "Medianos", "BICE", nota="Absorbió a Banco Security en noviembre de 2025."),
    Banco("BCON", "Consorcio", "Medianos", "BCON"),
    Banco("BINT", "Internacional", "Medianos", "BINTE"),
    Banco("BFAL", "Falabella", "Retail y consumo", "BFALA"),
    Banco("BRIP", "Ripley", "Retail y consumo", "BRIPL"),
    Banco("BTAN", "Tanner", "Retail y consumo", "TANNERBD", nota="Opera como banco desde octubre de 2025."),
    Banco("BTPO", "Tenpo", "Retail y consumo", "TENPOBANK", nota="Opera como banco desde octubre de 2026."),
    Banco("BBTG", "BTG Pactual", "Mayoristas y extranjeros", "BBTGP"),
    Banco("BHS", "HSBC", "Mayoristas y extranjeros", "HSBC"),
    Banco("BJPM", "JP Morgan", "Mayoristas y extranjeros", "JPMGC", nota="Sucursal de un banco extranjero."),
    Banco("BCHI", "Bank of China", "Mayoristas y extranjeros", "BKCH", nota="Sucursal de un banco extranjero."),
    Banco("BCC", "China Construction Bank", "Mayoristas y extranjeros", "CHCONBANK", nota="Sucursal de un banco extranjero."),
    # Bancos que ya no operan con ese nombre: se conservan para seguir el sistema y las fusiones.
    Banco("BCOR", "Corpbanca", "Grandes", "BCORP", False, "Se fusionó con Itaú en abril de 2016."),
    Banco("BBVA", "BBVA", "Grandes", "BBVA", False, "Scotiabank lo absorbió en septiembre de 2018."),
    Banco("BSEC", "Security", "Medianos", "BSEC", False, "Se fusionó con Bice en noviembre de 2025."),
    Banco("BPEN", "Penta", "Medianos", "BPENTA", False),
    Banco("BPAR", "Paris", "Retail y consumo", "BPARI", False),
    Banco("BRAB", "Rabobank", "Mayoristas y extranjeros", "RBANK", False),
    Banco("BBR", "Do Brasil", "Mayoristas y extranjeros", "BBRA", False),
    Banco("BNAR", "Nación Argentina", "Mayoristas y extranjeros", "BNARG", False),
    Banco("BDE", "Deutsche Bank", "Mayoristas y extranjeros", None, False),
    Banco("BDNB", "DnB NOR", "Mayoristas y extranjeros", None, False),
    Banco("BTOK", "Tokyo-Mitsubishi", "Mayoristas y extranjeros", None, False),
    Banco("BSUD", "Sudamericano", "Medianos", None, False),
]
SISTEMA = "Z"
POR_BANCO = {b.codigo: b for b in BANCOS}

# Fusiones: en esos meses el crecimiento de los bancos que absorben no refleja actividad propia.
FUSIONES = {"BIYC": "2016-04", "BSCO": "2018-09", "BBIC": "2025-11"}

# Cuadros por banco de la base BEST de la CMF.
CUADROS_CMF = {
    "solvencia": "CMF_BCOS_IND_BASILEA3_PATEFE_APR_AGIFI_STO_RAZ_PORC_MONT",
    "capital_basico": "CMF_BCOS_IND_BASILEA3_CAPBAS_APR_AGIFI_STO_RAZ_PORC_MONT",
    "capital_nivel1": "CMF_BCOS_IND_BASILEA3_CAPN1_APR_AGIFI_STO_RAZ_PORC_MONT",
    "mora90": "CMF_CONT_MOR_90DMAS_CONSOL_COL_AGIFI_STO_RAZ_PORC_MONT",
    "deteriorada": "CMF_CONT_CARDETER_CONSOL_CCA_AGIFI_STO_RAZ_PORC_MONT",
    "provisiones": "CMF_CONT_RIESGOCRED_PROV_CCA_AGIFI_STO_RAZ_PORC_MONT",
    "mora90_comercial": "CMF_CONT_MOR_90DMAS_CONSOL_CCO_AGIFI_STO_RAZ_PORC_MONT",
    "mora90_consumo": "CMF_CONT_MOR_90DMAS_CONSOL_CCS_AGIFI_STO_RAZ_PORC_MONT",
    "mora90_vivienda": "CMF_CONT_MOR_90DMAS_CONSOL_CHV_AGIFI_STO_RAZ_PORC_MONT",
    "provisiones_comercial": "CMF_CONT_RIESGOCRED_PROV_CCO_AGIFI_STO_RAZ_PORC_MONT",
    "provisiones_consumo": "CMF_CONT_RIESGOCRED_PROV_CCS_AGIFI_STO_RAZ_PORC_MONT",
    "provisiones_vivienda": "CMF_CONT_RIESGOCRED_PROV_CHV_AGIFI_STO_RAZ_PORC_MONT",
    "deteriorada_comercial": "CMF_CONT_CARDETER_CONSOL_CCO_AGIFI_STO_RAZ_PORC_MONT",
    "deteriorada_consumo": "CMF_CONT_CARDETER_CONSOL_CCS_AGIFI_STO_RAZ_PORC_MONT",
    "deteriorada_vivienda": "CMF_CONT_CARDETER_CONSOL_CHV_AGIFI_STO_RAZ_PORC_MONT",
}
# Liquidez: la CMF publica el LCR y el NSFR solo como distribución del sistema (promedio y percentiles).
CUADROS_LIQUIDEZ = {
    "lcr": "CMF_BCOS_IND_LIQ_LCR_STO_RAZ_PORC_MONT",
    "nsfr": "CMF_BCOS_IND_LIQ_NSFR_STO_RAZ_PORC_MONT",
}

# Series de apoyo del Banco Central: UF y dólar observado, para convertir y deflactar.
APOYO = {"F073.UFF.PRE.Z.D": "uf", "F073.TCO.PRE.Z.D": "dolar"}
