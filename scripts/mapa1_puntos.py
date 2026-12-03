"""Mapa 1: un punto por compromiso de los espacios de diálogo (folium + OpenStreetMap).

Uso (desde la raíz del repositorio):
    .venv\\Scripts\\python.exe scripts\\mapa1_puntos.py

Entrada:  datos/Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv
          datos/gadm41_PER_1.json  (límites regionales, para validar coordenadas)
Salida:   mapas/mapa1_puntos.html

Limpieza de coordenadas
-----------------------
1. Se quita cualquier carácter que no sea parte de un número (p. ej. "?-14.8818").
2. Cada punto se comprueba contra el polígono GADM de la región que dice su fila.
   Si no cae dentro pero sí cae al invertir el signo de la latitud (error típico
   de captura), se corrige el signo. Todo lo corregido se informa en pantalla.
3. Los puntos que siguen fuera de su región se ubican en un lugar aproximado:
   un punto interior del distrito indicado (GADM nivel 3) o, si el distrito es
   "TODOS" o no se encuentra, un punto interior de la región. En el mapa se ven
   con borde negro grueso y su popup avisa que la ubicación es aproximada.
"""

from __future__ import annotations

import html
import sys
import unicodedata
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
from folium.plugins import MarkerCluster

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fondo import agregar_control, agregar_fondos  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
CSV = RAIZ / "datos" / "Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv"
REGIONES = RAIZ / "datos" / "gadm41_PER_1.json"
DISTRITOS = RAIZ / "datos" / "gadm41_PER_3.json"
SALIDA = RAIZ / "mapas" / "mapa1_puntos.html"

COLORES = {"PIP": "#1f6fb4", "ACTIVIDAD": "#d9480f"}  # PIP = proyecto de inversión pública
COLOR_OTRO = "#555555"


def normalizar(texto: str) -> str:
    """Mayúsculas, sin tildes ni espacios: 'San Martín' -> 'SANMARTIN'."""
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return "".join(sin_tildes.upper().split())


def a_numero(serie: pd.Series) -> pd.Series:
    limpia = serie.astype(str).str.replace(",", ".", regex=False).str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(limpia, errors="coerce")


def leer_csv(ruta: Path) -> pd.DataFrame:
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return pd.read_csv(ruta, sep=";", encoding=codificacion, dtype=str)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"No se pudo leer {ruta}")


def dentro_de_region(lon, lat, region_norm, poligonos) -> bool:
    poligono = poligonos.get(region_norm)
    if poligono is None or pd.isna(lon) or pd.isna(lat):
        return False
    return poligono.covers(gpd.points_from_xy([lon], [lat])[0])


def preparar_puntos(informar: bool = True) -> pd.DataFrame:
    """Lee el CSV y devuelve los compromisos con lon/lat limpias y la columna
    `aproximado` (vacía si la coordenada es la del CSV o corregida)."""
    print_ = print if informar else (lambda *a, **k: None)
    df = leer_csv(CSV)
    print_(f"Filas en el CSV: {len(df)}")

    df["lon"] = a_numero(df["LONGITUD"])
    df["lat"] = a_numero(df["LATITUD"])
    raras = r"[^0-9.,\-\s]"
    limpiadas = df["LATITUD"].str.contains(raras, na=False) | df["LONGITUD"].str.contains(raras, na=False)
    if limpiadas.any():
        print_(f"Coordenadas con caracteres sobrantes limpiadas: {limpiadas.sum()} filas")

    regiones = gpd.read_file(REGIONES)
    poligonos = {normalizar(n): g for n, g in zip(regiones["NAME_1"], regiones.geometry)}
    df["region_norm"] = df["REGIÓN"].map(normalizar)
    sin_poligono = sorted(set(df["region_norm"]) - set(poligonos))
    if sin_poligono:
        print_(f"AVISO: regiones del CSV sin polígono GADM: {sin_poligono}")

    validos, corregidos, descartados = [], [], []
    for i, fila in df.iterrows():
        if dentro_de_region(fila.lon, fila.lat, fila.region_norm, poligonos):
            validos.append(i)
        elif dentro_de_region(fila.lon, -fila.lat, fila.region_norm, poligonos):
            df.at[i, "lat"] = -fila.lat
            corregidos.append(i)
            validos.append(i)
        else:
            descartados.append(i)

    if corregidos:
        c = df.loc[corregidos]
        print_(f"Latitud con signo invertido corregida: {len(c)} filas")
        print_(c.groupby(["REGIÓN", "DISTRITO(S)", "LATITUD"]).size().rename("filas").to_string())
    df["aproximado"] = ""
    if descartados:
        distritos = gpd.read_file(DISTRITOS)
        pts_distrito = {
            (normalizar(r), normalizar(d)): g.representative_point()
            for r, d, g in zip(distritos["NAME_1"], distritos["NAME_3"], distritos.geometry)
        }
        print_(f"Fuera de su región, ubicadas en punto aproximado: {len(descartados)} filas")
        for i in descartados:
            fila = df.loc[i]
            nombres = [n for n in str(fila["DISTRITO(S)"]).split("/") if n.strip()]
            punto, donde = None, None
            for n in nombres:
                punto = pts_distrito.get((fila.region_norm, normalizar(n)))
                if punto is not None:
                    donde = f"distrito de {n.strip().title()}"
                    break
            if punto is None and fila.region_norm in poligonos:
                punto = poligonos[fila.region_norm].representative_point()
                donde = f"región {str(fila['REGIÓN']).title()}"
            if punto is None:
                print_(f"  ID {fila['ID']}: sin región ni distrito reconocible, no se dibuja")
                continue
            df.at[i, "lon"], df.at[i, "lat"] = punto.x, punto.y
            df.at[i, "aproximado"] = donde
            validos.append(i)
            print_(f"  ID {fila['ID']}: ({fila['LONGITUD']}, {fila['LATITUD']}) -> punto aproximado en {donde} ({punto.x:.3f}, {punto.y:.3f})")

    return df.loc[validos]


def agregar_puntos(destino, puntos: pd.DataFrame) -> MarkerCluster:
    """Añade un punto por compromiso, agrupados en racimos, a un mapa o capa."""
    grupo = MarkerCluster(name="Compromisos", options={"spiderfyOnMaxZoom": True}).add_to(destino)
    for _, fila in puntos.iterrows():
        tipo = str(fila["TIPO DE COMPROMISO"]).strip()
        contenido = (
            f"<b>Caso:</b> {html.escape(str(fila['NOMBRE DEL CASO']))}<br>"
            f"<b>Región:</b> {html.escape(str(fila['REGIÓN']))}<br>"
            f"<b>Tipo de compromiso:</b> {html.escape(tipo)}"
        )
        aprox = bool(fila["aproximado"])
        if aprox:
            contenido += (
                f'<br><i style="color:#a00">Ubicación aproximada ({html.escape(fila["aproximado"])}): '
                "la coordenada del CSV no corresponde a la región indicada.</i>"
            )
        folium.CircleMarker(
            location=[fila.lat, fila.lon],
            radius=7 if aprox else 6,
            color="black" if aprox else "white",
            weight=3 if aprox else 1,
            fill=True,
            fill_color=COLORES.get(tipo, COLOR_OTRO),
            fill_opacity=0.9,
            popup=folium.Popup(contenido, max_width=350),
            tooltip=f"ID {html.escape(str(fila['ID']))} · {html.escape(tipo)}",
        ).add_to(grupo)
    return grupo


def main() -> int:
    puntos = preparar_puntos()
    total = len(leer_csv(CSV))
    mapa = folium.Map(location=[-9.2, -75.0], zoom_start=6, tiles=None, control_scale=True)
    agregar_fondos(mapa)
    agregar_puntos(mapa, puntos)
    agregar_control(mapa)

    leyenda = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;'
        f'background:{color};margin-right:6px;vertical-align:middle"></span>{nombre}</div>'
        for nombre, color in (("PIP (proyecto de inversión)", COLORES["PIP"]), ("Actividad", COLORES["ACTIVIDAD"]))
    )
    mapa.get_root().html.add_child(folium.Element(
        '<div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:white;'
        'padding:8px 12px;border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.3);font:13px sans-serif">'
        f"<b>Tipo de compromiso</b>{leyenda}"
        '<div><span style="display:inline-block;width:10px;height:10px;border-radius:50%;'
        'border:3px solid black;margin-right:6px;vertical-align:middle"></span>Ubicación aproximada</div>'
        f'<div style="margin-top:6px;color:#555">{len(puntos)} compromisos · Jun 2026</div></div>'
    ))

    SALIDA.parent.mkdir(exist_ok=True)
    mapa.save(SALIDA)
    print(f"\nPuntos en el mapa: {len(puntos)} de {total} filas ({(puntos['aproximado'] != '').sum()} aproximados)")
    print(f"Guardado en: {SALIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
