"""Tablero: un solo index.html en la raíz del repositorio con los cuatro mapas.

Uso (desde la raíz del repositorio, después de mapa3_raster.py):
    .venv\\Scripts\\python.exe scripts\\tablero.py

Reutiliza la preparación de datos de los otros scripts:
  - mapa1_puntos.preparar_puntos(): compromisos con coordenadas ya limpiadas
  - mapa2_coropleta: lectura del CSV y unión por nombre normalizado
  - mapa3_raster: clases y colores del cambio, recorte WorldPop 2020 de Cusco
    (datos/recortes/) y mapas/indicadores.csv

Cada mapa es un mapa folium completo (zoom, OpenStreetMap) incrustado en la
página con <iframe srcdoc>, así todo queda en un único archivo HTML.
Las librerías de Leaflet y los mosaicos de OpenStreetMap se cargan de internet.
"""

from __future__ import annotations

import html
import sys
from datetime import date
from pathlib import Path

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from folium.plugins import HeatMap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapa1_puntos as m1  # noqa: E402
import mapa2_coropleta as m2  # noqa: E402
import mapa3_raster as m3  # noqa: E402
from fondo import agregar_control, agregar_fondos  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "index.html"
ALTO_MAPA = 540  # px

# Grilla de población: personas por píxel de ~1 km² -> clases fijas, rampa naranja
GRILLA_CORTES = [1, 5, 25, 100, 500]
GRILLA_COLORES = ["#fdeedc", "#fbd1a2", "#f6a35c", "#e0701f", "#b04a0b", "#6e2a05"]
GRILLA_ETIQUETAS = ["Menos de 1", "1 a 5", "5 a 25", "25 a 100", "100 a 500", "Más de 500"]


def mapa_base(**kw) -> folium.Map:
    opciones = dict(location=[-9.2, -75.0], zoom_start=5, tiles=None,
                    control_scale=True, width="100%", height="100%")
    opciones.update(kw)
    mapa = folium.Map(**opciones)
    agregar_fondos(mapa)  # OpenStreetMap + dos servidores de respaldo
    return mapa


def incrustar(mapa: folium.Map, titulo: str) -> str:
    agregar_control(mapa)  # selector de fondo (y de capas, si el mapa no lo tiene ya)
    documento = mapa.get_root().render()
    return (f'<iframe title="{html.escape(titulo)}" srcdoc="{html.escape(documento)}" '
            f'loading="lazy" style="width:100%;height:{ALTO_MAPA}px;border:0;display:block"></iframe>')


def leyenda_html(titulo: str, items: list[tuple[str, str]], forma: str = "cuadro") -> str:
    radio = "50%" if forma == "punto" else "3px"
    filas = "".join(
        f'<span class="item"><span class="muestra" style="background:{c};border-radius:{radio}"></span>'
        f"{html.escape(e)}</span>" for c, e in items
    )
    return f'<div class="leyenda"><b>{html.escape(titulo)}</b>{filas}</div>'


# ---------------------------------------------------------------- mapas


def mapa_puntos(puntos: pd.DataFrame) -> folium.Map:
    m = mapa_base()
    m1.agregar_puntos(m, puntos)
    m.fit_bounds([[puntos.lat.min(), puntos.lon.min()], [puntos.lat.max(), puntos.lon.max()]])
    return m


def mapa_calor(puntos: pd.DataFrame) -> folium.Map:
    m = mapa_base()
    HeatMap(puntos[["lat", "lon"]].values.tolist(), name="Concentración de compromisos",
            radius=22, blur=18, min_opacity=0.35, max_zoom=9).add_to(m)
    m.fit_bounds([[puntos.lat.min(), puntos.lon.min()], [puntos.lat.max(), puntos.lon.max()]])
    return m


def datos_departamentos() -> gpd.GeoDataFrame:
    df = m2.leer_csv(m2.CSV)
    df["clave"] = df["REGIÓN"].map(m2.normalizar)
    conteo = df.groupby("clave").size().rename("compromisos").reset_index()
    deps = gpd.read_file(m2.REGIONES)
    deps["clave"] = deps["NAME_1"].map(m2.normalizar).replace({"LIMAPROVINCE": "LIMA"})
    nombre = deps[deps["clave"] != "LIMA"].set_index("clave")["NAME_1"].to_dict() | {"LIMA": "Lima"}
    deps = deps.dissolve(by="clave", as_index=False)[["clave", "geometry"]]
    deps = deps.merge(conteo, on="clave", how="left")
    assert int(deps["compromisos"].sum()) == len(df)
    # Nombre legible: el del CSV si existe (con tildes y espacios), si no el de GADM
    del_csv = df.drop_duplicates("clave").set_index("clave")["REGIÓN"].str.title().to_dict()
    deps["departamento"] = [del_csv.get(k, nombre.get(k, k)) for k in deps["clave"]]
    clase = np.digitize(deps["compromisos"].fillna(0), m2.CORTES, right=True)
    deps["color"] = np.where(deps["compromisos"].isna(), m2.GRIS_SIN_DATOS,
                             [m2.COLORES[c] for c in clase])
    deps["texto"] = deps["compromisos"].map(lambda v: "Sin compromisos" if pd.isna(v) else f"{int(v)} compromisos")
    deps["geometry"] = deps.geometry.simplify(0.005, preserve_topology=True)
    return deps


def mapa_coropleta(deps: gpd.GeoDataFrame) -> folium.Map:
    m = mapa_base()
    folium.GeoJson(
        deps[["departamento", "texto", "color", "geometry"]].to_json(),
        name="Compromisos por departamento",
        style_function=lambda f: {"fillColor": f["properties"]["color"], "color": "white",
                                  "weight": 1, "fillOpacity": 0.8},
        highlight_function=lambda f: {"weight": 3, "color": "#191919", "fillOpacity": 0.9},
        tooltip=folium.GeoJsonTooltip(fields=["departamento", "texto"], aliases=["", ""],
                                      labels=False, sticky=True),
    ).add_to(m)
    b = deps.total_bounds
    m.fit_bounds([[b[1], b[0]], [b[3], b[2]]])
    return m


def grilla_rgba(ruta: Path) -> tuple[np.ndarray, list[list[float]]]:
    with rasterio.open(ruta) as r:
        a = r.read(1, masked=True)
        izq, abajo, der, arriba = r.bounds
    clase = np.digitize(a.filled(0), GRILLA_CORTES)
    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in GRILLA_COLORES], dtype=np.uint8)
    img = np.zeros(a.shape + (4,), dtype=np.uint8)
    img[..., :3] = rgb[clase]
    img[..., 3] = np.where(a.mask, 0, np.where(clase == 0, 110, 215))  # menos de 1 persona: casi transparente
    return img, [[abajo, izq], [arriba, der]]


def datos_distritos() -> gpd.GeoDataFrame:
    ind = pd.read_csv(m3.TABLA, encoding="utf-8-sig")
    todos = gpd.read_file(m3.DISTRITOS)
    dist = todos[todos["NAME_1"].map(m3.clave) == m3.clave(m3.DEPARTAMENTO)][["GID_3", "geometry"]]
    dist = dist.merge(ind, left_on="GID_3", right_on="gid_gadm", how="inner")
    assert len(dist) == len(ind), "indicadores.csv no coincide con GADM"
    dist["color"] = [m3.COLORES[c] for c in np.digitize(dist["cambio_pct"], m3.CORTES)]
    miles = lambda v: f"{int(v):,}".replace(",", " ")
    dist["t_pob2000"] = dist["pob_2000"].map(miles)
    dist["t_pob2020"] = dist["pob_2020"].map(miles)
    dist["t_cambio"] = dist["cambio_pct"].map(lambda v: f"{v:+.1f} %".replace(".", ","))
    dist["t_dens"] = dist["densidad_2020_hab_km2"].map(lambda v: f"{v:,.1f} hab/km²".replace(",", " ").replace(".", ","))
    dist["t_aviso"] = np.where(dist["pocos_pixeles"], "Pocos píxeles: cifra poco fiable", "")
    dist["geometry"] = dist.geometry.simplify(0.002, preserve_topology=True)
    return dist


def mapa_region(dist: gpd.GeoDataFrame) -> folium.Map:
    m = mapa_base()

    ruta = m3.RECORTES / f"{m3.clave(m3.DEPARTAMENTO).lower()}_ppp_2020_1km.tif"
    img, limites = grilla_rgba(ruta)
    folium.raster_layers.ImageOverlay(
        img, bounds=limites, mercator_project=True, name="Grilla de población 2020 (WorldPop, 1 km)",
        opacity=1, interactive=False, zindex=1,
    ).add_to(m)

    campos = ["distrito", "provincia", "t_pob2000", "t_pob2020", "t_cambio", "t_dens", "t_aviso"]
    folium.GeoJson(
        dist[campos + ["color", "geometry"]].to_json(),
        name="Cambio de población 2000–2020 por distrito",
        style_function=lambda f: {"fillColor": f["properties"]["color"], "color": "#4d4d4d",
                                  "weight": 0.6, "fillOpacity": 0.75},
        highlight_function=lambda f: {"weight": 2.5, "color": "#191919", "fillOpacity": 0.85},
        tooltip=folium.GeoJsonTooltip(
            fields=campos,
            aliases=["Distrito", "Provincia", "Población 2000", "Población 2020", "Cambio",
                     "Densidad 2020", ""],
            sticky=True),
    ).add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    b = dist.total_bounds
    m.fit_bounds([[b[1], b[0]], [b[3], b[2]]])
    return m


# ---------------------------------------------------------------- página

ESTILO = """
:root{--texto:#191919;--sec:#666;--borde:#e3e3e3;--fondo:#f6f7f9}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--texto);background:var(--fondo)}
main{max-width:1100px;margin:0 auto;padding:28px 20px 40px}
h1{font-size:1.7rem;margin:0 0 4px}
.bajada{color:var(--sec);margin:0 0 22px}
.cifras{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:26px}
.cifra{background:#fff;border:1px solid var(--borde);border-radius:10px;padding:14px 16px}
.cifra .valor{font-size:1.9rem;font-weight:700;line-height:1.1}
.cifra .etiqueta{color:var(--sec);font-size:.88rem;margin-top:4px}
section{background:#fff;border:1px solid var(--borde);border-radius:10px;margin-bottom:22px;overflow:hidden}
section header{padding:14px 18px 10px}
section h2{font-size:1.1rem;margin:0 0 4px}
section p{margin:0;color:var(--sec);font-size:.92rem}
.leyenda{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:center;padding:0 18px 12px;font-size:.85rem}
.leyenda b{margin-right:4px}
.item{display:inline-flex;align-items:center;gap:6px}
.muestra{display:inline-block;width:14px;height:14px}
.muestra.aprox{background:#fff;border:3px solid #000;border-radius:50%;width:12px;height:12px}
footer{color:var(--sec);font-size:.85rem;line-height:1.5;border-top:1px solid var(--borde);padding-top:14px}
footer ul{padding-left:18px;margin:6px 0}
@media (max-width:760px){.cifras{grid-template-columns:repeat(2,1fr)}}
"""


def cifra(valor: str, etiqueta: str) -> str:
    return f'<div class="cifra"><div class="valor">{valor}</div><div class="etiqueta">{etiqueta}</div></div>'


def main() -> int:
    puntos = m1.preparar_puntos(informar=False)
    deps = datos_departamentos()
    dist = datos_distritos()
    csv = m2.leer_csv(m2.CSV)

    n_total = len(csv)
    n_casos = csv["NOMBRE DEL CASO"].str.strip().nunique()
    n_deps = int(deps["compromisos"].notna().sum())
    n_aprox = int((puntos["aproximado"] != "").sum())
    p00, p20 = dist["pob_2000"].sum(), dist["pob_2020"].sum()
    cambio_region = 100 * (p20 / p00 - 1)
    top = deps.sort_values("compromisos", ascending=False).iloc[0]

    cifras = "".join([
        cifra(f"{n_total}", "compromisos registrados"),
        cifra(f"{n_casos}", "casos (espacios de diálogo)"),
        cifra(f"{n_deps} de {len(deps)}", "departamentos con compromisos"),
        cifra(f"{cambio_region:+.1f} %".replace(".", ","),
              f"población de {m3.DEPARTAMENTO}, 2000–2020"),
    ])

    ley_puntos = (
        leyenda_html("Tipo de compromiso", [(m1.COLORES["PIP"], "PIP (proyecto de inversión)"),
                                            (m1.COLORES["ACTIVIDAD"], "Actividad")], forma="punto")
        .replace("</div>", '<span class="item"><span class="muestra aprox"></span>Ubicación aproximada</span></div>')
    )
    ley_deps = leyenda_html("Número de compromisos",
                            list(zip(m2.COLORES, m2.etiquetas_clases())) + [(m2.GRIS_SIN_DATOS, "Sin compromisos")])
    ley_cambio = leyenda_html("Cambio 2000–2020", list(zip(m3.COLORES, m3.etiquetas())))
    ley_grilla = leyenda_html("Personas por km² (2020)", list(zip(GRILLA_COLORES, GRILLA_ETIQUETAS)))

    secciones = [
        ("1. Dónde están los compromisos",
         f"Un punto por compromiso ({len(puntos)}). Los puntos cercanos se agrupan; acerca el mapa o haz clic "
         f"en un grupo para separarlos. Haz clic en un punto para ver el caso, la región y el tipo. "
         f"{n_aprox} compromisos tienen ubicación aproximada porque su coordenada no corresponde a su región.",
         ley_puntos, mapa_puntos(puntos)),
        ("2. Dónde se concentran",
         "Mapa de calor de los mismos puntos: las zonas más intensas reúnen más compromisos. "
         "Muchos compromisos comparten coordenada, por eso algunas manchas son muy fuertes.",
         "", mapa_calor(puntos)),
        ("3. Compromisos por departamento",
         f"Pasa el cursor sobre un departamento para ver su número de compromisos. "
         f"{top['departamento']} concentra {int(top['compromisos'])} de {n_total}.",
         ley_deps, mapa_coropleta(deps)),
        (f"4. {m3.DEPARTAMENTO}: población y cambio por distrito",
         "Dos capas que puedes prender y apagar en el control del mapa: la grilla de población 2020 de "
         "WorldPop (un cuadro por km²) y el cambio de población 2000–2020 por distrito. Pasa el cursor sobre "
         "un distrito para ver sus cifras. Apaga la capa de distritos para ver la grilla completa.",
         ley_cambio + ley_grilla, mapa_region(dist)),
    ]
    cuerpo = "".join(
        f"<section><header><h2>{html.escape(t)}</h2><p>{html.escape(d)}</p></header>{ley}{incrustar(m, t)}</section>"
        for t, d, ley, m in secciones
    )

    pagina = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Compromisos de los espacios de diálogo en el Perú</title>
<style>{ESTILO}</style>
</head>
<body>
<main>
<h1>Compromisos de los espacios de diálogo en el Perú</h1>
<p class="bajada">Dónde están los {n_total} compromisos registrados a junio de 2026 y cómo cambió la población de {m3.DEPARTAMENTO} entre 2000 y 2020.</p>
<div class="cifras">{cifras}</div>
{cuerpo}
<footer>
<b>Fuentes</b>
<ul>
<li>Compromisos: <i>Compromisos Abiertos en Espacios de Diálogo</i>, Plataforma Nacional de Datos Abiertos (datosabiertos.gob.pe), junio de 2026.</li>
<li>Límites de departamentos y distritos: GADM 4.1 (gadm.org). Lima incluye Lima Metropolitana.</li>
<li>Población: WorldPop, Global 2000–2020, 1 km, personas por píxel (estimación modelada, sin ajuste a la ONU; no son cifras censales).</li>
<li>Mapa de fondo: © colaboradores de OpenStreetMap.</li>
</ul>
<b>Notas</b>
<ul>
<li>Coordenadas corregidas en el CSV: 29 latitudes de Puno con un carácter sobrante y 13 de Tigre (Loreto) con el signo invertido. {n_aprox} compromisos se ubicaron en un punto aproximado de su distrito o región.</li>
<li>El conteo por departamento usa la columna REGIÓN del CSV, no las coordenadas.</li>
<li>En los distritos, cada píxel de WorldPop se asigna al distrito que contiene su centro; los distritos con menos de {m3.POCOS_PIXELES} píxeles tienen cifras poco fiables.</li>
</ul>
Generado el {date.today():%d/%m/%Y} con <code>scripts/tablero.py</code>.
</footer>
</main>
</body>
</html>
"""
    SALIDA.write_text(pagina, encoding="utf-8")
    print(f"Tablero: {SALIDA} ({SALIDA.stat().st_size / 1024:,.0f} KB)")
    print(f"Cifras: {n_total} compromisos | {n_casos} casos | {n_deps} de {len(deps)} departamentos | "
          f"{m3.DEPARTAMENTO} {cambio_region:+.1f} %")
    return 0


if __name__ == "__main__":
    sys.exit(main())
