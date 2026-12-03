"""Descarga los datos del proyecto a la carpeta datos/ y descomprime los .zip.

Uso (desde la raíz del repositorio):
    .venv\\Scripts\\python.exe scripts\\descargar_datos.py

Si un archivo ya existe, no se vuelve a descargar. Para forzarlo, bórralo antes.
"""

from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"

URLS = [
    "https://www.datosabiertos.gob.pe/sites/default/files/Compromisos%20Abiertos%20en%20Espacios%20de%20Dialogo_Jun2026.csv",
    "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_1.json.zip",
    "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_3.json.zip",
    "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2000/PER/per_ppp_2000_1km_Aggregated.tif",
    "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/PER/per_ppp_2020_1km_Aggregated.tif",
]

INTENTOS = 3
TIMEOUT = (20, 120)  # (conexión, lectura) en segundos
CABECERAS = {"User-Agent": "descargar-datos/1.0 (python-requests)"}


def tamano_legible(n: int) -> str:
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024 or unidad == "GB":
            return f"{n:.1f} {unidad}" if unidad != "B" else f"{n} B"
        n /= 1024
    return f"{n:.1f} GB"


def nombre_archivo(url: str) -> str:
    return unquote(Path(urlparse(url).path).name)


def descargar(url: str, destino: Path) -> None:
    """Descarga a un archivo temporal y lo renombra solo si terminó bien."""
    temporal = destino.with_name(destino.name + ".parcial")
    ultimo_error: Exception | None = None
    for intento in range(1, INTENTOS + 1):
        try:
            with requests.get(url, stream=True, timeout=TIMEOUT, headers=CABECERAS) as r:
                r.raise_for_status()
                esperado = int(r.headers.get("Content-Length", 0))
                with open(temporal, "wb") as f:
                    for trozo in r.iter_content(chunk_size=1 << 20):
                        f.write(trozo)
            recibido = temporal.stat().st_size
            if esperado and recibido != esperado:
                raise IOError(f"descarga incompleta: {recibido} de {esperado} bytes")
            temporal.replace(destino)
            return
        except Exception as e:  # noqa: BLE001
            ultimo_error = e
            temporal.unlink(missing_ok=True)
            if intento < INTENTOS:
                print(f"    intento {intento} falló ({e}); reintentando...")
                time.sleep(3 * intento)
    raise ultimo_error  # type: ignore[misc]


def descomprimir(zip_path: Path, carpeta: Path) -> list[Path]:
    """Extrae el .zip sin permitir rutas que salgan de la carpeta destino."""
    carpeta = carpeta.resolve()
    extraidos = []
    with zipfile.ZipFile(zip_path) as z:
        for miembro in z.infolist():
            ruta = (carpeta / miembro.filename).resolve()
            if not ruta.is_relative_to(carpeta):
                raise ValueError(f"ruta peligrosa dentro del zip: {miembro.filename}")
            z.extract(miembro, carpeta)
            if not miembro.is_dir():
                extraidos.append(ruta)
    return extraidos


def main() -> int:
    DATOS.mkdir(exist_ok=True)
    fallos = []
    resumen = []

    for url in URLS:
        nombre = nombre_archivo(url)
        destino = DATOS / nombre
        print(f"\n- {nombre}")
        try:
            if destino.exists():
                print("    ya existe, no se descarga de nuevo")
            else:
                descargar(url, destino)
            resumen.append((nombre, destino.stat().st_size))
            print(f"    OK  {tamano_legible(destino.stat().st_size)}")

            if destino.suffix.lower() == ".zip":
                for p in descomprimir(destino, DATOS):
                    resumen.append((f"  └ {p.name} (descomprimido)", p.stat().st_size))
                    print(f"    descomprimido: {p.name} ({tamano_legible(p.stat().st_size)})")
        except Exception as e:  # noqa: BLE001
            print(f"    ERROR: {type(e).__name__}: {e}")
            fallos.append((nombre, f"{type(e).__name__}: {e}"))

    print("\n=== Resumen ===")
    for nombre, tam in resumen:
        print(f"{tamano_legible(tam):>10}  {nombre}")
    if fallos:
        print("\n=== Fallaron ===")
        for nombre, motivo in fallos:
            print(f"{nombre}: {motivo}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
