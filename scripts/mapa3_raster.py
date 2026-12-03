"""Mapa 3: población por distrito con WorldPop, para un departamento (Cusco).

Uso (desde la raíz del repositorio):
    .venv\\Scripts\\python.exe scripts\\mapa3_raster.py

Pasos
-----
1. Recorta los rasters WorldPop 2000 y 2020 (1 km, personas por píxel) al
   contorno del departamento y los guarda en datos/recortes/.
2. Suma la población de cada distrito (GADM nivel 3) con rasterstats. Un píxel
   cuenta para el distrito que contiene su centro, así que ningún píxel se
   cuenta dos veces. En distritos con pocos píxeles el resultado es menos fiable:
   la columna `pixeles` lo indica.
3. Calcula el cambio porcentual 2000-2020 y la densidad de 2020 (hab/km²),
   con el área medida en una proyección de igual área (EPSG:6933).

Salidas:  mapas/indicadores.csv
          mapas/mapa3_raster.png (200 ppp)
"""

from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.mask import mask
from matplotlib.patches import Patch
from rasterstats import zonal_stats

DEPARTAMENTO = "Cusco"

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
DISTRITOS = DATOS / "gadm41_PER_3.json"
RASTERS = {
    2000: DATOS / "per_ppp_2000_1km_Aggregated.tif",
    2020: DATOS / "per_ppp_2020_1km_Aggregated.tif",
}
RECORTES = DATOS / "recortes"
TABLA = RAIZ / "mapas" / "indicadores.csv"
MAPA = RAIZ / "mapas" / "mapa3_raster.png"
CRS_AREA = "EPSG:6933"   # igual área, para km²
CRS_MAPA = "EPSG:32719"  # UTM 19S, forma correcta de Cusco
POCOS_PIXELES = 10
# Distritos de la ciudad del Cusco para el recuadro, con el desplazamiento de su
# etiqueta en puntos (0, 0 = sobre el distrito)
CIUDAD = {"CUSCO": (0, 0), "WANCHAQ": (-22, -40), "SANTIAGO": (0, 0), "SANSEBASTIAN": (0, 14),
          "SANJERONIMO": (0, -6), "POROY": (0, 0), "SAYLLA": (6, 14)}

# Clases del cambio porcentual: rampa divergente rojo (pierde) / azul (gana),
# con gris neutro alrededor de cero.
CORTES = [-10, -2, 2, 10, 25, 50]
COLORES = ["#c22a2a", "#f19a9a", "#e3e3e3", "#b6d5f8", "#6aabf1", "#257de0", "#0e3d7e"]
TEXTO = "#191919"
TEXTO_SEC = "#666666"


def clave(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return "".join(sin_tildes.upper().split())


def etiquetas() -> list[str]:
    e = [f"Menos de {CORTES[0]} %"]
    e += [f"{a} a {b} %" for a, b in zip(CORTES[:-1], CORTES[1:])]
    e[CORTES.index(-2) + 1] = "Sin cambio (−2 a 2 %)"
    e.append(f"Más de {CORTES[-1]} %")
    return [x.replace("-", "−") for x in e]


def recortar(origen: Path, destino: Path, geometria) -> None:
    with rasterio.open(origen) as src:
        datos, transform = mask(src, [geometria], crop=True, all_touched=True, nodata=src.nodata)
        perfil = src.profile | {"height": datos.shape[1], "width": datos.shape[2],
                                "transform": transform, "compress": "deflate"}
    with rasterio.open(destino, "w", **perfil) as dst:
        dst.write(datos)


def suma_raster(ruta: Path) -> float:
    with rasterio.open(ruta) as r:
        a = r.read(1, masked=True)
    return float(a.sum())


def main() -> int:
    todos = gpd.read_file(DISTRITOS)
    dist = todos[todos["NAME_1"].map(clave) == clave(DEPARTAMENTO)].copy()
    if dist.empty:
        print(f"ERROR: '{DEPARTAMENTO}' no está en {DISTRITOS.name}")
        return 1
    contorno = dist.union_all()
    print(f"{DEPARTAMENTO}: {len(dist)} distritos en {dist['NAME_2'].nunique()} provincias")

    # 1. Recorte
    RECORTES.mkdir(exist_ok=True)
    recortes = {}
    for anio, ruta in RASTERS.items():
        recortes[anio] = RECORTES / f"{clave(DEPARTAMENTO).lower()}_ppp_{anio}_1km.tif"
        recortar(ruta, recortes[anio], contorno)
        print(f"Recorte {anio}: {recortes[anio].relative_to(RAIZ)}")

    # 2. Población por distrito
    for anio, ruta in recortes.items():
        stats = zonal_stats(dist, str(ruta), stats=["sum", "count"], all_touched=False)
        dist[f"pob_{anio}"] = [s["sum"] if s["sum"] is not None else 0.0 for s in stats]
        if anio == 2020:
            dist["pixeles"] = [s["count"] for s in stats]

    # 3. Indicadores
    dist["area_km2"] = dist.to_crs(CRS_AREA).area / 1e6
    dist["cambio_pct"] = np.where(dist["pob_2000"] > 0,
                                  (dist["pob_2020"] - dist["pob_2000"]) / dist["pob_2000"] * 100, np.nan)
    dist["densidad_2020"] = dist["pob_2020"] / dist["area_km2"]
    dist["pocos_pixeles"] = dist["pixeles"] < POCOS_PIXELES

    tabla = pd.DataFrame({
        "gid_gadm": dist["GID_3"],
        "departamento": dist["NAME_1"],
        "provincia": dist["NAME_2"],
        "distrito": dist["NAME_3"],
        "area_km2": dist["area_km2"].round(1),
        "pixeles": dist["pixeles"],
        "pob_2000": dist["pob_2000"].round(0).astype(int),
        "pob_2020": dist["pob_2020"].round(0).astype(int),
        "cambio_pct": dist["cambio_pct"].round(1),
        "densidad_2020_hab_km2": dist["densidad_2020"].round(1),
        "pocos_pixeles": dist["pocos_pixeles"],
    }).sort_values(["provincia", "distrito"])
    TABLA.parent.mkdir(exist_ok=True)
    tabla.to_csv(TABLA, index=False, encoding="utf-8-sig")

    # Controles
    for anio, ruta in recortes.items():
        total_distritos = dist[f"pob_{anio}"].sum()
        total_recorte = suma_raster(ruta)
        print(f"Población {anio}: distritos {total_distritos:,.0f} | recorte completo {total_recorte:,.0f} "
              f"(diferencia {100 * (total_distritos / total_recorte - 1):+.1f} %, por los píxeles del borde)")
    t00, t20 = dist["pob_2000"].sum(), dist["pob_2020"].sum()
    print(f"Cambio del departamento: {100 * (t20 / t00 - 1):+.1f} %")
    print(f"Área total: {dist['area_km2'].sum():,.0f} km² | densidad 2020: {t20 / dist['area_km2'].sum():.1f} hab/km²")
    print(f"Distritos con menos de {POCOS_PIXELES} píxeles: {int(dist['pocos_pixeles'].sum())} -> "
          f"{', '.join(dist.loc[dist['pocos_pixeles'], 'NAME_3'])}")
    print("Cambio %: " + " | ".join(f"{k} {v:.1f}" for k, v in dist["cambio_pct"].describe().items()))
    print(f"Tabla: {TABLA.relative_to(RAIZ)} ({len(tabla)} filas)")

    # 4. Mapa del cambio
    clase = np.digitize(dist["cambio_pct"], CORTES)
    dist["color"] = [COLORES[c] for c in clase]
    n_clase = pd.Series(clase).value_counts().reindex(range(len(COLORES)), fill_value=0)
    dm = dist.to_crs(CRS_MAPA)
    provincias = dm.dissolve(by="NAME_2")

    fig, ax = plt.subplots(figsize=(8, 8.6))
    dm.plot(ax=ax, color=dm["color"], edgecolor="white", linewidth=0.4)
    provincias.boundary.plot(ax=ax, color="#4d4d4d", linewidth=0.9)
    if dm["pocos_pixeles"].any():
        dm[dm["pocos_pixeles"]].plot(ax=ax, facecolor="none", edgecolor=TEXTO, linewidth=0.6, hatch="////")

    # Recuadro ampliado: los distritos de la ciudad del Cusco, diminutos en el mapa general
    prov_zoom = dm[dm["NAME_3"].map(clave).isin(CIUDAD)]
    if not prov_zoom.empty:
        xmin, ymin, xmax, ymax = prov_zoom.total_bounds
        margen = 0.06 * max(xmax - xmin, ymax - ymin)
        ins = ax.inset_axes([0.66, 0.64, 0.34, 0.34])
        dm.plot(ax=ins, color=dm["color"], edgecolor="white", linewidth=0.6)
        provincias.boundary.plot(ax=ins, color="#4d4d4d", linewidth=1.0)
        if prov_zoom["pocos_pixeles"].any():
            prov_zoom[prov_zoom["pocos_pixeles"]].plot(ax=ins, facecolor="none", edgecolor=TEXTO,
                                                       linewidth=0.6, hatch="////")
        for _, f in prov_zoom.iterrows():
            p = f.geometry.representative_point()
            dx, dy = CIUDAD[clave(f["NAME_3"])]
            ins.annotate(f"{f['NAME_3']}\n{f['cambio_pct']:+.0f} %", (p.x, p.y), xytext=(dx, dy),
                         textcoords="offset points", ha="center", va="center", fontsize=6.5, color=TEXTO,
                         arrowprops=dict(arrowstyle="-", color=TEXTO, lw=0.5) if (dx or dy) else None,
                         path_effects=[matplotlib.patheffects.withStroke(linewidth=2, foreground="white")])
        ins.set_xlim(xmin - margen, xmax + margen)
        ins.set_ylim(ymin - margen, ymax + margen)
        ins.set_xticks([]); ins.set_yticks([]); ins.set_xlabel(""); ins.set_ylabel("")
        for s in ins.spines.values():
            s.set_edgecolor("#4d4d4d")
        ins.set_title("Ciudad del Cusco (ampliada)", fontsize=8, color=TEXTO, pad=3)
        ax.indicate_inset_zoom(ins, edgecolor="#4d4d4d", alpha=0.8)

    leyenda = [Patch(facecolor=c, edgecolor="none", label=f"{e}  ({n})")
               for c, e, n in zip(COLORES, etiquetas(), n_clase)]
    leyenda.append(Patch(facecolor="none", edgecolor=TEXTO, hatch="////",
                         label=f"Menos de {POCOS_PIXELES} píxeles: cifra poco fiable"))
    leyenda.append(plt.Line2D([], [], color="#4d4d4d", linewidth=0.9, label="Límite provincial"))
    ax.legend(handles=leyenda, title="Cambio de población 2000–2020\n(número de distritos)",
              loc="lower left", bbox_to_anchor=(0.0, 0.0), frameon=False, fontsize=8.5,
              title_fontsize=9.5, alignment="left", labelcolor=TEXTO)
    ax.set_axis_off()

    fig.text(0.05, 0.965, f"Cambio de la población por distrito, {DEPARTAMENTO} 2000–2020",
             ha="left", va="top", fontsize=14.5, fontweight="bold", color=TEXTO)
    fig.text(0.05, 0.925,
             f"{len(dist)} distritos · el departamento pasó de {t00:,.0f} a {t20:,.0f} habitantes "
             f"({100 * (t20 / t00 - 1):+.1f} %)".replace(",", " "),
             ha="left", va="top", fontsize=10, color=TEXTO_SEC)
    fig.text(0.05, 0.025,
             "Fuente: WorldPop, Global 2000–2020, 1 km, personas por píxel (estimación modelada, sin ajuste a la ONU).\n"
             "Límites distritales: GADM 4.1. Cada píxel se asigna al distrito que contiene su centro.",
             ha="left", va="bottom", fontsize=7.5, color=TEXTO_SEC)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.9, bottom=0.08)
    fig.savefig(MAPA, dpi=200, facecolor="white")
    print(f"Mapa: {MAPA.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
