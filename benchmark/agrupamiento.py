"""Grupos de bancos parecidos: estandarización, componentes principales, k-means y silueta.

Se agrupan bancos por su **modelo de negocio** (qué prestan, cómo se financian,
qué tan grandes son), no por sus resultados: así los grupos sirven para comparar
la rentabilidad, la eficiencia o el riesgo entre bancos que hacen cosas parecidas.

Todo está programado con numpy y scipy, sin scikit-learn:

- **Estandarización robusta:** cada variable se centra en su mediana y se divide
  por su rango intercuartil, para que un banco extremo no domine la escala.
- **Componentes principales:** descomposición en valores singulares de la matriz
  estandarizada, para dibujar los bancos en dos dimensiones.
- **k-means:** inicialización k-means++ y varias repeticiones; se queda la de menor
  inercia (suma de distancias al cuadrado a cada centro).
- **Silueta:** para cada banco, (b − a) / máx(a, b), con a la distancia media a su
  grupo y b la distancia media al grupo vecino más cercano. Su promedio elige k.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

VARIABLES_MODELO = {
    "mix_consumo": "Consumo / colocaciones",
    "mix_vivienda": "Vivienda / colocaciones",
    "mix_comercial": "Comerciales / colocaciones",
    "colocaciones_activos": "Colocaciones / activos",
    "inversiones_activos": "Inversiones / activos",
    "vista_depositos": "Depósitos a la vista / captaciones",
    "bonos_pasivos": "Bonos / pasivos",
    "comisiones_ingresos": "Comisiones / ingresos",
    "log_activos": "Tamaño (logaritmo de los activos)",
}


def estandarizar(datos: pd.DataFrame, tope: float = 3.0) -> pd.DataFrame:
    """Centra cada columna en su mediana, la divide por su rango intercuartil y acota el resultado en ±tope.

    El tope evita que un banco extremo, como uno que solo presta consumo, domine las
    distancias y termine solo en un grupo: sigue siendo el más alejado, pero no por
    decenas de rangos intercuartiles.
    """
    mediana = datos.median()
    escala = datos.quantile(0.75) - datos.quantile(0.25)
    escala = escala.where(escala > 0, datos.std()).replace(0, 1.0)
    return ((datos - mediana) / escala).clip(-tope, tope)


def componentes_principales(z: pd.DataFrame, k: int = 2) -> dict:
    """Puntajes, cargas y varianza explicada de los primeros k componentes."""
    x = z.to_numpy(dtype=float)
    x = x - x.mean(axis=0)
    u, s, vt = np.linalg.svd(x, full_matrices=False)
    # Signo estable: la carga de mayor valor absoluto de cada componente, positiva.
    signos = np.sign(vt[np.arange(len(vt)), np.abs(vt).argmax(axis=1)])
    signos[signos == 0] = 1
    vt = vt * signos[:, None]
    u = u * signos[None, :]
    varianza = s ** 2 / (s ** 2).sum()
    nombres = [f"CP{i + 1}" for i in range(k)]
    return {"puntajes": pd.DataFrame(u[:, :k] * s[:k], index=z.index, columns=nombres),
            "cargas": pd.DataFrame(vt[:k].T, index=z.columns, columns=nombres),
            "varianza": pd.Series(varianza[:k], index=nombres)}


def _kmeans_una_vez(x: np.ndarray, k: int, rng: np.random.Generator, iteraciones: int) -> tuple:
    centros = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        distancia = cdist(x, np.array(centros), "sqeuclidean").min(axis=1)
        probabilidad = distancia / distancia.sum() if distancia.sum() > 0 else np.full(len(x), 1 / len(x))
        centros.append(x[rng.choice(len(x), p=probabilidad)])
    centros = np.array(centros)
    for _ in range(iteraciones):
        etiquetas = cdist(x, centros, "sqeuclidean").argmin(axis=1)
        nuevos = np.array([x[etiquetas == j].mean(axis=0) if np.any(etiquetas == j) else centros[j] for j in range(k)])
        if np.allclose(nuevos, centros):
            break
        centros = nuevos
    etiquetas = cdist(x, centros, "sqeuclidean").argmin(axis=1)
    inercia = float(((x - centros[etiquetas]) ** 2).sum())
    return etiquetas, centros, inercia


def kmeans(z: pd.DataFrame, k: int, repeticiones: int = 50, semilla: int = 7, iteraciones: int = 300) -> dict:
    """k-means con inicialización k-means++; se queda la repetición de menor inercia."""
    x = z.to_numpy(dtype=float)
    rng = np.random.default_rng(semilla)
    mejor = None
    for _ in range(repeticiones):
        etiquetas, centros, inercia = _kmeans_una_vez(x, k, rng, iteraciones)
        if mejor is None or inercia < mejor[2] - 1e-12:
            mejor = (etiquetas, centros, inercia)
    etiquetas, centros, inercia = mejor
    # Grupos numerados por tamaño, del más grande al más chico, para que la numeración sea estable.
    orden = np.argsort([-np.sum(etiquetas == j) for j in range(k)], kind="stable")
    mapa = {viejo: nuevo for nuevo, viejo in enumerate(orden)}
    etiquetas = np.array([mapa[e] for e in etiquetas])
    centros = centros[orden]
    return {"etiquetas": pd.Series(etiquetas, index=z.index), "centros": pd.DataFrame(centros, columns=z.columns),
            "inercia": inercia}


def silueta(z: pd.DataFrame, etiquetas: pd.Series) -> pd.Series:
    """Silueta de cada observación. Las de un grupo de un solo elemento valen cero, por convención."""
    x = z.to_numpy(dtype=float)
    e = etiquetas.reindex(z.index).to_numpy()
    distancias = cdist(x, x)
    valores = np.zeros(len(x))
    grupos = np.unique(e)
    for i in range(len(x)):
        propios = (e == e[i])
        if propios.sum() <= 1:
            continue
        a = distancias[i, propios].sum() / (propios.sum() - 1)
        b = min(distancias[i, e == g].mean() for g in grupos if g != e[i])
        valores[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return pd.Series(valores, index=z.index)


def evaluar_k(z: pd.DataFrame, ks=range(3, 8), **kwargs) -> pd.DataFrame:
    """Inercia y silueta promedio para cada número de grupos."""
    filas = []
    for k in ks:
        if k >= len(z):
            break
        modelo = kmeans(z, k, **kwargs)
        filas.append({"k": k, "inercia": modelo["inercia"], "silueta": float(silueta(z, modelo["etiquetas"]).mean())})
    return pd.DataFrame(filas).set_index("k")


def alinear(centros: pd.DataFrame, referencia: pd.DataFrame) -> dict:
    """Renumera los grupos para que cada uno quede con el número del grupo de referencia más cercano.

    Resuelve la asignación de menor distancia total con el algoritmo húngaro. Sirve para
    que un grupo mantenga su número de un año a otro.
    """
    columnas = [c for c in centros.columns if c in referencia.columns]
    costo = cdist(centros[columnas].to_numpy(dtype=float), referencia[columnas].to_numpy(dtype=float))
    filas, cols = linear_sum_assignment(costo)
    mapa = {int(f): int(c) for f, c in zip(filas, cols)}
    libres = iter(sorted(set(range(max(len(centros), len(referencia)))) - set(mapa.values())))
    for f in range(len(centros)):
        if f not in mapa:
            mapa[f] = next(libres)
    return mapa


def vecinos(z: pd.DataFrame, banco: str, n: int = 5) -> pd.Series:
    """Los n bancos más parecidos a uno, por distancia euclidiana en las variables estandarizadas."""
    if banco not in z.index:
        return pd.Series(dtype=float)
    distancias = pd.Series(cdist(z.loc[[banco]].to_numpy(dtype=float), z.to_numpy(dtype=float))[0], index=z.index)
    return distancias.drop(banco).nsmallest(n)


def matriz_modelo(tablas_ind: dict, fecha, bancos: list[str], variables: list[str]) -> pd.DataFrame:
    """Variables del modelo de negocio de cada banco en una fecha; se excluyen los bancos sin datos completos."""
    from benchmark.indicadores import corte

    columnas = {}
    for variable in variables:
        if variable == "log_activos":
            columnas[variable] = np.log10(corte(tablas_ind["activos"], fecha, bancos).where(lambda s: s > 0))
        else:
            columnas[variable] = corte(tablas_ind[variable], fecha, bancos)
    return pd.DataFrame(columnas).dropna()
