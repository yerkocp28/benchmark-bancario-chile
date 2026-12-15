"""Benchmark bancario Chile: compara bancos con sus pares, con datos públicos del Banco Central y la CMF.

Ejecutar con:  shiny run app.py
La aplicación solo lee datos/panel.csv.gz; los datos se actualizan con benchmark/actualizar.py.
Los gráficos son de Highcharts (www/benchmark.js) y el estilo está en www/benchmark.css.
"""

from __future__ import annotations

import io
import json
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
from shiny import App, reactive, render, req, ui

from benchmark import agrupamiento as ag
from benchmark import fuentes, textos, vistas
from benchmark import graficos as hc
from benchmark import indicadores as ind
from benchmark.formato import con_signo, diferencia, mes, mes_corto, monto, num, pct, valor, vacio

RAIZ = Path(__file__).parent
PANEL = pd.read_csv(RAIZ / "datos" / "panel.csv.gz", parse_dates=["fecha"])
METADATOS = json.loads((RAIZ / "datos" / "actualizacion.json").read_text(encoding="utf-8"))
CALCULO = ind.calcular(PANEL)
T = {i.clave: CALCULO[i.clave] for i in ind.INDICADORES}
ARBOL = CALCULO["arbol"]
CRUDO = ind.tablas(PANEL)
SISTEMA = fuentes.SISTEMA
NOMBRES = {b.codigo: b.nombre for b in fuentes.BANCOS} | {SISTEMA: "Sistema bancario"}
SEGMENTO = {b.codigo: b.segmento for b in fuentes.BANCOS}
NOTAS = {b.codigo: b.nota for b in fuentes.BANCOS if b.nota}
SUCURSALES = {"BJPM", "BCHI", "BCC"}
COLOR_SEGMENTO = dict(zip(fuentes.SEGMENTOS, ["@s1", "@s3", "@s2", "@s7"]))

ACTIVOS = T["activos"]
MESES = ACTIVOS.index[(ACTIVOS.index >= "2009-01-01") & ACTIVOS[SISTEMA].notna()][::-1]
ULTIMO = MESES[0]
OPCIONES_MES = {f"{m:%Y-%m-%d}": mes_corto(m).capitalize() for m in MESES}
HIGHCHARTS = "https://cdn.jsdelivr.net/npm/highcharts@12.6.2"
MODULOS = ["highstock.js", "highcharts-more.js", "modules/heatmap.js", "modules/treemap.js", "modules/exporting.js",
           "modules/export-data.js", "modules/offline-exporting.js", "modules/accessibility.js"]

OPCIONES_INDICADOR = {d: {i.clave: i.nombre for i in ind.INDICADORES if i.dimension == d} for d in ind.DIMENSIONES}
TABLERO = ["roe", "roa", "margen", "eficiencia", "costo_riesgo", "mora90", "solvencia", "patrimonio_activos",
           "colocaciones_depositos", "crecimiento_colocaciones", "cuota_activos"]
KPI_BANCO = ["roe", "margen", "eficiencia", "costo_riesgo", "mora90", "solvencia", "crecimiento_colocaciones",
             "colocaciones_depositos"]
ETIQUETA_CORTA = {"crecimiento_colocaciones": "Crecimiento real", "mora90": "Morosidad 90+ días",
                  "solvencia": "Solvencia (PE/APR)", "margen": "Margen (NIM)", "colocaciones_depositos": "Colocaciones/depósitos",
                  "deteriorada": "Cartera deteriorada", "provisiones": "Provisiones / colocaciones",
                  "cobertura": "Cobertura de la mora", "capital_basico": "Capital básico / APR"}
RADAR = ["Rentabilidad", "Eficiencia", "Riesgo de crédito", "Solvencia", "Tamaño y mercado"]
CARTERAS = {"Total": "", "Comercial": "_comercial", "Consumo": "_consumo", "Vivienda": "_vivienda"}
MEDIDAS_RIESGO = {"mora90": "Morosidad de 90 días o más", "deteriorada": "Cartera deteriorada",
                  "provisiones": "Provisiones sobre colocaciones"}
PALANCAS = {
    "Margen de intereses": ("margen", "Margen de intereses, % de los activos"),
    "Comisiones": ("comisiones", "Comisiones, % de los activos"),
    "Gastos operacionales": ("gastos", "Gastos operacionales, % de los activos"),
    "Pérdidas crediticias": ("perdidas", "Pérdidas crediticias, % de los activos"),
    "Apalancamiento": ("apalancamiento", "Apalancamiento, activos / patrimonio"),
}


def bancos_en(fecha, excluir_sucursales: bool = False) -> list[str]:
    """Bancos con activos en la fecha, de mayor a menor."""
    fila = ACTIVOS.loc[pd.Timestamp(fecha)].drop(SISTEMA, errors="ignore")
    fila = fila[fila > 0].sort_values(ascending=False)
    return [b for b in fila.index if not (excluir_sucursales and b in SUCURSALES)]


# --- Piezas de interfaz ------------------------------------------------------------------


def tarjeta(titulo, *contenido, sub=None, acciones=None, pie=None, clase: str = ""):
    cabecera = ui.card_header(
        ui.div(ui.div(titulo, class_="bk-card-titulo"), ui.div(sub, class_="bk-card-sub") if sub is not None else None),
        ui.div(*acciones, class_="bk-card-acciones") if acciones else None,
    )
    partes = [cabecera, *contenido]
    if pie is not None:
        partes.append(ui.card_footer(pie))
    return ui.card(*partes, class_=clase or None)


def encabezado(titulo, subtitulo, *controles, extra=None):
    return ui.div(
        ui.div(ui.h1(titulo, class_="bk-h1"), ui.p(subtitulo, class_="bk-sub"), extra),
        ui.div(*controles, class_="bk-controles") if controles else None,
        class_="bk-encabezado",
    )


def segmentado(id_: str, opciones, seleccion: str, etiqueta=None):
    return ui.div(ui.input_radio_buttons(id_, etiqueta, opciones, selected=seleccion, inline=True), class_="bk-seg")


def kpi(etiqueta: str, valor_texto: str, pie_html: str = "", grafico=None):
    return ui.div(
        ui.div(ui.span(etiqueta), class_="bk-kpi-etiqueta"),
        ui.div(valor_texto, class_="bk-kpi-valor"),
        ui.div(ui.HTML(pie_html), class_="bk-kpi-pie"),
        grafico,
        class_="bk-kpi",
    )


def delta(x, unidad: str, decimales: int, mejor: str | None, texto: str | None = None) -> str:
    """Cambio con flecha: azul si mejora, rojo si empeora; gris si el indicador no tiene un sentido de mejor."""
    texto = texto if texto is not None else diferencia(x, unidad, decimales)
    if vacio(x) or texto.startswith(("0", "–")):
        return f'<span class="bk-delta igual"><span class="bk-flecha">●</span>{texto}</span>'
    flecha = "▲" if x > 0 else "▼"
    clase = "igual" if mejor is None else ("mejora" if (x > 0) == (mejor == "alto") else "empeora")
    return f'<span class="bk-delta {clase}"><span class="bk-flecha">{flecha}</span>{texto}</span>'


def vacio_msg(texto: str):
    return ui.div(texto, class_="bk-vacio")


LOGO = ui.HTML('<span class="bk-logo" aria-hidden="true"><svg viewBox="0 0 16 16"><path d="M2 13.5 V8 M6 13.5 V4.5 '
               'M10 13.5 V7 M14 13.5 V2.5" fill="none" stroke-width="2.2" stroke-linecap="round"/></svg></span>')
MARCA = ui.span(LOGO, ui.span("Benchmark bancario"), ui.span("Chile", class_="bk-marca-pais"), class_="bk-marca")
CABEZA = ui.head_content(
    ui.tags.meta(name="description", content="Compara los bancos de Chile con sus pares: rentabilidad, eficiencia, "
                                             "riesgo, solvencia y modelo de negocio, con datos públicos."),
    ui.tags.link(rel="preconnect", href="https://fonts.googleapis.com"),
    ui.tags.link(rel="stylesheet", href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"),
    *[ui.tags.script(src=f"{HIGHCHARTS}/{m}") for m in MODULOS],
    ui.tags.link(rel="stylesheet", href="estatico/benchmark.css"),
    ui.tags.script(src="estatico/benchmark.js"),
)

CONTEXTO = ui.div(
    ui.div(ui.input_select("banco", "Banco", {b: NOMBRES[b] for b in bancos_en(ULTIMO)}, selected="BDCH"),
           class_="bk-contexto-item"),
    ui.div(segmentado("modo_pares", {"segmento": "Su segmento", "todos": "Todos", "parecidos": "Más parecidos",
                                     "propios": "Elegir"}, "segmento", "Pares"), class_="bk-contexto-item"),
    ui.panel_conditional("input.modo_pares === 'propios'",
                         ui.div(ui.input_selectize("pares_propios", None, {b: NOMBRES[b] for b in bancos_en(ULTIMO)},
                                                   multiple=True, selected=["BSAN", "BBCI", "BEST"],
                                                   options={"placeholder": "Elige los pares"}),
                                class_="bk-contexto-item bk-pares")),
    ui.div(ui.input_switch("excluir", "Sin sucursales extranjeras", value=True), class_="bk-contexto-item"),
    ui.output_ui("contexto_pares"),
    class_="bk-contexto",
)


# --- Páginas ----------------------------------------------------------------------------

pagina_resumen = ui.nav_panel(
    "Resumen",
    encabezado("El sistema bancario", "Tamaño, rentabilidad, riesgo y concentración de la banca chilena, y dónde está "
                                      "cada banco.", extra=ui.output_ui("aviso_resumen")),
    ui.output_ui("kpis_sistema"),
    ui.layout_columns(
        tarjeta("Lectura del mes", ui.output_ui("lectura_sistema"), sub="Frases automáticas con los datos del mes."),
        tarjeta("Participación en los activos", ui.output_ui("mapa_participacion"),
                sub="El área es la cuota de cada banco; el color, su segmento."),
        col_widths=(5, 7),
    ),
    ui.div(tarjeta("Tablero de bancos", ui.output_ui("tablero"),
                   sub="Color: percentil de cada banco entre los bancos del tablero (azul, mejor; rojo, peor). En los "
                       "indicadores sin un sentido de mejor, el color es gris.",
                   acciones=[segmentado("tablero_orden", {"activos": "Por tamaño", "roe": "Por ROE"}, "activos")]),
           class_="bk-seccion"),
    ui.layout_columns(
        tarjeta("Evolución del sistema", ui.output_ui("evolucion_sistema"),
                sub="Sistema y rango intercuartil de los bancos (sin sucursales extranjeras).",
                acciones=[ui.input_select("ind_sistema", None, OPCIONES_INDICADOR, selected="roe")]),
        tarjeta("Concentración", ui.output_ui("concentracion"),
                sub="Índice de Herfindahl-Hirschman: sobre 1.500 se considera un mercado moderadamente concentrado."),
        col_widths=(7, 5),
    ),
    value="resumen",
)

pagina_banco = ui.nav_panel(
    "Ficha del banco",
    ui.output_ui("encabezado_banco"),
    ui.output_ui("kpis_banco"),
    ui.layout_columns(
        tarjeta("Posición por dimensión", ui.output_ui("radar"),
                sub="Percentil promedio de los indicadores de cada dimensión; 50 es la mediana de los pares."),
        tarjeta("Diagnóstico frente a los pares", ui.output_ui("diagnostico"),
                sub="Indicadores en el cuartil superior y en el inferior de los pares."),
        col_widths=(5, 7),
    ),
    ui.layout_columns(
        tarjeta("Árbol de rentabilidad", ui.output_ui("arbol"),
                sub="Componentes del resultado de 12 meses como porcentaje de los activos promedio. Los rombos son la "
                    "mediana de los pares, acumulada."),
        tarjeta("¿Qué explica la diferencia de ROE con los pares?", ui.output_ui("brecha_roe"),
                sub="Aporte de cada componente a la diferencia entre el ROE del banco y el de un banco con los "
                    "componentes medianos de sus pares, en puntos porcentuales."),
        col_widths=(6, 6),
    ),
    ui.div(tarjeta("Evolución frente a los pares", ui.output_ui("evolucion_banco"),
                   sub="El banco, la mediana y el rango intercuartil de sus pares, y el sistema.",
                   acciones=[ui.input_select("ind_banco", None, OPCIONES_INDICADOR, selected="roe")]),
           class_="bk-seccion"),
    ui.layout_columns(
        tarjeta("Estructura del balance", ui.output_ui("estructura"),
                sub="Composición del activo y del pasivo del banco, de sus pares sumados y del sistema."),
        tarjeta("Mezcla de colocaciones", ui.output_ui("mezcla"),
                sub="Colocaciones por tipo de deudor."),
        col_widths=(7, 5),
    ),
    ui.div(tarjeta("Todos los indicadores frente a los pares", ui.output_ui("tabla_banco"),
                   acciones=[ui.download_button("descargar_banco", "Descargar CSV", class_="btn-bk")]),
           class_="bk-seccion"),
    value="banco",
)

pagina_comparar = ui.nav_panel(
    "Comparar",
    encabezado("Comparar bancos", "Ranking, dispersión y evolución de cualquier indicador, para el banco y sus pares "
                                  "o para todo el sistema.",
               segmentado("universo", {"grupo": "Banco y pares", "todos": "Todos los bancos"}, "grupo", "Bancos")),
    ui.layout_columns(
        tarjeta("Ranking", ui.output_ui("ranking"),
                acciones=[ui.input_select("ind_ranking", None, OPCIONES_INDICADOR, selected="roe")]),
        tarjeta("Dispersión", ui.output_ui("dispersion"),
                sub="Cada burbuja es un banco y su tamaño son sus activos. Las líneas punteadas son las medianas.",
                acciones=[ui.input_select("eje_x", "Eje horizontal", OPCIONES_INDICADOR, selected="eficiencia"),
                          ui.input_select("eje_y", "Eje vertical", OPCIONES_INDICADOR, selected="roe")]),
        col_widths=(5, 7),
    ),
    ui.div(tarjeta("Evolución", ui.output_ui("evolucion_comparar"),
                   sub="El indicador del ranking, para cada banco del grupo.",), class_="bk-seccion"),
    ui.div(tarjeta("Tabla de indicadores", ui.output_ui("tabla_comparar"),
                   acciones=[ui.download_button("descargar_comparar", "Descargar CSV", class_="btn-bk")]),
           class_="bk-seccion"),
    value="comparar",
)

pagina_riesgo = ui.nav_panel(
    "Riesgo y solvencia",
    encabezado("Riesgo de crédito, solvencia y liquidez", "Morosidad, cartera deteriorada y provisiones por cartera, "
                                                          "capital frente a los mínimos legales y liquidez del sistema.",
               extra=ui.output_ui("aviso_cmf")),
    ui.output_ui("kpis_riesgo"),
    ui.layout_columns(
        tarjeta("Riesgo de crédito por cartera", ui.output_ui("mapa_riesgo"),
                sub="Valor de cada banco por cartera. El color es su percentil en esa cartera.",
                acciones=[ui.input_select("medida_riesgo", None, MEDIDAS_RIESGO, selected="mora90")]),
        tarjeta("Morosidad y provisiones", ui.output_ui("cobertura"),
                sub="Sobre la diagonal, las provisiones superan la cartera morosa. El tamaño son los activos."),
        col_widths=(6, 6),
    ),
    ui.layout_columns(
        tarjeta("Solvencia", ui.output_ui("solvencia_ranking"),
                sub="El mínimo legal es 8% de los activos ponderados por riesgo; con el colchón de conservación, 10,5%. "
                    "Los bancos sistémicos y el colchón contracíclico suman requisitos adicionales.",
                acciones=[ui.input_select("medida_solvencia", None,
                                          {"solvencia": "Patrimonio efectivo / APR", "capital_basico": "Capital básico / APR",
                                           "capital_nivel1": "Capital nivel 1 / APR"}, selected="solvencia")]),
        tarjeta("Solvencia en el tiempo", ui.output_ui("solvencia_tiempo"), sub="El banco, sus pares y el sistema."),
        col_widths=(6, 6),
    ),
    ui.div(tarjeta("Liquidez del sistema", ui.output_ui("liquidez"),
                   sub="La CMF publica el LCR y el NSFR como distribución del sistema: mediana, promedio ponderado y "
                       "rango intercuartil. El mínimo regulatorio de ambos es 100%.",
                   acciones=[segmentado("medida_liquidez", {"lcr": "LCR", "nsfr": "NSFR"}, "lcr")]),
           class_="bk-seccion"),
    value="riesgo",
)

pagina_grupos = ui.nav_panel(
    "Grupos",
    encabezado("Grupos por modelo de negocio", "Bancos parecidos según qué prestan, cómo se financian y su tamaño, "
                                               "agrupados con k-means. Sirve para elegir pares con datos.",
               ui.input_select("k_grupos", "Número de grupos", {"auto": "Automático (silueta)",
                                                                **{str(k): str(k) for k in range(2, 8)}}, selected="auto")),
    ui.div(tarjeta("Variables del modelo de negocio",
                   ui.input_checkbox_group("variables_grupos", None, ag.VARIABLES_MODELO,
                                           selected=list(ag.VARIABLES_MODELO), inline=True)), class_="bk-seccion"),
    ui.layout_columns(
        tarjeta("Mapa de bancos", ui.output_ui("mapa_grupos"),
                sub="Primeros dos componentes principales de las variables estandarizadas. Color: grupo."),
        tarjeta("¿Cuántos grupos?", ui.output_ui("silueta"),
                sub="Silueta promedio (más alta, grupos más nítidos) e inercia según el número de grupos."),
        col_widths=(7, 5),
    ),
    ui.layout_columns(
        tarjeta("Perfil de cada grupo", ui.output_ui("perfil_grupos"),
                sub="Mediana de cada variable y de los resultados en cada grupo."),
        tarjeta("Bancos más parecidos", ui.output_ui("parecidos"),
                sub="Distancia en las variables estandarizadas: menor es más parecido."),
        col_widths=(8, 4),
    ),
    ui.div(tarjeta("Historia de los grupos", ui.output_ui("historia_grupos"),
                   sub="Grupo de cada banco a fin de cada año, con los grupos alineados de un año a otro. Un cambio "
                       "de color es un cambio de modelo de negocio, o de los demás bancos."), class_="bk-seccion"),
    value="grupos",
)

pagina_simulador = ui.nav_panel(
    "Simulador",
    encabezado("Simulador de rentabilidad", "¿Cuánto cambiaría el ROE del banco si moviera su margen, sus comisiones, "
                                            "su eficiencia, su riesgo o su apalancamiento? Las marcas muestran la mediana "
                                            "de los pares.",
               ui.input_action_button("sim_pares", "Llevar todo a la mediana de los pares", class_="btn-bk"),
               ui.input_action_button("sim_banco", "Volver a los valores del banco", class_="btn-bk")),
    ui.layout_columns(
        tarjeta("Palancas", ui.output_ui("palancas"), clase="bk-simulador"),
        tarjeta("Resultado", ui.output_ui("resultado_simulacion")),
        col_widths=(5, 7),
    ),
    ui.div(tarjeta("Cada palanca por separado", ui.output_ui("tabla_palancas"),
                   sub="ROE del banco si solo esa palanca se llevara a la mediana de los pares."), class_="bk-seccion"),
    value="simulador",
)


def glosario_html() -> str:
    partes = []
    for dimension, lista in textos.glosario().items():
        terminos = "".join(f"<div class='bk-termino'><h4>{escape(i.nombre)}</h4><p class='bk-corto'>{escape(i.corto)}</p>"
                           f"<p class='bk-largo'>{escape(i.formula)}.</p></div>" for i in lista)
        partes.append(f"<div class='bk-glosario-grupo'><h3>{escape(dimension)}</h3><div class='bk-glosario'>{terminos}</div></div>")
    return "".join(partes)


pagina_guia = ui.nav_panel(
    "Guía",
    encabezado("Guía, metodología y fuentes", "Cómo se calcula cada indicador y de dónde salen los datos."),
    ui.layout_columns(
        tarjeta("Metodología", ui.HTML("".join(f"<h4 class='bk-guia-h'>{escape(t)}</h4><p class='bk-texto'>{escape(x)}</p>"
                                               for t, x in textos.METODOLOGIA))),
        ui.div(
            tarjeta("Fuentes", ui.HTML("".join(f"<h4 class='bk-guia-h'><a href='{u}' target='_blank' rel='noopener'>{escape(n)}</a>"
                                               f"</h4><p class='bk-texto'>{escape(d)}</p>" for n, d, u in textos.FUENTES))),
            tarjeta("Limitaciones", ui.HTML("<ul class='bk-texto'>" + "".join(f"<li>{escape(x)}</li>" for x in textos.LIMITACIONES)
                                            + "</ul>")),
        ),
        col_widths=(7, 5),
    ),
    ui.div(tarjeta("Glosario de indicadores", ui.HTML(glosario_html())), class_="bk-seccion"),
    ui.div(tarjeta("Aviso", ui.markdown(f"""
Herramienta de análisis con datos públicos. **No es una calificación de riesgo ni una recomendación.** Balance y
resultados hasta {mes(ULTIMO)}; solvencia de la CMF hasta {mes(METADATOS['ultimo_mes_cmf'] + '-01')}; actualizado el
{METADATOS.get('actualizado', '–')[:10]}.

Código bajo licencia MIT. Los datos pertenecen a sus fuentes. Los gráficos usan [Highcharts](https://www.highcharts.com),
gratuito para uso personal, educativo y sin fines de lucro.
""")), class_="bk-seccion"),
    value="guia",
)

app_ui = ui.page_navbar(
    pagina_resumen, pagina_banco, pagina_comparar, pagina_riesgo, pagina_grupos, pagina_simulador, pagina_guia,
    ui.nav_spacer(),
    ui.nav_control(ui.div(ui.span("Datos a", class_="bk-fecha-etiqueta"),
                          ui.input_select("fecha", None, OPCIONES_MES, selected=f"{ULTIMO:%Y-%m-%d}"), class_="bk-fecha")),
    ui.nav_control(ui.input_dark_mode(id="modo")),
    id="pagina",
    title=MARCA,
    window_title="Benchmark bancario Chile",
    header=ui.TagList(CABEZA, CONTEXTO),
    footer=ui.div(ui.span(f"Balance y resultados hasta {mes(ULTIMO)}."),
                  ui.span("Fuentes: Banco Central de Chile y CMF."), ui.span("Gráficos: Highcharts."),
                  ui.span("No es una recomendación."), class_="bk-pie"),
    lang="es",
    fillable=False,
)


# --- Servidor ---------------------------------------------------------------------------


def server(input, output, session):
    @reactive.calc
    def fecha() -> pd.Timestamp:
        req(input.fecha())
        return pd.Timestamp(input.fecha())

    @reactive.calc
    def disponibles() -> list[str]:
        return bancos_en(fecha(), input.excluir())

    @reactive.effect
    def _bancos_del_mes():
        opciones = {b: NOMBRES[b] for b in bancos_en(fecha())}
        with reactive.isolate():
            actual = input.banco()
            propios = input.pares_propios()
        seleccion = actual if actual in opciones else ("BDCH" if "BDCH" in opciones else next(iter(opciones)))
        ui.update_select("banco", choices=opciones, selected=seleccion)
        ui.update_selectize("pares_propios", choices=opciones, selected=[p for p in propios if p in opciones])

    @reactive.calc
    def banco() -> str:
        b = input.banco()
        req(b in ACTIVOS.columns)
        return b

    @reactive.calc
    def modelo_negocio() -> pd.DataFrame:
        return ag.matriz_modelo(T, fecha(), disponibles(), list(ag.VARIABLES_MODELO))

    @reactive.calc
    def pares() -> list[str]:
        b, lista = banco(), disponibles()
        modo = input.modo_pares()
        if modo == "todos":
            elegidos = [x for x in lista if x != b]
        elif modo == "parecidos":
            datos = modelo_negocio()
            elegidos = list(ag.vecinos(ag.estandarizar(datos), b, 5).index) if b in datos.index else []
        elif modo == "propios":
            elegidos = [x for x in input.pares_propios() if x in bancos_en(fecha()) and x != b]
        else:
            elegidos = [x for x in lista if SEGMENTO.get(x) == SEGMENTO.get(b) and x != b]
        return elegidos

    @reactive.calc
    def resumen_banco() -> pd.DataFrame:
        return ind.resumen_pares(T, fecha(), banco(), pares())

    @render.ui
    def contexto_pares():
        lista = pares()
        if not lista:
            return ui.div(ui.span("Sin pares con datos en este mes: elige otro grupo.", class_="bk-tenue"),
                          class_="bk-contexto-item")
        return ui.div(ui.span(f"{len(lista)} pares: " + ", ".join(NOMBRES[p] for p in lista), class_="bk-tenue"),
                      class_="bk-contexto-item bk-contexto-lista")

    # --- Resumen -------------------------------------------------------------------------

    @render.ui
    def aviso_resumen():
        return ui.span(f"Datos de {mes(fecha())}", class_="bk-aviso-fecha")

    @render.ui
    def kpis_sistema():
        f = fecha()
        tarjetas = []
        for clave in ["activos", "crecimiento_colocaciones", "roe", "eficiencia", "costo_riesgo", "mora90", "solvencia"]:
            indicador = ind.POR_CLAVE[clave]
            serie = T[clave][SISTEMA].loc[:f].dropna()
            if serie.empty:
                continue
            actual = serie.iloc[-1]
            antes = serie.loc[:serie.index[-1] - pd.DateOffset(months=12)]
            cambio = actual - antes.iloc[-1] if len(antes) else np.nan
            if clave == "activos":
                texto = ui.HTML(f"${num(actual / 1_000_000, 1)}<small>billones</small>")
                pie = (f"{con_signo(T['crecimiento_activos'][SISTEMA].get(serie.index[-1]), 1, '%')} real en 12 meses")
            else:
                texto = valor(actual, indicador.unidad, indicador.decimales)
                pie = delta(cambio, indicador.unidad, indicador.decimales, indicador.mejor) + " en 12 meses"
            if serie.index[-1] != f:
                pie += f" · dato de {mes_corto(serie.index[-1])}"
            tarjetas.append(kpi(ETIQUETA_CORTA.get(clave, indicador.nombre) if clave != "activos" else "Activos del sistema",
                                texto, pie,
                                hc.grafico(hc.sparkline(serie.loc[f - pd.DateOffset(years=5):], indicador.nombre,
                                                        "" if clave == "activos" else "%"), alto=46)))
        hhi = ind.herfindahl(T["cuota_activos"]).loc[:f].dropna()
        cambio_hhi = hhi.iloc[-1] - hhi.iloc[-13]
        tarjetas.append(kpi("Concentración (HHI)", num(hhi.iloc[-1], 0),
                            delta(cambio_hhi, "", 0, "bajo", con_signo(cambio_hhi, 0, " puntos")) + " en 12 meses",
                            hc.grafico(hc.sparkline(hhi.loc[f - pd.DateOffset(years=5):], "HHI"), alto=46)))
        return ui.div(*tarjetas, class_="bk-kpis bk-compactas")

    @render.ui
    def lectura_sistema():
        frases = textos.lectura_sistema(T, fecha())
        frases += textos.cambios_destacados(T, fecha(), bancos_en(fecha(), True), NOMBRES,
                                            ["roe", "cuota_colocaciones"], n=2)
        return ui.HTML(vistas.lectura(frases))

    @render.ui
    def mapa_participacion():
        cuotas = T["cuota_activos"].loc[fecha()].drop(SISTEMA, errors="ignore").dropna()
        cuotas = cuotas[cuotas > 0].sort_values(ascending=False)
        datos = [{"name": NOMBRES.get(b, b), "value": round(float(v), 2),
                  "color": COLOR_SEGMENTO.get(SEGMENTO.get(b), "@par")} for b, v in cuotas.items()]
        return hc.grafico(hc.treemap(datos), alto=560)

    @render.ui
    def tablero():
        f, lista = fecha(), bancos_en(fecha(), input.excluir())
        orden = input.tablero_orden()
        if orden == "roe":
            lista = list(ind.corte(T["roe"], f, lista).sort_values(ascending=False).index) + \
                [b for b in lista if b not in ind.corte(T["roe"], f, lista).dropna().index]
        celdas, textos_celdas = [], []
        for b in lista:
            fila_c, fila_t = [], []
            for clave in TABLERO:
                indicador = ind.POR_CLAVE[clave]
                valores = ind.corte(T[clave], f, lista)
                v = valores.get(b, np.nan)
                p = ind.percentil(valores, b, indicador.mejor) if indicador.mejor else np.nan
                fila_c.append(p if indicador.mejor else (50.0 if not vacio(v) else np.nan))
                fila_t.append(valor(v, indicador.unidad, indicador.decimales).replace(" veces", "×") if not vacio(v) else "–")
            celdas.append(fila_c)
            textos_celdas.append(fila_t)
        columnas = [ind.POR_CLAVE[c].nombre for c in TABLERO]
        opciones = hc.mapa_calor(columnas, [NOMBRES[b] for b in lista], celdas, textos_celdas)
        return hc.grafico(opciones, alto=max(320, 34 * len(lista) + 110))

    @render.ui
    def evolucion_sistema():
        clave = input.ind_sistema()
        indicador = ind.POR_CLAVE[clave]
        tabla = T[clave]
        bancos = [b for b in tabla.columns if b != SISTEMA and b not in SUCURSALES]
        p25, p75 = tabla[bancos].quantile(0.25, axis=1), tabla[bancos].quantile(0.75, axis=1)
        mediana = tabla[bancos].median(axis=1)
        series = [{"name": "Sistema", "data": hc.puntos(tabla[SISTEMA]), "color": "@tinta", "lineWidth": 2.4},
                  {"name": "Mediana de los bancos", "data": hc.puntos(mediana), "color": "@par", "dashStyle": "Dash"}]
        if clave == "activos":
            series = series[:1]
        opciones = hc.historia(series, indicador.unidad, indicador.decimales, "10A",
                               bandas=[hc.banda("Rango intercuartil de los bancos", p25, p75)] if clave != "activos" else None)
        return hc.grafico(opciones, alto=340, tipo="stock")

    @render.ui
    def concentracion():
        series = [{"name": "Activos", "data": hc.puntos(ind.herfindahl(T["cuota_activos"]), 1)},
                  {"name": "Colocaciones", "data": hc.puntos(ind.herfindahl(T["cuota_colocaciones"]), 1)},
                  {"name": "Depósitos", "data": hc.puntos(ind.herfindahl(T["cuota_depositos"]), 1)}]
        opciones = hc.historia(series, "", 0, "Todo", navegador=False)
        return hc.grafico(opciones, alto=340, tipo="stock")

    # --- Ficha del banco -----------------------------------------------------------------

    @render.ui
    def encabezado_banco():
        b, f = banco(), fecha()
        cuota = ind.corte(T["cuota_activos"], f, [b]).get(b, np.nan)
        chips = [ui.span(SEGMENTO.get(b, ""), class_="bk-chip"),
                 ui.span(f"{pct(cuota, 1)} de los activos del sistema", class_="bk-chip banco"),
                 ui.span(monto(ACTIVOS.loc[f, b]) + " en activos", class_="bk-chip")]
        nota = ui.p(NOTAS[b], class_="bk-nota") if b in NOTAS else None
        return ui.div(
            ui.div(ui.div(ui.h1(NOMBRES[b], class_="bk-h1"), *chips, class_="bk-banco-titulo"),
                   ui.p(f"Comparado con {len(pares())} pares a {mes(f)}.", class_="bk-sub"), nota),
            class_="bk-encabezado")

    @render.ui
    def kpis_banco():
        b, f, resumen = banco(), fecha(), resumen_banco()
        tarjetas = []
        for clave in KPI_BANCO:
            indicador = ind.POR_CLAVE[clave]
            fila = resumen.loc[clave]
            serie = T[clave][b].loc[f - pd.DateOffset(years=5):f].dropna()
            dif = fila["banco"] - fila["mediana"] if not (vacio(fila["banco"]) or vacio(fila["mediana"])) else np.nan
            pie = (delta(dif, indicador.unidad, indicador.decimales, indicador.mejor) + " frente a la mediana "
                   + vistas.insignia(fila["percentil"], indicador.mejor))
            tarjetas.append(kpi(ETIQUETA_CORTA.get(clave, indicador.nombre),
                                valor(fila["banco"], indicador.unidad, indicador.decimales), pie,
                                hc.grafico(hc.sparkline(serie, indicador.nombre, "%"), alto=46) if len(serie) > 2 else None))
        return ui.div(*tarjetas, class_="bk-kpis bk-compactas")

    @render.ui
    def radar():
        resumen = resumen_banco()
        puntajes = []
        for dimension in RADAR:
            filas = resumen[(resumen["dimension"] == dimension) & resumen["mejor"].notna()]
            puntajes.append(float(filas["percentil"].mean()) if filas["percentil"].notna().any() else None)
        opciones = hc.radar(RADAR, [
            {"name": NOMBRES[banco()], "data": puntajes, "color": "@banco", "type": "area", "fillOpacity": 0.15},
            {"name": "Mediana de los pares", "data": [50] * len(RADAR), "color": "@par", "dashStyle": "Dash"}])
        return hc.grafico(opciones, alto=340)

    @render.ui
    def diagnostico():
        d = textos.diagnostico(resumen_banco(), NOMBRES[banco()])
        return ui.layout_columns(
            ui.div(ui.h4("Fortalezas", class_="bk-guia-h"), ui.HTML(vistas.lista_diagnostico(d["fortalezas"], "fortalezas"))),
            ui.div(ui.h4("Debilidades", class_="bk-guia-h"), ui.HTML(vistas.lista_diagnostico(d["debilidades"], "debilidades"))),
            col_widths=(6, 6))

    def componentes_arbol(bancos: list[str]) -> pd.DataFrame:
        partes = [c for c in ARBOL if c not in ("ROA", "Apalancamiento")]
        return pd.DataFrame({c: ind.corte(ARBOL[c], fecha(), bancos) for c in partes})

    @render.ui
    def arbol():
        b = banco()
        tabla = componentes_arbol([b] + pares())
        req(b in tabla.index)
        propio = tabla.loc[b].to_dict()
        medianas = tabla.drop(b).median().to_dict() if len(tabla) > 1 else None
        return hc.grafico(hc.cascada(propio, "ROA", 2, medianas), alto=360)

    @render.ui
    def brecha_roe():
        if not pares():
            return vacio_msg("Sin pares para comparar.")
        brecha = ind.descomponer_brecha_roe(ARBOL, fecha(), banco(), pares()).dropna()
        req(len(brecha))
        orden = brecha.reindex(list(brecha.index))
        opciones = hc.ranking(list(orden.index), list(orden.values), None, "%", 2, nombre_serie="Aporte al ROE")
        opciones["series"][0]["data"] = [{"y": round(float(v), 3), "color": "@sube" if v >= 0 else "@baja"} for v in orden.values]
        opciones["plotOptions"]["series"]["dataLabels"]["format"] = "{point.y:+,.2f} pp"
        opciones["tooltip"]["valueSuffix"] = " pp"
        total = brecha.sum()
        pie = f"Suma: {con_signo(total, 2, ' pp')} de ROE frente a un banco con los componentes medianos de los pares."
        return ui.TagList(hc.grafico(opciones, alto=330), ui.p(pie, class_="bk-tenue"))

    @render.ui
    def evolucion_banco():
        clave = input.ind_banco()
        indicador = ind.POR_CLAVE[clave]
        tabla, b, grupo = T[clave], banco(), [p for p in pares() if p in T[clave].columns]
        series = [{"name": NOMBRES[b], "data": hc.puntos(tabla[b]), "color": "@banco", "lineWidth": 2.6, "zIndex": 3}]
        bandas = None
        if grupo:
            series.append({"name": "Mediana de los pares", "data": hc.puntos(tabla[grupo].median(axis=1)), "color": "@par",
                           "dashStyle": "Dash"})
            if len(grupo) >= 3:
                bandas = [hc.banda("Rango de los pares (p25 a p75)", tabla[grupo].quantile(0.25, axis=1),
                                   tabla[grupo].quantile(0.75, axis=1))]
        if clave != "activos":
            series.append({"name": "Sistema", "data": hc.puntos(tabla[SISTEMA]), "color": "@tinta", "dashStyle": "ShortDot",
                           "lineWidth": 1.5})
        return hc.grafico(hc.historia(series, indicador.unidad, indicador.decimales, "5A", bandas=bandas), alto=360, tipo="stock")

    def suma_partidas(partidas: list[str], bancos: list[str]) -> pd.Series:
        f = fecha()
        return pd.Series({p: CRUDO[p].loc[f, [b for b in bancos if b in CRUDO[p].columns]].sum(min_count=1)
                          if p in CRUDO and f in CRUDO[p].index else np.nan for p in partidas})

    @render.ui
    def estructura():
        b = banco()
        grupos = {NOMBRES[b]: [b], "Pares": pares(), "Sistema": [SISTEMA]}
        activos, pasivos = {}, {}
        for etiqueta, bancos in grupos.items():
            if not bancos:
                continue
            s = suma_partidas(["TAC", "COL", "IFD", "TPA", "DTO", "OCB", "IFDE", "IFCR", "TPAT"], bancos)
            total = s["TAC"]
            activos[etiqueta] = {"Colocaciones": s["COL"], "Inversiones en deuda": s["IFD"],
                                 "Otros activos": total - s["COL"] - s["IFD"]}
            otros = s["TPA"] - s["DTO"] - s["OCB"] - s["IFDE"] - s["IFCR"]
            pasivos[etiqueta] = {"Depósitos": s["DTO"], "Bonos emitidos": s["IFDE"], "Capital regulatorio emitido": s["IFCR"],
                                 "Obligaciones con bancos": s["OCB"], "Otros pasivos": otros, "Patrimonio": s["TPAT"]}
            activos[etiqueta] = {k: 100 * v / total for k, v in activos[etiqueta].items()}
            pasivos[etiqueta] = {k: 100 * v / total for k, v in pasivos[etiqueta].items()}
        categorias = [f"{e} · activos" for e in activos] + [f"{e} · pasivos y patrimonio" for e in pasivos]
        nombres_series = list(next(iter(activos.values())).keys()) + list(next(iter(pasivos.values())).keys())
        series = []
        for k, nombre in enumerate(nombres_series):
            datos = [round(activos[e].get(nombre, 0), 2) if nombre in activos[e] else None for e in activos]
            datos += [round(pasivos[e].get(nombre, 0), 2) if nombre in pasivos[e] else None for e in pasivos]
            series.append({"name": nombre, "data": datos, "color": hc.PALETA[k % 8]})
        return hc.grafico(hc.barras_apiladas(categorias, series), alto=360)

    @render.ui
    def mezcla():
        b = banco()
        grupos = {NOMBRES[b]: [b], "Pares": pares(), "Sistema": [SISTEMA]}
        nombres = {"COMBI": "Comerciales y comercio exterior", "CONBI": "Consumo", "VIVBI": "Vivienda"}
        filas = {}
        for etiqueta, bancos in grupos.items():
            if not bancos:
                continue
            s = suma_partidas(list(nombres) + ["CMXBI", "CTOBI"], bancos)
            s["COMBI"] = np.nansum([s["COMBI"], s["CMXBI"]])
            filas[etiqueta] = {nombres[p]: 100 * s[p] / s["CTOBI"] for p in nombres}
        series = [{"name": n, "data": [round(filas[e][n], 2) for e in filas]} for n in nombres.values()]
        return hc.grafico(hc.barras_apiladas(list(filas), series), alto=360)

    @render.ui
    def tabla_banco():
        return ui.HTML(vistas.tabla_pares(resumen_banco(), NOMBRES[banco()]))

    @render.download(filename=lambda: f"benchmark_{banco()}_{fecha():%Y-%m}.csv")
    def descargar_banco():
        tabla = resumen_banco().drop(columns=["mejor"])
        yield tabla.to_csv(sep=";", decimal=",", encoding="utf-8")

    # --- Comparar ------------------------------------------------------------------------

    @reactive.calc
    def universo() -> list[str]:
        return [banco()] + pares() if input.universo() == "grupo" else disponibles()

    @render.ui
    def ranking():
        clave = input.ind_ranking()
        indicador = ind.POR_CLAVE[clave]
        valores = ind.corte(T[clave], fecha(), universo()).dropna()
        req(len(valores))
        valores = valores.sort_values(ascending=indicador.mejor == "bajo")
        referencias = [("Mediana", float(valores.median()))]
        sistema = ind.corte(T[clave], fecha(), [SISTEMA]).get(SISTEMA, np.nan)
        if clave not in ("activos",) and np.isfinite(sistema):
            referencias.append(("Sistema", float(sistema)))
        nombres = [NOMBRES[b] for b in valores.index]
        opciones = hc.ranking(nombres, list(valores.values), NOMBRES[banco()], indicador.unidad, indicador.decimales,
                              referencias, indicador.nombre)
        return hc.grafico(opciones, alto=max(300, 30 * len(valores) + 70))

    @render.ui
    def dispersion():
        cx, cy = ind.POR_CLAVE[input.eje_x()], ind.POR_CLAVE[input.eje_y()]
        bancos = universo()
        x, y = ind.corte(T[cx.clave], fecha(), bancos), ind.corte(T[cy.clave], fecha(), bancos)
        tam = ind.corte(ACTIVOS, fecha(), bancos)
        datos = pd.DataFrame({"x": x, "y": y, "z": tam}).dropna()
        req(len(datos))
        puntos_ = [{"x": round(float(f.x), 3), "y": round(float(f.y), 3), "z": float(f.z), "name": NOMBRES[i],
                    "color": "@banco" if i == banco() else COLOR_SEGMENTO.get(SEGMENTO.get(i), "@par")}
                   for i, f in datos.iterrows()]
        opciones = hc.dispersion(puntos_, (cx.nombre, cx.unidad), (cy.nombre, cy.unidad),
                                 (float(datos["x"].median()), float(datos["y"].median())))
        return hc.grafico(opciones, alto=420)

    @render.ui
    def evolucion_comparar():
        clave = input.ind_ranking()
        indicador = ind.POR_CLAVE[clave]
        series = []
        for k, b in enumerate(universo()):
            if b not in T[clave].columns:
                continue
            serie = {"name": NOMBRES[b], "data": hc.puntos(T[clave][b])}
            serie.update({"color": "@banco", "lineWidth": 2.6, "zIndex": 3} if b == banco()
                         else {"color": hc.PALETA[(k - 1) % 8] if b != banco() else "@banco", "lineWidth": 1.4})
            series.append(serie)
        if clave != "activos":
            series.append({"name": "Sistema", "data": hc.puntos(T[clave][SISTEMA]), "color": "@tinta",
                           "dashStyle": "ShortDot", "lineWidth": 1.5})
        return hc.grafico(hc.historia(series, indicador.unidad, indicador.decimales, "5A"), alto=400, tipo="stock")

    @reactive.calc
    def tabla_indicadores() -> pd.DataFrame:
        bancos = universo() + [SISTEMA]
        tabla = pd.DataFrame({i.nombre: ind.corte(T[i.clave], fecha(), bancos) for i in ind.INDICADORES})
        tabla.index = [NOMBRES[b] for b in tabla.index]
        return tabla

    @render.ui
    def tabla_comparar():
        tabla = tabla_indicadores()
        claves = ["cuota_activos", "roe", "roa", "margen", "eficiencia", "costo_riesgo", "mora90", "solvencia",
                  "patrimonio_activos", "colocaciones_depositos", "crecimiento_colocaciones"]
        columnas = [ind.POR_CLAVE[c].nombre for c in claves]
        formatos = {ind.POR_CLAVE[c].nombre: (lambda v, i=ind.POR_CLAVE[c]: valor(v, i.unidad, i.decimales)) for c in claves}
        return ui.HTML(vistas.tabla_simple(tabla[columnas], formatos, resaltar=NOMBRES[banco()]))

    @render.download(filename=lambda: f"benchmark_comparacion_{fecha():%Y-%m}.csv")
    def descargar_comparar():
        yield tabla_indicadores().to_csv(sep=";", decimal=",", encoding="utf-8")

    # --- Riesgo y solvencia --------------------------------------------------------------

    @render.ui
    def aviso_cmf():
        ultimo = T["solvencia"][SISTEMA].dropna().index.max()
        return ui.span(f"Indicadores de la CMF desde fines de 2021; el último dato de solvencia es de {mes(ultimo)}.",
                       class_="bk-aviso-fecha")

    @render.ui
    def kpis_riesgo():
        f = fecha()
        tarjetas = []
        for clave in ["mora90", "deteriorada", "provisiones", "cobertura", "solvencia", "capital_basico"]:
            indicador = ind.POR_CLAVE[clave]
            serie = T[clave][SISTEMA].loc[:f].dropna()
            if serie.empty:
                tarjetas.append(kpi(ETIQUETA_CORTA.get(clave, indicador.nombre), "–", "sin datos para este mes"))
                continue
            antes = serie.loc[:serie.index[-1] - pd.DateOffset(months=12)]
            cambio = serie.iloc[-1] - antes.iloc[-1] if len(antes) else np.nan
            pie = delta(cambio, indicador.unidad, indicador.decimales, indicador.mejor) + f" en 12 meses · {mes_corto(serie.index[-1])}"
            tarjetas.append(kpi(ETIQUETA_CORTA.get(clave, indicador.nombre), valor(serie.iloc[-1], indicador.unidad, indicador.decimales),
                                pie, hc.grafico(hc.sparkline(serie, indicador.nombre, "%"), alto=46)))
        return ui.div(*tarjetas, class_="bk-kpis bk-compactas")

    @render.ui
    def mapa_riesgo():
        medida = input.medida_riesgo()
        bancos = [b for b in disponibles() if b in T[medida].columns]
        mejor = "bajo" if medida != "provisiones" else None
        celdas, textos_c, filas = [], [], []
        for b in bancos:
            fila_c, fila_t, alguno = [], [], False
            for sufijo in CARTERAS.values():
                tabla = CRUDO.get(medida + sufijo) if sufijo else T[medida]
                if tabla is None:
                    fila_c.append(None)
                    fila_t.append("–")
                    continue
                valores = ind.corte(tabla, fecha(), bancos)
                v = valores.get(b, np.nan)
                alguno = alguno or not vacio(v)
                fila_c.append(ind.percentil(valores, b, mejor) if mejor else (50.0 if not vacio(v) else None))
                fila_t.append(pct(v, 2) if not vacio(v) else "–")
            if alguno:
                filas.append(NOMBRES[b])
                celdas.append(fila_c)
                textos_c.append(fila_t)
        if not filas:
            return vacio_msg("La CMF publica estos indicadores desde 2021: elige un mes más reciente.")
        opciones = hc.mapa_calor(list(CARTERAS), filas, celdas, textos_c,
                                 "percentil (azul, menor)" if mejor else "valor")
        return hc.grafico(opciones, alto=max(300, 32 * len(filas) + 110))

    @render.ui
    def cobertura():
        bancos = disponibles()
        mora, prov = ind.corte(T["mora90"], fecha(), bancos), ind.corte(T["provisiones"], fecha(), bancos)
        tam = ind.corte(T["activos"], fecha(), bancos)
        datos = pd.DataFrame({"x": mora, "y": prov, "z": tam}).dropna()
        if datos.empty:
            return vacio_msg("Sin datos de la CMF para este mes.")
        puntos_ = [{"x": round(float(f.x), 3), "y": round(float(f.y), 3), "z": float(f.z), "name": NOMBRES[i],
                    "color": "@banco" if i == banco() else COLOR_SEGMENTO.get(SEGMENTO.get(i), "@par")}
                   for i, f in datos.iterrows()]
        opciones = hc.dispersion(puntos_, ("Morosidad de 90 días o más", "%"), ("Provisiones sobre colocaciones", "%"))
        tope = float(max(datos["x"].max(), datos["y"].max())) * 1.05
        opciones["series"].append({"type": "line", "name": "Provisiones = morosidad", "data": [[0, 0], [tope, tope]],
                                   "color": "@eje", "dashStyle": "Dash", "enableMouseTracking": False,
                                   "marker": {"enabled": False}, "dataLabels": {"enabled": False}})
        return hc.grafico(opciones, alto=380)

    @render.ui
    def solvencia_ranking():
        medida = input.medida_solvencia()
        tabla = T.get(medida, CRUDO.get(medida))
        valores = ind.corte(tabla, fecha(), disponibles()).dropna().sort_values(ascending=False)
        if valores.empty:
            return vacio_msg("La CMF publica la solvencia de Basilea III desde fines de 2021.")
        referencias = [("Mínimo legal 8%", 8.0), ("Con colchón de conservación 10,5%", 10.5)]
        opciones = hc.ranking([NOMBRES[b] for b in valores.index], list(valores.values), NOMBRES[banco()], "%", 1, referencias)
        return hc.grafico(opciones, alto=max(300, 30 * len(valores) + 70))

    @render.ui
    def solvencia_tiempo():
        medida = input.medida_solvencia()
        tabla = T.get(medida, CRUDO.get(medida))
        b, grupo = banco(), [p for p in pares() if p in tabla.columns]
        series = [{"name": NOMBRES[b], "data": hc.puntos(tabla[b]) if b in tabla else [], "color": "@banco", "lineWidth": 2.6}]
        if grupo:
            series.append({"name": "Mediana de los pares", "data": hc.puntos(tabla[grupo].median(axis=1)), "color": "@par",
                           "dashStyle": "Dash"})
        series.append({"name": "Sistema", "data": hc.puntos(tabla[SISTEMA]), "color": "@tinta", "dashStyle": "ShortDot"})
        lineas = [{"value": 10.5, "color": "@baja", "dashStyle": "Dash", "width": 1,
                   "label": {"text": "10,5%", "style": {"color": "@tinta-3"}}}]
        return hc.grafico(hc.historia(series, "%", 1, "Todo", navegador=False, lineas=lineas), alto=360, tipo="stock")

    @render.ui
    def liquidez():
        medida = input.medida_liquidez()
        g = lambda e: CRUDO.get(f"{medida}_{e}", pd.DataFrame()).get(SISTEMA, pd.Series(dtype=float))  # noqa: E731
        if g("p50").empty:
            return vacio_msg("Sin datos de liquidez de la CMF.")
        series = [{"name": "Mediana", "data": hc.puntos(g("p50")), "color": "@s1", "lineWidth": 2.4},
                  {"name": "Promedio ponderado", "data": hc.puntos(g("pp")), "color": "@tinta", "dashStyle": "Dash"}]
        bandas = [hc.banda("Rango intercuartil", g("p25"), g("p75"), "@s1")]
        lineas = [{"value": 100, "color": "@baja", "dashStyle": "Dash", "width": 1,
                   "label": {"text": "Mínimo 100%", "style": {"color": "@tinta-3"}}}]
        opciones = hc.historia(series, "%", 0, "Todo", navegador=False, bandas=bandas, lineas=lineas)
        opciones["yAxis"]["softMin"] = 90  # que se vea el mínimo regulatorio de 100%
        return hc.grafico(opciones, alto=340, tipo="stock")

    # --- Grupos --------------------------------------------------------------------------

    @reactive.calc
    def agrupacion() -> dict:
        variables = list(input.variables_grupos())
        req(len(variables) >= 2)
        datos = ag.matriz_modelo(T, fecha(), disponibles(), variables)
        req(len(datos) >= 6)
        z = ag.estandarizar(datos)
        evaluacion = ag.evaluar_k(z, range(2, min(8, len(z))))
        candidatos = evaluacion.loc[evaluacion.index >= 3, "silueta"]  # con dos grupos se pierde casi todo el detalle
        if input.k_grupos() == "auto":
            k = int(candidatos.idxmax()) if len(candidatos) else int(evaluacion["silueta"].idxmax())
        else:
            k = int(input.k_grupos())
        k = min(k, len(z) - 1)
        modelo = ag.kmeans(z, k)
        return {"datos": datos, "z": z, "evaluacion": evaluacion, "k": k, "modelo": modelo,
                "cp": ag.componentes_principales(z, 2)}

    @render.ui
    def mapa_grupos():
        a = agrupacion()
        puntajes, etiquetas, cp = a["cp"]["puntajes"], a["modelo"]["etiquetas"], a["cp"]
        series = []
        for g in sorted(etiquetas.unique()):
            miembros = etiquetas[etiquetas == g].index
            datos = [{"x": round(float(puntajes.loc[b, "CP1"]), 3), "y": round(float(puntajes.loc[b, "CP2"]), 3),
                      "name": NOMBRES[b],
                      "marker": {"radius": 9, "lineColor": "@banco", "lineWidth": 3} if b == banco() else {}}
                     for b in miembros]
            series.append({"name": f"Grupo {g + 1}", "data": datos, "color": hc.PALETA[g]})
        cargas = cp["cargas"]
        principales = {c: cargas[c].abs().sort_values(ascending=False).index[:2] for c in cargas}
        eje = lambda c: f"{c} ({pct(100 * cp['varianza'][c], 0)}): " + ", ".join(  # noqa: E731
            f"{'+' if cargas.loc[v, c] > 0 else '−'}{ag.VARIABLES_MODELO[v].split(' (')[0].lower()}" for v in principales[c])
        opciones = {
            "chart": {"type": "scatter", "zooming": {"type": "xy"}},
            "xAxis": {"title": {"text": eje("CP1")}, "gridLineWidth": 1, "crosshair": False},
            "yAxis": {"title": {"text": eje("CP2")}},
            "legend": {"enabled": True},
            "tooltip": {"shared": False, "headerFormat": "", "pointFormat": "<b>{point.name}</b> · {series.name}"},
            "plotOptions": {"scatter": {"marker": {"radius": 6}, "dataLabels": {"enabled": True, "format": "{point.name}",
                                                                                 "style": {"fontSize": "11px"}}}},
            "series": series,
        }
        return hc.grafico(opciones, alto=430)

    @render.ui
    def silueta():
        e = agrupacion()["evaluacion"]
        opciones = hc.lineas_categorias(list(e.index), [
            {"name": "Silueta promedio", "data": [round(v, 3) for v in e["silueta"]], "titulo": "silueta",
             "formato": "{value:,.2f}"},
            {"name": "Inercia", "data": [round(v, 1) for v in e["inercia"]], "titulo": "inercia", "dashStyle": "Dash",
             "formato": "{value:,.0f}"}],
            eje="número de grupos")
        k = agrupacion()["k"]
        posicion = list(e.index).index(k) if k in e.index else -1
        opciones["xAxis"]["plotBands"] = [{"from": posicion - 0.4, "to": posicion + 0.4, "color": "@acento-suave"}]
        return ui.TagList(hc.grafico(opciones, alto=300),
                          ui.p(f"Se usan {k} grupos" + (", el número con la silueta más alta desde tres grupos: con dos "
                                                         "se pierde casi todo el detalle." if input.k_grupos() == "auto"
                                                         else ", elegidos a mano."), class_="bk-tenue"))

    @render.ui
    def perfil_grupos():
        a = agrupacion()
        etiquetas, datos = a["modelo"]["etiquetas"], a["datos"]
        resultado = pd.DataFrame({c: ind.corte(T[c], fecha(), list(datos.index))
                                  for c in ["roe", "eficiencia", "costo_riesgo", "mora90", "solvencia"]})
        filas = []
        for g in sorted(etiquetas.unique()):
            miembros = etiquetas[etiquetas == g].index
            fila = {"Bancos": ", ".join(NOMBRES[b] for b in miembros)}
            for v in datos.columns:
                mediana = datos.loc[miembros, v].median()
                fila[ag.VARIABLES_MODELO[v].split(" (")[0]] = (monto(10 ** mediana) if v == "log_activos" else pct(mediana, 1))
            for c in resultado.columns:
                fila[ind.POR_CLAVE[c].nombre] = valor(resultado.loc[miembros, c].median(), "%", ind.POR_CLAVE[c].decimales)
            filas.append(pd.Series(fila, name=f"Grupo {g + 1}"))
        tabla = pd.DataFrame(filas)
        miembros = "".join(f"<li><b>{escape(g)}:</b> {escape(b)}</li>" for g, b in tabla["Bancos"].items())
        traspuesta = tabla.drop(columns="Bancos").T
        return ui.TagList(ui.HTML(f"<ul class='bk-miembros'>{miembros}</ul>"),
                          ui.HTML(vistas.tabla_simple(traspuesta, {c: (lambda x: x) for c in traspuesta.columns})))

    @render.ui
    def parecidos():
        a = agrupacion()
        b = banco()
        if b not in a["z"].index:
            return vacio_msg("El banco no tiene todas las variables en este mes.")
        cercanos = ag.vecinos(a["z"], b, 6)
        etiquetas = a["modelo"]["etiquetas"]
        tabla = pd.DataFrame({"Distancia": cercanos, "Grupo": [f"Grupo {etiquetas[x] + 1}" for x in cercanos.index],
                              "Segmento": [SEGMENTO.get(x, "") for x in cercanos.index]})
        tabla.index = [NOMBRES[x] for x in tabla.index]
        texto = (f"{NOMBRES[b]} está en el grupo {etiquetas[b] + 1}. Para usar estos bancos como pares, elige "
                 "«Más parecidos» arriba.")
        return ui.TagList(ui.HTML(vistas.tabla_simple(tabla, {"Distancia": lambda v: num(v, 2)})),
                          ui.p(texto, class_="bk-tenue"))

    @render.ui
    def historia_grupos():
        a = agrupacion()
        variables, k = list(a["datos"].columns), a["k"]
        fechas = [pd.Timestamp(f"{anio}-12-01") for anio in range(2010, fecha().year) if pd.Timestamp(f"{anio}-12-01") < fecha()]
        fechas.append(fecha())
        referencia, asignaciones = None, {}
        for f in fechas:
            datos = ag.matriz_modelo(T, f, bancos_en(f, input.excluir()), variables)
            if len(datos) <= k:
                continue
            z = ag.estandarizar(datos)
            modelo = ag.kmeans(z, k, repeticiones=20)
            etiquetas, centros = modelo["etiquetas"], modelo["centros"]
            if referencia is not None:
                mapa = ag.alinear(centros, referencia)
                etiquetas = etiquetas.map(mapa)
                centros = centros.rename(index=mapa).sort_index()
            referencia = centros
            asignaciones[f] = etiquetas
        if not asignaciones:
            return vacio_msg("Sin datos suficientes.")
        tabla = pd.DataFrame(asignaciones)
        tabla = tabla.loc[tabla.notna().sum(axis=1).sort_values(ascending=False).index]
        columnas = [str(f.year) if f.month == 12 else mes_corto(f) for f in tabla.columns]
        datos = [{"x": j, "y": i, "value": int(v), "texto": f"Grupo {int(v) + 1}"}
                 for i, b in enumerate(tabla.index) for j, v in enumerate(tabla.loc[b]) if not pd.isna(v)]
        opciones = {
            "chart": {"type": "heatmap"},
            "xAxis": {"categories": columnas, "opposite": True, "lineWidth": 0, "crosshair": False},
            "yAxis": {"categories": [NOMBRES[b] for b in tabla.index], "reversed": True, "title": {"text": None},
                      "gridLineWidth": 0},
            "colorAxis": {"dataClasses": [{"from": g, "to": g, "color": hc.PALETA[g], "name": f"Grupo {g + 1}"}
                                          for g in range(k)]},
            "legend": {"enabled": True, "align": "left"},
            "tooltip": {"shared": False, "headerFormat": "",
                        "pointFormat": "<b>{series.yAxis.categories.(point.y)}</b>, {series.xAxis.categories.(point.x)}: "
                                       "{point.texto}"},
            "plotOptions": {"heatmap": {"borderColor": "@superficie", "borderWidth": 2}},
            "series": [{"name": "Grupo", "data": datos}],
        }
        return hc.grafico(opciones, alto=max(300, 26 * len(tabla) + 120))

    # --- Simulador -----------------------------------------------------------------------

    @reactive.calc
    def base_simulacion() -> dict:
        b, grupo = banco(), pares()
        tabla = componentes_arbol([b] + grupo)
        apal = ind.corte(ARBOL["Apalancamiento"], fecha(), [b] + grupo)
        req(b in tabla.index and not vacio(apal.get(b)))
        fila = tabla.loc[b]
        antes_impuestos = fila.drop("Impuestos y otros").sum()
        tasa = fila["Impuestos y otros"] / antes_impuestos if antes_impuestos > 0 else 0.0
        valores = {"margen": fila["Margen de intereses"], "comisiones": fila["Comisiones"],
                   "gastos": -fila["Gastos operacionales"], "perdidas": -fila["Pérdidas crediticias"],
                   "apalancamiento": apal[b]}
        otros = fila["Resultado financiero"] + fila["Otros ingresos"]
        medianas = {}
        if len(tabla) > 1:
            pares_t = tabla.drop(b)
            medianas = {"margen": pares_t["Margen de intereses"].median(), "comisiones": pares_t["Comisiones"].median(),
                        "gastos": -pares_t["Gastos operacionales"].median(),
                        "perdidas": -pares_t["Pérdidas crediticias"].median(),
                        "apalancamiento": apal.drop(b, errors="ignore").median()}
        return {"valores": valores, "medianas": medianas, "otros": otros, "tasa": tasa}

    def roe_simulado(v: dict, base: dict) -> tuple[float, float]:
        antes = v["margen"] + v["comisiones"] + base["otros"] - v["gastos"] - v["perdidas"]
        roa = antes * (1 + base["tasa"]) if antes > 0 else antes
        return roa, roa * v["apalancamiento"]

    @render.ui
    def palancas():
        base = base_simulacion()
        controles = []
        for etiqueta, (clave, texto) in PALANCAS.items():
            actual = float(base["valores"][clave])
            mediana = base["medianas"].get(clave)
            extremos = [actual] + ([mediana] if mediana is not None and np.isfinite(mediana) else [])
            if clave == "apalancamiento":
                minimo, maximo, paso = max(1.0, min(extremos) * 0.6), max(extremos) * 1.4, 0.1
            else:
                minimo, maximo, paso = max(0.0, min(extremos) - 1.0), max(extremos) + 1.0, 0.01
            ayuda = f"Banco: {num(actual, 2)}" + (f" · mediana de los pares: {num(mediana, 2)}" if mediana is not None else "")
            controles.append(ui.div(ui.input_slider(f"sim_{clave}", texto, min=round(minimo, 2), max=round(maximo, 2),
                                                    value=round(actual, 2), step=paso, ticks=False, width="100%"),
                                    ui.p(ayuda, class_="bk-tenue"), class_="bk-palanca"))
        return ui.TagList(*controles)

    @reactive.effect
    @reactive.event(input.sim_pares)
    def _a_pares():
        for clave, v in base_simulacion()["medianas"].items():
            if v is not None and np.isfinite(v):
                ui.update_slider(f"sim_{clave}", value=round(float(v), 2))

    @reactive.effect
    @reactive.event(input.sim_banco)
    def _a_banco():
        for clave, v in base_simulacion()["valores"].items():
            ui.update_slider(f"sim_{clave}", value=round(float(v), 2))

    @render.ui
    def resultado_simulacion():
        base = base_simulacion()
        valores = {clave: input[f"sim_{clave}"]() for _, (clave, _) in PALANCAS.items()}
        req(all(v is not None for v in valores.values()))
        roa_base, roe_base = roe_simulado(base["valores"], base)
        roa, roe = roe_simulado(valores, base)
        contribuciones, actual = {}, dict(base["valores"])
        for etiqueta, (clave, _) in PALANCAS.items():
            previo = roe_simulado(actual, base)[1]
            actual[clave] = valores[clave]
            contribuciones[etiqueta] = roe_simulado(actual, base)[1] - previo
        datos = [{"name": "ROE actual", "y": round(roe_base, 2), "color": "@par"}]
        datos += [{"name": e, "y": round(c, 3), "color": "@sube" if c >= 0 else "@baja"} for e, c in contribuciones.items()]
        datos.append({"name": "ROE simulado", "isSum": True, "color": "@banco"})
        opciones = {"chart": {"type": "waterfall"}, "xAxis": {"type": "category", "crosshair": False},
                    "yAxis": {"labels": {"format": "{value:,.0f}%"}},
                    "legend": {"enabled": False}, "tooltip": {"shared": False, "valueDecimals": 2, "valueSuffix": " pp"},
                    "series": [{"name": "ROE", "data": datos,
                                "dataLabels": {"enabled": True, "format": "{point.y:,.1f}", "crop": False, "overflow": "allow"}}]}
        roe_real = ind.corte(T["roe"], fecha(), [banco()]).get(banco(), np.nan)
        return ui.TagList(
            ui.div(ui.span(pct(roe, 1), class_="bk-resultado-sim"), ui.tags.small(f"ROE simulado · ROA {pct(roa, 2)}"),
                   ui.p(f"El ROE actual del banco es {pct(roe_real, 1)}; con estas palancas sería {pct(roe, 1)} "
                        f"({con_signo(roe - roe_base, 1, ' pp')}). Los impuestos se mantienen en la misma proporción "
                        "del resultado.", class_="bk-tenue")),
            hc.grafico(opciones, alto=320))

    @render.ui
    def tabla_palancas():
        base = base_simulacion()
        if not base["medianas"]:
            return vacio_msg("Sin pares para comparar.")
        _, roe_base = roe_simulado(base["valores"], base)
        filas = {}
        for etiqueta, (clave, _) in PALANCAS.items():
            valores = dict(base["valores"])
            valores[clave] = base["medianas"][clave]
            filas[etiqueta] = {"Banco": base["valores"][clave], "Mediana de los pares": base["medianas"][clave],
                               "ROE con la mediana": roe_simulado(valores, base)[1],
                               "Cambio de ROE": roe_simulado(valores, base)[1] - roe_base}
        tabla = pd.DataFrame(filas).T
        return ui.HTML(vistas.tabla_simple(tabla, {"Banco": lambda v: num(v, 2), "Mediana de los pares": lambda v: num(v, 2),
                                                   "ROE con la mediana": lambda v: pct(v, 1),
                                                   "Cambio de ROE": lambda v: con_signo(v, 1, " pp")}))


app = App(app_ui, server, static_assets={"/estatico": RAIZ / "www"})
