"""Mapas de fondo de OpenStreetMap, con servidores de respaldo.

Los servidores de mosaicos de OpenStreetMap (tile.openstreetmap.org) pueden
rechazar las peticiones que no cumplen su política de uso: por ejemplo, cuando el
HTML se abre desde el disco (file://) o dentro de la vista previa de una
aplicación, sin cabecera Referer. En ese caso cada mosaico muestra
"Access blocked" en lugar del mapa.

`agregar_fondos(mapa)` añade tres fondos con datos de OpenStreetMap, elegibles en
el control de capas:
  - OpenStreetMap (servidor oficial, el predeterminado)
  - OpenStreetMap Alemania (tile.openstreetmap.de)
  - OpenStreetMap Francia (tile.openstreetmap.fr)
y un script que, si la página no se abrió desde una dirección http(s), empieza
con el servidor de Alemania. En GitHub Pages se ve el servidor oficial.

`agregar_control(mapa)` añade el control de capas si el mapa aún no tiene uno.
"""

from __future__ import annotations

import folium
from branca.element import MacroElement
from jinja2 import Template

ATRIB_OSM = '&copy; colaboradores de <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'

FONDOS = [
    ("OpenStreetMap", "https://tile.openstreetmap.org/{z}/{x}/{y}.png", ATRIB_OSM, None),
    ("OpenStreetMap Alemania (respaldo)", "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
     ATRIB_OSM + ", servidor openstreetmap.de", None),
    ("OpenStreetMap Francia (respaldo)", "https://{s}.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png",
     ATRIB_OSM + ", servidor OpenStreetMap France", "abc"),
]


def agregar_fondos(mapa: folium.Map) -> None:
    capas = []
    for i, (nombre, url, atribucion, sub) in enumerate(FONDOS):
        extra = {"subdomains": sub} if sub else {}
        capa = folium.TileLayer(tiles=url, attr=atribucion, name=nombre, max_zoom=19,
                                overlay=False, control=True, show=(i == 0), **extra)
        capa.add_to(mapa)
        capas.append(capa)

    principal, respaldo = capas[0].get_name(), capas[1].get_name()
    js = f"""
(function () {{
  var protocolo = location.protocol;
  try {{ if (protocolo === "about:") protocolo = window.parent.location.protocol; }} catch (e) {{}}
  if (protocolo === "http:" || protocolo === "https:") return;
  // Abierto desde el disco o una vista previa: el servidor oficial suele bloquearlo
  {mapa.get_name()}.removeLayer({principal});
  {respaldo}.addTo({mapa.get_name()});
}})();
"""
    cambio = MacroElement()
    cambio._name = "RespaldoFondo"
    cambio._template = Template("{% macro script(this, kwargs) %}" + js + "{% endmacro %}")
    mapa.add_child(cambio)


def agregar_control(mapa: folium.Map) -> None:
    if not any(isinstance(c, folium.LayerControl) for c in mapa._children.values()):
        folium.LayerControl(collapsed=True, position="topright").add_to(mapa)
