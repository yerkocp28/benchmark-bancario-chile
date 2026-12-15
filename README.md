# Benchmark bancario Chile

Herramienta interactiva para comparar cada banco de Chile con sus pares: rentabilidad, eficiencia, riesgo de crédito,
solvencia, fondeo y modelo de negocio, mes a mes desde 2008, con datos públicos del Banco Central y la CMF.

Está pensada para preguntas de decisión:

- ¿Dónde está mi banco frente a sus pares, y en qué indicadores está en el cuartil peor?
- ¿Qué explica la diferencia de ROE con los pares: el margen, los gastos, el riesgo o el apalancamiento?
- ¿Cuánto ROE ganaría el banco si llevara su eficiencia o su costo de riesgo a la mediana de sus pares?
- ¿Qué bancos tienen un modelo de negocio parecido, y cómo cambió eso desde 2010?

![Resumen del sistema](docs/captura_resumen.png)

## Secciones

| Sección | Qué responde |
|---|---|
| **Resumen** | Tamaño, rentabilidad, riesgo y solvencia del sistema, participación de mercado, concentración y un tablero de todos los bancos coloreado por percentil. |
| **Ficha del banco** | Indicadores frente a la mediana de los pares con su percentil, radar por dimensión, diagnóstico de fortalezas y debilidades, árbol de rentabilidad, descomposición de la brecha de ROE, evolución con la banda de los pares y estructura del balance. |
| **Comparar** | Ranking, dispersión con cuadrantes y evolución de cualquier indicador, y una tabla descargable. |
| **Riesgo y solvencia** | Morosidad de 90 días, cartera deteriorada y provisiones por cartera, cobertura, solvencia frente a los mínimos legales y liquidez del sistema (LCR y NSFR). |
| **Grupos** | Bancos agrupados por modelo de negocio con k-means: mapa de componentes principales, número de grupos por silueta, perfil de cada grupo, bancos más parecidos e historia de los grupos desde 2010. |
| **Simulador** | Cómo cambia el ROE si se mueven el margen, las comisiones, los gastos, las pérdidas crediticias o el apalancamiento, con la mediana de los pares como referencia. |
| **Guía** | Metodología, glosario de indicadores, fuentes y limitaciones. |

Arriba de cada página se elige el mes, el banco y sus pares: los de su segmento, todos los bancos, los cinco más
parecidos por modelo de negocio o una lista propia.

![Ficha del banco](docs/captura_banco.png)

![Árbol de rentabilidad y brecha de ROE](docs/captura_rentabilidad.png)

## Metodología

- **Resultados de 12 meses.** Los resultados vienen acumulados en el año calendario. Cada mes se convierte a un flujo de
  12 meses: lo acumulado en el año, más el año anterior completo, menos lo acumulado hasta el mismo mes del año anterior.
- **Saldos promedio.** El ROE, el ROA, el margen y el costo de riesgo dividen por el promedio de los últimos 13 cierres.
- **Sistema.** Es la suma de todos los bancos, incluidos los que ya no existen (Corpbanca, BBVA, Penta, Paris y otros),
  y coincide con el total que publica el Banco Central.
- **Percentil.** Va de 0 (el peor de los pares) a 100 (el mejor), según si en el indicador es mejor un valor alto o bajo.
- **Árbol de rentabilidad.** El ROA es la suma del margen de intereses, las comisiones, el resultado financiero y otros
  ingresos, menos gastos, pérdidas crediticias e impuestos, todo sobre activos promedio. El ROE es el ROA por el
  apalancamiento. La brecha de ROE con los pares se reparte entre esos componentes y suma exacto.
- **Grupos.** k-means con inicialización k-means++ sobre variables de modelo de negocio estandarizadas con mediana y
  rango intercuartil; el número de grupos se elige con la silueta y los grupos se alinean de un año a otro con el
  algoritmo húngaro. Todo está programado con numpy y scipy.

![Grupos por modelo de negocio](docs/captura_grupos.png)

![Simulador de rentabilidad](docs/captura_simulador.png)

## Datos

| Fuente | Qué aporta | Desde |
|---|---|---|
| [Banco Central de Chile, BDE](https://si3.bcentral.cl/siete) | Estado de situación y de resultados por banco (datos de la CMF), colocaciones por tipo de deudor, depósitos e inversiones, UF y dólar | 2008 |
| [CMF, base BEST](https://www.best-cmf.cl) | Solvencia de Basilea III, morosidad de 90 días, cartera deteriorada y provisiones por cartera, LCR y NSFR del sistema | 2021 (solvencia) y 2022 |

La aplicación solo lee `datos/panel.csv.gz`. Los datos se descargan con:

```bash
python -m benchmark.actualizar              # últimos meses
python -m benchmark.actualizar --completo   # toda la historia
```

Requiere el token gratuito del Banco Central (`BCCH_TOKEN`) y la clave gratuita de la API de la CMF (`CMF_API_KEY`), en
variables de entorno o en un archivo `.env` en la raíz, excluido de git. La API de la CMF permite 100 consultas al día: la
descarga va por año calendario, guarda cada tramo apenas llega y no repite los años completos. GitHub Actions actualiza
los datos el día 20 de cada mes con los secretos `BCCH_TOKEN` y `CMF_API_KEY` del repositorio.

## Cómo ejecutar

```bash
python -m venv .venv
.venv\Scripts\activate          # en macOS o Linux: source .venv/bin/activate
pip install -r requirements.txt
shiny run app.py
pytest                           # pruebas
```

## Estructura

```
├── app.py                 aplicación Shiny: páginas, controles y gráficos
├── benchmark/
│   ├── fuentes.py         partidas del Banco Central, cuadros de la CMF y ficha de cada banco
│   ├── actualizar.py      descarga y armado del panel mensual
│   ├── indicadores.py     flujos de 12 meses, razones, percentiles, concentración y brecha de ROE
│   ├── agrupamiento.py    estandarización, componentes principales, k-means, silueta y alineación de grupos
│   ├── graficos.py        plantillas de Highcharts
│   ├── vistas.py          tablas y piezas de HTML
│   ├── textos.py          metodología, glosario y lecturas automáticas
│   └── formato.py         números, montos y fechas en español de Chile
├── www/                   estilo y puente de Highcharts (modo claro y oscuro)
├── datos/                 descargas en caché y panel que lee la aplicación
└── tests/                 pruebas de los cálculos y del panel
```

## Limitaciones

- Los indicadores de la CMF parten en diciembre de 2021 (solvencia) y en enero de 2022 (riesgo de crédito y liquidez).
- La CMF no publica el sistema en sus cuadros de morosidad, deterioro y provisiones: ahí el sistema es el promedio de
  los bancos ponderado por sus colocaciones.
- El LCR y el NSFR se publican solo como distribución del sistema, no por banco.
- Las sucursales de bancos extranjeros tienen balances muy distintos; por defecto se excluyen de los pares.
- Las fusiones cambian el tamaño de un banco de un mes a otro (Itaú y Corpbanca en 2016, Scotiabank y BBVA en 2018).
- Es una herramienta de análisis con datos públicos, no una calificación de riesgo ni una recomendación.

## Relación con otros repositorios

Usa los clientes de las APIs del Banco Central y de la CMF del paquete `dsaplicado` de
[Data_Science_Aplicado](https://github.com/yerkocp28/Data_Science_Aplicado). Comparte el diseño con el
[Monitor de mercado Chile](https://github.com/yerkocp28/monitor-mercado-chile).

## Licencia

Código bajo licencia MIT. Los datos pertenecen a sus fuentes. Los gráficos usan [Highcharts](https://www.highcharts.com),
gratuito para uso personal, educativo y sin fines de lucro; un uso comercial requiere una licencia de Highsoft.
