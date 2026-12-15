"""Gráficos de Highcharts armados en Python.

Cada gráfico es un diccionario de opciones de Highcharts que viaja como JSON a
``www/benchmark.js``. Los colores se escriben por rol, como ``"@s1"`` (primer color
de la paleta categórica), ``"@banco"`` o ``"@grilla"``, y opcionalmente con
opacidad, como ``"@s1/0.1"``. El navegador los cambia por el color del tema
activo, así los gráficos siguen el modo claro u oscuro sin volver al servidor.
Los formateadores se piden por nombre, como ``"fn:pct1"``, porque el JSON no
lleva funciones.

Convención de color: el banco elegido va siempre en el color de acento
(``@banco``), los pares en gris (``@par``) y el sistema en tinta oscura con línea
punteada. Así el ojo encuentra al banco en cualquier gráfico.
"""

from __future__ import annotations

import json
import math
import uuid
from datetime import date, datetime

import numpy as np
import pandas as pd
from htmltools import HTML

PALETA = [f"@s{k}" for k in range(1, 9)]
BOTONES_RANGO = [
    {"type": "year", "count": 1, "text": "1A"},
    {"type": "year", "count": 3, "text": "3A"},
    {"type": "year", "count": 5, "text": "5A"},
    {"type": "year", "count": 10, "text": "10A"},
    {"type": "all", "text": "Todo"},
]
RANGO = {boton["text"]: k for k, boton in enumerate(BOTONES_RANGO)}
FILA_TOOLTIP = ('<div class="bk-tt-fila"><span class="bk-tt-clave" style="background:{series.color}"></span>'
                '<b>%s</b><span class="bk-tt-nombre">%s</span></div>')


def fila_tooltip(valor: str = "{point.y}", nombre: str = "{series.name}") -> str:
    return FILA_TOOLTIP % (valor, nombre)


def ms(fechas) -> list[int]:
    """Fechas como milisegundos desde 1970, el formato de tiempo de Highcharts."""
    indice = pd.DatetimeIndex(fechas)
    return ((indice - pd.Timestamp("1970-01-01")) // pd.Timedelta(milliseconds=1)).tolist()


def puntos(serie: pd.Series, decimales: int = 4) -> list[list]:
    """Serie de tiempo como pares [milisegundos, valor], sin datos faltantes."""
    serie = serie.dropna()
    return [[t, round(float(v), decimales)] for t, v in zip(ms(serie.index), serie.to_numpy())]


def _limpiar(x):
    """Lleva tipos de numpy y pandas a JSON; NaN e infinitos quedan como null."""
    if isinstance(x, dict):
        return {k: _limpiar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpiar(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(x) else None
    if isinstance(x, (pd.Timestamp, datetime, date)):
        return ms([x])[0]
    return x


def grafico(opciones: dict, alto: int = 320, tipo: str = "chart") -> HTML:
    """Contenedor del gráfico y la llamada que lo dibuja. ``tipo`` es "chart" o "stock"."""
    id_ = "g" + uuid.uuid4().hex[:12]
    texto = json.dumps(_limpiar(opciones), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return HTML(f'<div id="{id_}" class="bk-grafico" style="height:{alto}px" role="figure"></div>'
                f'<script>BK.grafico("{id_}",{texto},"{tipo}");</script>')


def _redondear(v, decimales: int = 4):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) or pd.isna(v) else round(float(v), decimales)


def _formato_eje(unidad: str, decimales: int = 1) -> dict:
    if unidad == "%":
        return {"format": "{value:,.%df}%%" % decimales}
    if unidad == "veces":
        return {"format": "{value:,.1f}×"}
    return {"format": "{value:,.0f}"}


def _sufijo(unidad: str) -> str:
    return {"%": "%", "veces": "×"}.get(unidad, "")


# --- Plantillas -----------------------------------------------------------------------


def historia(series: list[dict], unidad: str = "%", decimales: int = 1, rango: str = "5A", navegador: bool = True,
             bandas: list[dict] | None = None, lineas: list[dict] | None = None) -> dict:
    """Serie mensual con selector de rango y navegador, al estilo de Highcharts Stock.

    ``bandas`` son series ``arearange`` (por ejemplo el rango intercuartil de los pares)
    y ``lineas``, líneas horizontales de referencia como un mínimo regulatorio.
    """
    for k, serie in enumerate(series):
        serie.setdefault("color", PALETA[k % len(PALETA)])
    sufijo = _sufijo(unidad)
    return {
        "chart": {"zooming": {"type": "x"}},
        "rangeSelector": {"selected": RANGO[rango], "buttons": BOTONES_RANGO},
        "navigator": {"enabled": navegador},
        "legend": {"enabled": True},
        "xAxis": {"ordinal": False},
        "yAxis": {"opposite": True, "labels": _formato_eje(unidad, 0 if unidad != "%" else 1),
                  "plotLines": lineas or []},
        "tooltip": {"valueDecimals": decimales, "valueSuffix": sufijo, "xDateFormat": "%B %Y"},
        "plotOptions": {"series": {"showInNavigator": True}, "arearange": {"showInNavigator": False}},
        "series": (bandas or []) + series,
    }


def banda(nombre: str, inferior: pd.Series, superior: pd.Series, color: str = "@par") -> dict:
    """Serie ``arearange`` entre dos series de tiempo, sin línea ni marcadores."""
    datos = pd.concat([inferior, superior], axis=1).dropna()
    return {"type": "arearange", "name": nombre, "color": color, "fillColor": f"{color}/0.22", "lineWidth": 0,
            "enableMouseTracking": True, "zIndex": 0, "marker": {"enabled": False},
            "data": [[t, round(float(a), 4), round(float(b), 4)] for t, (a, b) in zip(ms(datos.index), datos.to_numpy())]}


def ranking(nombres: list[str], valores: list[float], destacado: str | None, unidad: str = "%", decimales: int = 1,
            referencias: list[tuple[str, float]] | None = None, nombre_serie: str = "Valor") -> dict:
    """Barras horizontales ordenadas, con el banco elegido en color y líneas de referencia (sistema, mediana)."""
    sufijo = _sufijo(unidad)
    datos = [{"y": _redondear(v), "color": "@banco" if n == destacado else "@par"} for n, v in zip(nombres, valores)]
    lineas = [{"value": v, "color": "@tinta-2", "width": 1.2, "dashStyle": "Dash", "zIndex": 4,
               "label": {"text": etiqueta, "rotation": 0, "align": "left", "verticalAlign": "top", "x": 4,
                         "y": -6 - 14 * k, "style": {"color": "@tinta-2", "fontSize": "11px"}}}
              for k, (etiqueta, v) in enumerate((referencias or [])) if v is not None and np.isfinite(v)]
    return {
        "chart": {"type": "bar", "marginTop": 16 + 14 * len(lineas)},
        "xAxis": {"categories": nombres, "lineWidth": 0, "tickLength": 0, "crosshair": False,
                  "labels": {"style": {"fontSize": "12px", "color": "@tinta-2"}}},
        "yAxis": {"title": {"text": None}, "labels": _formato_eje(unidad, 0), "plotLines": lineas},
        "legend": {"enabled": False},
        "tooltip": {"shared": False, "valueDecimals": decimales, "valueSuffix": sufijo,
                    "headerFormat": '<div class="bk-tt-titulo">{point.key}</div>'},
        "plotOptions": {"series": {"dataLabels": {"enabled": True, "format": "{point.y:,.%df}%s" % (decimales, sufijo),
                                                  "crop": False, "overflow": "allow"}}},
        "series": [{"name": nombre_serie, "data": datos}],
    }


def dispersion(puntos_: list[dict], eje_x: tuple[str, str], eje_y: tuple[str, str], cortes: tuple[float, float] | None = None,
               burbujas: bool = True) -> dict:
    """Dispersión de bancos: cada punto es un banco, el tamaño son sus activos y las líneas, las medianas.

    ``puntos_`` lleva x, y, z (tamaño), name y color. ``eje_x`` y ``eje_y`` son (nombre, unidad).
    """
    lineas_x, lineas_y = [], []
    if cortes:
        estilo = {"color": "@eje", "width": 1, "dashStyle": "Dash", "zIndex": 2}
        lineas_x = [{"value": cortes[0], **estilo}]
        lineas_y = [{"value": cortes[1], **estilo}]
    return {
        "chart": {"type": "bubble" if burbujas else "scatter", "zooming": {"type": "xy"}},
        "xAxis": {"title": {"text": eje_x[0]}, "labels": _formato_eje(eje_x[1]), "plotLines": lineas_x,
                  "gridLineWidth": 1, "crosshair": False},
        "yAxis": {"title": {"text": eje_y[0]}, "labels": _formato_eje(eje_y[1]), "plotLines": lineas_y},
        "legend": {"enabled": False},
        "tooltip": {"shared": False, "useHTML": True, "headerFormat": "",
                    "pointFormat": ('<div class="bk-tt-titulo">{point.name}</div>'
                                    + fila_tooltip("{point.x:,.2f}%s" % _sufijo(eje_x[1]), eje_x[0])
                                    + fila_tooltip("{point.y:,.2f}%s" % _sufijo(eje_y[1]), eje_y[0]))},
        "plotOptions": {"bubble": {"minSize": 8, "maxSize": 46, "opacity": 0.85, "zMin": 0,
                                   "marker": {"lineColor": "@superficie", "lineWidth": 1.5}},
                        "series": {"dataLabels": {"enabled": True, "format": "{point.name}", "allowOverlap": False,
                                                  "style": {"fontSize": "11px", "fontWeight": "500"},
                                                  "y": -4}}},
        "series": [{"name": "Bancos", "data": puntos_}],
    }


def cascada(componentes: dict, total: str = "ROA", decimales: int = 2, comparacion: dict | None = None) -> dict:
    """Cascada del árbol de rentabilidad: cada componente suma o resta hasta el total.

    Con ``comparacion`` se agrega una serie de puntos con los valores de los pares.
    """
    datos = []
    for nombre, v in componentes.items():
        datos.append({"name": nombre, "y": _redondear(v), "color": "@sube" if (v or 0) >= 0 else "@baja"})
    datos.append({"name": total, "isSum": True, "color": "@banco"})
    series = [{"type": "waterfall", "name": "Banco", "data": datos, "upColor": "@sube",
               "dataLabels": {"enabled": True, "format": "{point.y:,.%df}%%" % decimales, "crop": False,
                              "overflow": "allow"}}]
    if comparacion:
        acumulado, marcas = 0.0, []
        for nombre, v in comparacion.items():
            acumulado += v if np.isfinite(v) else 0.0
            marcas.append({"name": nombre, "y": _redondear(acumulado)})
        marcas.append({"name": total, "y": _redondear(acumulado)})
        series.append({"type": "scatter", "name": "Mediana de los pares, acumulada", "data": marcas,
                       "color": "@tinta", "marker": {"symbol": "diamond", "radius": 5}})
    return {
        "chart": {"type": "waterfall"},
        "xAxis": {"type": "category", "labels": {"style": {"fontSize": "11.5px"}}, "crosshair": False},
        "yAxis": {"labels": {"format": "{value:,.1f}%"},
                  "plotLines": [{"value": 0, "color": "@eje", "width": 1, "zIndex": 3}]},
        "legend": {"enabled": bool(comparacion)},
        "tooltip": {"shared": False, "valueDecimals": decimales, "valueSuffix": "% de los activos"},
        "series": series,
    }


def radar(categorias: list[str], series: list[dict], maximo: float = 100) -> dict:
    """Gráfico polar de percentiles por dimensión: 100 es el mejor de los pares."""
    for k, serie in enumerate(series):
        serie.setdefault("color", PALETA[k])
        serie.setdefault("pointPlacement", "on")
    return {
        "chart": {"polar": True, "type": "line"},
        "pane": {"size": "78%"},
        "xAxis": {"categories": categorias, "tickmarkPlacement": "on", "lineWidth": 0,
                  "labels": {"style": {"fontSize": "11.5px", "color": "@tinta-2"}}},
        "yAxis": {"gridLineInterpolation": "polygon", "lineWidth": 0, "min": 0, "max": maximo, "tickInterval": 25,
                  "labels": {"enabled": False}},
        "legend": {"enabled": True, "align": "center"},
        "tooltip": {"shared": True, "valueDecimals": 0, "valueSuffix": " de 100"},
        "plotOptions": {"series": {"marker": {"enabled": True, "radius": 3}}},
        "series": series,
    }


def mapa_calor(columnas: list[str], filas: list[str], celdas: list[list], textos: list[list[str]] | None = None,
               titulo_color: str = "percentil entre pares") -> dict:
    """Mapa de calor: el color es el percentil (0 peor, 100 mejor) y el texto, el valor del indicador."""
    datos = []
    for i, fila in enumerate(celdas):
        for j, v in enumerate(fila):
            punto = {"x": j, "y": i, "value": _redondear(v, 1)}
            if textos is not None:
                punto["texto"] = textos[i][j]
            datos.append(punto)
    return {
        "chart": {"type": "heatmap", "plotBorderWidth": 0},
        "xAxis": {"categories": columnas, "opposite": True, "lineWidth": 0, "crosshair": False,
                  "labels": {"rotation": -40, "style": {"fontSize": "11px", "color": "@tinta-2"}}},
        "yAxis": {"categories": filas, "reversed": True, "title": {"text": None}, "gridLineWidth": 0,
                  "labels": {"style": {"fontSize": "11.5px", "color": "@tinta-2"}}},
        "colorAxis": {"min": 0, "max": 100, "stops": [[0, "@baja"], [0.5, "@neutro"], [1, "@sube"]]},
        "legend": {"enabled": True, "align": "center", "layout": "horizontal", "verticalAlign": "bottom",
                   "symbolWidth": 260, "symbolHeight": 9, "width": None,
                   "title": {"text": titulo_color, "style": {"fontSize": "11px", "fontWeight": "500"}}},
        "tooltip": {"shared": False, "headerFormat": "",
                    "pointFormat": "<b>{series.yAxis.categories.(point.y)}</b><br>{series.xAxis.categories.(point.x)}: "
                                   "<b>{point.texto}</b><br>percentil {point.value:.0f}"},
        "plotOptions": {"heatmap": {"borderColor": "@superficie", "borderWidth": 2, "nullColor": "@relleno",
                                    "dataLabels": {"enabled": textos is not None, "format": "{point.texto}",
                                                   "style": {"fontSize": "10.5px", "fontWeight": "500",
                                                             "textOutline": "none", "color": "@tinta"}}}},
        "series": [{"name": "Percentil", "data": datos}],
    }


def treemap(datos: list[dict]) -> dict:
    """Participación de mercado como mosaico: el área es la cuota y el color, el segmento."""
    return {
        "series": [{"type": "treemap", "layoutAlgorithm": "squarified", "data": datos, "borderColor": "@superficie",
                    "borderWidth": 2,
                    "dataLabels": {"enabled": True, "format": "{point.name}<br><b>{point.value:,.1f}%</b>",
                                   "style": {"fontSize": "12px", "fontWeight": "500", "textOutline": "none",
                                             "color": "#ffffff"}}}],
        "tooltip": {"shared": False, "headerFormat": "", "pointFormat": "<b>{point.name}</b>: {point.value:,.1f}%"},
        "legend": {"enabled": False},
    }


def barras_apiladas(categorias: list[str], series: list[dict], unidad: str = "%", horizontal: bool = True,
                    porcentaje: bool = True) -> dict:
    """Composición de cada banco (por ejemplo, la mezcla de colocaciones), apilada al 100%."""
    for k, serie in enumerate(series):
        serie.setdefault("color", PALETA[k % len(PALETA)])
    return {
        "chart": {"type": "bar" if horizontal else "column"},
        "xAxis": {"categories": categorias, "lineWidth": 0, "tickLength": 0, "crosshair": False,
                  "labels": {"style": {"fontSize": "12px", "color": "@tinta-2"}}},
        "yAxis": {"max": 100 if porcentaje else None, "labels": _formato_eje(unidad, 0), "reversedStacks": False},
        "legend": {"enabled": True},
        "tooltip": {"shared": True, "valueDecimals": 1, "valueSuffix": _sufijo(unidad)},
        "plotOptions": {"series": {"stacking": "normal", "borderWidth": 0}},
        "series": series,
    }


def lineas_categorias(categorias: list, series: list[dict], unidad: str = "", eje: str = "", decimales: int = 2) -> dict:
    """Líneas sobre categorías, como la silueta o la inercia según el número de grupos."""
    for k, serie in enumerate(series):
        serie.setdefault("color", PALETA[k])
    return {
        "xAxis": {"categories": [str(c) for c in categorias], "title": {"text": eje}, "crosshair": True},
        "yAxis": [{"title": {"text": s.get("titulo")}, "opposite": k > 0,
                   "labels": {"format": s.get("formato", "{value:,.2f}")}} for k, s in enumerate(series)],
        "legend": {"enabled": True},
        "tooltip": {"shared": True, "valueDecimals": decimales},
        "plotOptions": {"series": {"marker": {"enabled": True}}},
        "series": [{k: v for k, v in s.items() if k not in ("titulo", "formato")} | {"yAxis": i}
                   for i, s in enumerate(series)],
    }


def sparkline(serie: pd.Series, nombre: str, sufijo: str = "", decimales: int = 1) -> dict:
    """Mini gráfico de tendencia: línea en el tono de fondo y el último dato en el color de acento."""
    datos = puntos(serie, decimales + 2)
    if datos:
        ultimo = datos.pop()
        datos.append({"x": ultimo[0], "y": ultimo[1], "marker": {"enabled": True, "radius": 3.5, "fillColor": "@banco",
                                                              "lineColor": "@superficie", "lineWidth": 1.5}})
    return {
        "chart": {"type": "area", "margin": [4, 6, 4, 6], "spacing": [0, 0, 0, 0]},
        "xAxis": {"visible": False, "type": "datetime", "crosshair": False},
        "yAxis": {"visible": False, "startOnTick": False, "endOnTick": False},
        "legend": {"enabled": False},
        "exporting": {"enabled": False},
        "accessibility": {"description": f"Tendencia de {nombre}."},
        "tooltip": {"shared": False, "outside": True, "valueDecimals": decimales, "valueSuffix": sufijo,
                    "pointFormat": "<b>{point.y}</b>", "xDateFormat": "%b %Y"},
        "plotOptions": {"series": {"lineWidth": 1.5, "color": "@tinta-3", "fillColor": "@tinta-3/0.08",
                                   "threshold": None, "states": {"hover": {"lineWidth": 1.5}},
                                   "marker": {"enabled": False, "states": {"hover": {"radius": 3}}}}},
        "series": [{"name": nombre, "data": datos}],
    }
