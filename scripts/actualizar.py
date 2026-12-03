"""Actualiza el catálogo de microdatos del INEI y reconstruye la página.

Pasos
  1. Recorre el portal https://proyectos.inei.gob.pe/microdatos/ (encuestas, años, periodos,
     módulos y documentos) con el paquete inei-microdatos y guarda datos/catalogo_portal.json.
  2. (Opcional, --variables) Descarga los módulos del año más reciente de cada encuesta con
     diccionario y lee sus variables; las guarda en datos/indice_variables.json.gz.
  3. Reconstruye catalogo.json y vars/*.json (scripts/construir.py).
  Deja un resumen de lo nuevo en datos/cambios_<fecha>.md.

Uso
  pip install -r requirements.txt
  python scripts/actualizar.py                  # pasos 1 y 3 (20 a 40 minutos)
  python scripts/actualizar.py --variables      # además el paso 2 (lento: descarga varios GB, uno a la vez)
  python scripts/actualizar.py --solo-construir # solo el paso 3

Autor: Dante Baldeon Molleda, Principal Data Scientist
"""
import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import construir  # noqa: E402

PORTAL = "https://proyectos.inei.gob.pe/microdatos/"


def periodos(cat):
    return {(e["category"], construir.fix(e["label"]), y, construir.fix(p))
            for e in cat for y, ps in e["years"].items() for p in ps}


def recorrer():
    try:
        from inei_microdatos.catalog import build_catalog
        from inei_microdatos.client import INEIClient
    except ImportError:
        sys.exit("Falta el paquete: pip install -r requirements.txt")
    import requests
    try:
        requests.get(PORTAL, timeout=30).raise_for_status()
    except Exception as e:
        sys.exit(f"No se pudo abrir el portal del INEI ({e}). Revisa tu conexión o inténtalo más tarde.")

    archivo = DATOS / "catalogo_portal.json"
    anterior = json.load(open(archivo, encoding="utf-8")) if archivo.exists() else {"catalog": []}
    print("Recorriendo el portal del INEI (puede tardar 20 a 40 minutos)…")
    nuevo = build_catalog(client=INEIClient(delay=0.2))

    # Protección: si el portal respondió a medias, no se pisa el catálogo anterior
    n_ant, n_nue = len(periodos(anterior["catalog"])), len(periodos(nuevo))
    if len(nuevo) < 40 or n_nue < 0.9 * n_ant:
        sys.exit(f"El recorrido parece incompleto ({len(nuevo)} encuestas, {n_nue} periodos frente a {n_ant} antes). "
                 "No se guardó nada; vuelve a intentarlo.")

    if archivo.exists():
        shutil.copy(archivo, DATOS / "catalogo_portal_anterior.json")
    hoy = dt.date.today().isoformat()
    json.dump({"version": 1, "crawled_at": dt.datetime.now(dt.timezone.utc).isoformat(), "actualizado": hoy, "catalog": nuevo},
              open(archivo, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    # Resumen de cambios
    a, b = periodos(anterior["catalog"]), periodos(nuevo)
    enc_a = {(e["category"], construir.fix(e["label"])) for e in anterior["catalog"]}
    enc_n = [construir.fix(e["label"]) for e in nuevo if (e["category"], construir.fix(e["label"])) not in enc_a]
    nuevos = sorted(b - a, key=lambda t: (t[1], t[2], t[3]))
    lineas = [f"# Cambios en el portal al {hoy}", "",
              f"- Encuestas: {len(nuevo)} ({len(enc_n)} nuevas)", f"- Periodos: {len(b)} ({len(nuevos)} nuevos, {len(a - b)} que ya no aparecen)", ""]
    if enc_n:
        lineas += ["## Encuestas nuevas (clasificarlas en scripts/familias.json)", ""] + [f"- {x}" for x in enc_n] + [""]
    if nuevos:
        lineas += ["## Periodos nuevos", ""] + [f"- {t[1]} · {t[2]} · {t[3]}" for t in nuevos] + [""]
    if a - b:
        lineas += ["## Periodos que ya no aparecen", ""] + [f"- {t[1]} · {t[2]} · {t[3]}" for t in sorted(a - b)] + [""]
    (DATOS / f"cambios_{hoy}.md").write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas[:5]))
    return nuevo


def variables(cat):
    """Indexa las variables del año más reciente (periodo anual si existe) de las encuestas que ya tienen diccionario."""
    from inei_microdatos.variables import build_index
    vidx = construir.cargar_indice()
    con_dic = {(k[0], k[1]) for k in vidx}
    ultimo = {}
    for k in vidx:
        ultimo[(k[0], k[1])] = max(ultimo.get((k[0], k[1]), "0"), k[2])
    subset = []
    for e in cat:
        clave = (e["category"], construir.fix(e["label"]))
        if clave not in con_dic or not e["years"]: continue
        anuales = [a for a, ps in e["years"].items() if any(construir.periodicidad(p) == "Anual" for p in ps)]
        y = max(anuales) if anuales else max(e["years"])   # preferir el último año con base anual
        if y <= ultimo[clave]: continue
        ps = sorted(e["years"][y], key=lambda p: (construir.periodicidad(p) != "Anual", p))
        subset.append({**e, "years": {y: {ps[0]: e["years"][y][ps[0]]}}})
        print(f"  variables: {clave[1]} {y} {ps[0]}")
    if not subset:
        print("No hay años nuevos que indexar."); return
    build_index(subset, dest=DATOS / "indice_variables.json.gz", workers=2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variables", action="store_true", help="descargar módulos del año más reciente para leer sus variables")
    ap.add_argument("--solo-construir", action="store_true", help="no recorrer el portal; solo reconstruir la página")
    a = ap.parse_args()
    if not a.solo_construir:
        cat = recorrer()
        if a.variables: variables(cat)
    return construir.main()


if __name__ == "__main__":
    sys.exit(main())
