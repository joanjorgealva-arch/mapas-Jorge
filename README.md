# Mapas de los compromisos de los espacios de diálogo en el Perú

Mapas de los 506 compromisos abiertos en espacios de diálogo del Perú (junio de 2026) y del cambio de población 2000–2020 en el departamento de Cusco.

**Tablero en línea:** https://joanjorgealva-arch.github.io/mapas-Jorge/

## Qué hay en el repositorio

### El tablero: `index.html`

Una sola página con título, cuatro cifras clave y cuatro mapas interactivos, uno debajo del otro, todos con zoom y OpenStreetMap de fondo:

1. **Puntos de compromisos.** Un punto por compromiso, agrupados en racimos. Al hacer clic se ve el caso, la región y el tipo de compromiso.
2. **Mapa de calor** de esos mismos puntos, para ver dónde se concentran.
3. **Coropleta por departamento.** Muestra el número de compromisos al pasar el cursor.
4. **Cusco.** Dos capas que se prenden y apagan: la grilla de población 2020 de WorldPop (1 km) y el cambio de población 2000–2020 por distrito.

Las fuentes están al pie. La página necesita internet para cargar los mosaicos de OpenStreetMap y la librería de mapas (Leaflet).

**Si el fondo sale como "Access blocked".** Los servidores oficiales de OpenStreetMap pueden rechazar los mosaicos cuando el HTML se abre desde el disco (doble clic) o dentro de la vista previa de una aplicación. Por eso cada mapa trae un selector de fondo, en el ícono de capas de la esquina superior derecha, con el servidor oficial y dos servidores comunitarios de OpenStreetMap (Alemania y Francia). Si la página no se abre desde una dirección web, empieza sola con el de Alemania. En GitHub Pages se usa el oficial. El código está en `scripts/fondo.py`.

### Los tres mapas: carpeta `mapas/`

| Archivo | Qué muestra | Script |
|---|---|---|
| `mapa1_puntos.html` | Mapa interactivo con un punto por compromiso (506) | `scripts/mapa1_puntos.py` |
| `mapa2_coropleta.png` | Compromisos por departamento, en clases fijas (200 ppp) | `scripts/mapa2_coropleta.py` |
| `mapa3_raster.png` | Cambio de población 2000–2020 por distrito de Cusco, con un recuadro de la ciudad (200 ppp) | `scripts/mapa3_raster.py` |
| `indicadores.csv` | Por distrito de Cusco: área, población 2000 y 2020, cambio % y densidad 2020 | `scripts/mapa3_raster.py` |

### Scripts: carpeta `scripts/`

- `descargar_datos.py`: descarga las fuentes a `datos/` y descomprime los `.zip`.
- `mapa1_puntos.py`, `mapa2_coropleta.py`, `mapa3_raster.py`: generan los tres mapas.
- `tablero.py`: arma `index.html` reutilizando los otros tres scripts.

## Fuentes

Todas se descargaron el **2 de diciembre de 2026**.

| Datos | Dirección |
|---|---|
| Compromisos Abiertos en Espacios de Diálogo (junio 2026), Plataforma Nacional de Datos Abiertos | https://www.datosabiertos.gob.pe/sites/default/files/Compromisos%20Abiertos%20en%20Espacios%20de%20Dialogo_Jun2026.csv |
| Límites departamentales, GADM 4.1 nivel 1 | https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_1.json.zip |
| Límites distritales, GADM 4.1 nivel 3 | https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_3.json.zip |
| Población 2000, WorldPop (1 km, personas por píxel) | https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2000/PER/per_ppp_2000_1km_Aggregated.tif |
| Población 2020, WorldPop (1 km, personas por píxel) | https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/PER/per_ppp_2020_1km_Aggregated.tif |
| Mapa de fondo | © colaboradores de OpenStreetMap |

La carpeta `datos/` no se sube al repositorio. Para recrearla, ejecuta `scripts/descargar_datos.py`. El CSV de compromisos hay que bajarlo a mano desde el navegador (ver el primer error más abajo).

## Errores encontrados al verificar

### En la descarga

- **El portal de datos abiertos bloquea las descargas automáticas.** `datosabiertos.gob.pe` responde con el error HTTP 418 cuando la descarga no viene de un navegador. El CSV se bajó a mano.

### En las coordenadas del CSV de compromisos

Revisé las coordenadas tal como venían y comprobé cada punto contra el límite GADM de la región que indica su fila.

| Problema | Filas | Qué se hizo |
|---|---|---|
| Latitud con un `?` delante (`?-14.8818`), que impide leerla como número. Puno, IDs 374–431 | 29 | Se quitó el carácter sobrante |
| Latitud con el signo invertido (`3.48972`): el punto caía en Colombia, a 393 km de la frontera. Tigre (Loreto), IDs 13–47 | 13 | Se cambió el signo; el punto queda en Loreto |
| Distrito "TODOS" de Ucayali: el punto cae en Río Tambo (Junín), 8,5 km fuera de Ucayali. IDs 60–79 | 20 | Ubicación aproximada dentro de Ucayali |
| Coporaque (Cusco) con la coordenada del Coporaque de Arequipa. ID 149 | 1 | Ubicación aproximada en el distrito de Coporaque de Cusco |
| Asillo (Puno) con un punto que cae en Áncash, a ~800 km. IDs 387, 390, 399 | 3 | Ubicación aproximada en el distrito de Asillo |

Los 24 compromisos con ubicación aproximada se distinguen en los mapas con un borde negro grueso y un aviso en su ventana emergente. Las correcciones solo se aplicaron cuando el punto corregido cae dentro de la región que dice la fila.

### En la unión con los límites y la población

- **GADM divide Lima en dos polígonos** (Lima región y Lima Metropolitana). Se unieron en un solo departamento, así que hay 26 polígonos y 25 departamentos en el mapa. Las 16 regiones del CSV encontraron su polígono, y los 506 compromisos quedaron en el mapa.
- **GADM 4.1 trae 109 distritos para Cusco.** Si el número oficial actual es mayor, los distritos creados después no aparecen por separado.
- **WorldPop es una estimación modelada, sin ajuste a las cifras de la ONU.** Da 1,41 millones de habitantes para Cusco en 2020, frente a unos 1,2 millones del censo de 2017. Las cifras sirven para comparar distritos entre sí, no como población oficial.
- **Distritos muy pequeños.** Cada píxel de 1 km se asigna al distrito que contiene su centro. Wanchaq ocupa solo 5 píxeles, así que su cifra es poco fiable: en `indicadores.csv` tiene la marca `pocos_pixeles` y en el mapa sale rayado. Por los píxeles del borde, los distritos suman entre 0,4 y 0,6 % menos que el recorte completo del departamento.

## Cómo reproducirlo

Requiere Python 3.15 (en Windows):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\descargar_datos.py
.venv\Scripts\python.exe scripts\mapa1_puntos.py
.venv\Scripts\python.exe scripts\mapa2_coropleta.py
.venv\Scripts\python.exe scripts\mapa3_raster.py
.venv\Scripts\python.exe scripts\tablero.py
```

Para el departamento del mapa 3 se usa la constante `DEPARTAMENTO` en `scripts/mapa3_raster.py`.
