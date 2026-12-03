"""Mapa 2: coropleta de compromisos por departamento (geopandas + matplotlib).

Uso (desde la raíz del repositorio):
    .venv\\Scripts\\python.exe scripts\\mapa2_coropleta.py

Entrada:  datos/Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv
          datos/gadm41_PER_1.json  (límites GADM nivel 1)
Salida:   mapas/mapa2_coropleta.png (200 ppp)

Notas
-----
- Se cuenta por la columna REGIÓN del CSV (el departamento), no por las
  coordenadas, así que las correcciones de mapa1_puntos.py no influyen aquí.
- GADM separa "Lima" (región) y "LimaProvince" (Lima Metropolitana); aquí se
  unen en un solo departamento de Lima. Callao se mantiene aparte.
- Clases con cortes fijos y legibles (1-10, 11-25, 26-50, 51-100, más de 100).
"""

from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

import geopandas as gpd
import mapclassify
import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

RAIZ = Path(__file__).resolve().parent.parent
CSV = RAIZ / "datos" / "Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv"
REGIONES = RAIZ / "datos" / "gadm41_PER_1.json"
SALIDA = RAIZ / "mapas" / "mapa2_coropleta.png"

CORTES = [10, 25, 50, 100]  # límites superiores; la última clase es "más de 100"
# Rampa secuencial azul (claro -> oscuro), un solo tono
COLORES = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
GRIS_SIN_DATOS = "#d9d9d9"
BORDE = "white"
TEXTO = "#191919"
TEXTO_SEC = "#666666"


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return "".join(sin_tildes.upper().split())


def leer_csv(ruta: Path) -> pd.DataFrame:
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return pd.read_csv(ruta, sep=";", encoding=codificacion, dtype=str)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"No se pudo leer {ruta}")


def etiquetas_clases() -> list[str]:
    inferiores = [1] + [c + 1 for c in CORTES]
    etiquetas = [f"{a}–{b}" for a, b in zip(inferiores, CORTES)]
    return etiquetas + [f"Más de {CORTES[-1]}"]


def main() -> int:
    df = leer_csv(CSV)
    df["clave"] = df["REGIÓN"].map(normalizar)
    conteo = df.groupby("clave").size().rename("compromisos").reset_index()

    deps = gpd.read_file(REGIONES)
    deps["clave"] = deps["NAME_1"].map(normalizar).replace({"LIMAPROVINCE": "LIMA"})
    deps = deps.dissolve(by="clave", as_index=False)[["clave", "geometry"]]
    nombres = {normalizar(n): n for n in df["REGIÓN"].unique()}

    mapa = deps.merge(conteo, on="clave", how="left")
    sin_unir = sorted(set(conteo["clave"]) - set(deps["clave"]))
    if sin_unir:
        print(f"ERROR: departamentos del CSV que no están en GADM: {sin_unir}")
        return 1
    total_mapa = int(mapa["compromisos"].sum())
    assert total_mapa == len(df), (total_mapa, len(df))

    con_datos = mapa[mapa["compromisos"].notna()].copy()
    clases = mapclassify.UserDefined(con_datos["compromisos"], bins=CORTES)
    con_datos["clase"] = clases.yb

    mapa = mapa.to_crs("EPSG:32718")  # UTM 18S: forma correcta del Perú
    con_datos = con_datos.to_crs("EPSG:32718")

    fig, ax = plt.subplots(figsize=(8, 9.6))
    mapa[mapa["compromisos"].isna()].plot(ax=ax, color=GRIS_SIN_DATOS, edgecolor=BORDE, linewidth=0.8)
    con_datos.plot(ax=ax, color=[COLORES[c] for c in con_datos["clase"]], edgecolor=BORDE, linewidth=0.8)

    # Número de compromisos sobre cada departamento con datos
    for _, fila in con_datos.iterrows():
        p = fila.geometry.representative_point()
        claro = fila["clase"] <= 1
        ax.annotate(
            f"{int(fila['compromisos'])}", (p.x, p.y), ha="center", va="center",
            fontsize=9, fontweight="bold", color=TEXTO if claro else "white",
            path_effects=[pe.withStroke(linewidth=2, foreground="white" if claro else "#0e3d7e")],
        )

    n_por_clase = pd.Series(clases.yb).value_counts().reindex(range(len(COLORES)), fill_value=0)
    n_sin = int(mapa["compromisos"].isna().sum())
    leyenda = [Patch(facecolor=c, edgecolor="none", label=f"{e}  ({n} dep.)")
               for c, e, n in zip(COLORES, etiquetas_clases(), n_por_clase)]
    leyenda.append(Patch(facecolor=GRIS_SIN_DATOS, edgecolor="none", label=f"Sin compromisos  ({n_sin} dep.)"))
    ax.legend(handles=leyenda, title="Número de compromisos", loc="lower left", frameon=False,
              fontsize=9, title_fontsize=10, alignment="left", labelcolor=TEXTO)

    ax.set_axis_off()
    fig.suptitle("Compromisos de los espacios de diálogo por departamento",
                 x=0.06, y=0.965, ha="left", fontsize=15, fontweight="bold", color=TEXTO)
    fig.text(0.06, 0.935, f"Perú, junio de 2026 · {len(df)} compromisos en {len(con_datos)} departamentos",
             ha="left", va="top", fontsize=10.5, color=TEXTO_SEC)
    fig.text(0.06, 0.03,
             "Fuente: Compromisos Abiertos en Espacios de Diálogo, Plataforma Nacional de Datos Abiertos\n"
             "(datosabiertos.gob.pe), junio de 2026. Límites departamentales: GADM 4.1. "
             "Lima incluye Lima Metropolitana.",
             fontsize=7.5, color=TEXTO_SEC, ha="left", va="bottom")

    fig.subplots_adjust(left=0.04, right=0.96, top=0.91, bottom=0.07)
    SALIDA.parent.mkdir(exist_ok=True)
    fig.savefig(SALIDA, dpi=200, facecolor="white")

    print(f"Filas del CSV: {len(df)} | sumadas en el mapa: {total_mapa}")
    print(f"Departamentos en GADM (Lima unida): {len(mapa)} | con datos: {len(con_datos)} | sin datos: {n_sin}")
    tabla = con_datos.sort_values("compromisos", ascending=False)
    for _, f in tabla.iterrows():
        print(f"  {nombres[f['clave']]:<14} {int(f['compromisos']):>4}  -> {etiquetas_clases()[f['clase']]}")
    print("Sin datos:", ", ".join(sorted(mapa.loc[mapa['compromisos'].isna(), 'clave'])))
    print(f"Guardado en: {SALIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
