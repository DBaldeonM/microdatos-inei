"""Construye los archivos que lee la página (catalogo.json y vars/*.json).

Orden de lectura del catálogo:
    ámbito > familia (nivel) > serie (subnivel) > año > periodo (periodicidad) > módulo > variables

Entradas
    datos/catalogo_portal.json      catálogo del portal del INEI (formato de inei-microdatos)
    índice de variables             el que trae inei-microdatos + datos/indice_variables.json.gz (si existe)
    datos/registros.json            registros y nº de variables de los módulos sin diccionario (scripts/registros.py)
    scripts/familias.json           familias, series, fichas y aplicaciones (se edita a mano)
    scripts/unidades.json           unidad estadística revisada por serie y módulo (se edita a mano)
    scripts/cobertura.json          cobertura y nivel de inferencia por serie y periodicidad (se edita a mano)
Salidas (en la raíz del repositorio)
    catalogo.json, vars/<serie>.json

Uso:  python scripts/construir.py
Autor: Dante Baldeon Molleda, Principal Data Scientist
"""
import collections
import gzip
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
fix = lambda s: re.sub(r"\s+", " ", (s or "").replace("\x96", "–")).strip()
llano = lambda s: "".join(c for c in unicodedata.normalize("NFD", fix(s).lower()) if unicodedata.category(c) != "Mn")


def reglas_unidad():
    """Unidades revisadas a mano (scripts/unidades.json): la primera regla que coincide gana."""
    R = json.load(open(RAIZ / "scripts" / "unidades.json", encoding="utf-8"))["reglas"]
    R = [(re.compile(r["s"]), re.compile(r["m"]), r["u"]) for r in R]
    return lambda sid, nombre: next((u for rs, rm, u in R if rs.search(sid) and rm.search(llano(nombre))), None)


def cargar_indice():
    """Índice de variables: el que trae inei-microdatos más el que se construye con actualizar.py --variables."""
    clave = lambda x: (x["category"], fix(x["survey"]), x["year"], fix(x["period"]), x["module_code"])
    vidx = {}
    try:
        from inei_microdatos.variables import _BUNDLED_INDEX
        for x in json.load(gzip.open(_BUNDLED_INDEX, "rt", encoding="utf-8")):
            vidx.setdefault(clave(x), x)          # SPSS y STATA repiten el módulo: basta uno
    except Exception as e:  # sin el paquete se construye igual, sin sus diccionarios
        print("Aviso: no se pudo leer el índice de inei-microdatos:", e)
    propio = DATOS / "indice_variables.json.gz"
    if propio.exists():                           # el índice propio (más reciente) tiene prioridad
        for x in json.load(gzip.open(propio, "rt", encoding="utf-8")):
            vidx[clave(x)] = x
    return vidx


def periodicidad(p):
    q = p.lower()
    if "móvil" in q: return "Trimestre móvil"
    if "panel" in q or re.search(r"\d{4} anual - \d{4} anual|trim\s*–\s*\d{4}", q): return "Panel"
    if q.startswith("nacional-trim") or re.match(r"trimestre\s*\d", q): return "Trimestral"
    if "unico" in q or "único" in q: return "Anual"   # el portal llama «Único» a la base anual completa
    if q.startswith("anual") or q.startswith("nacional anual") or q == "nacional" or "anual (" in q or "mayo-dic" in q or "línea de base" in q: return "Anual"
    return "Por ámbito geográfico"


def unidad(names, n, nhog, nombre=""):
    """Unidad estadística inferida de los identificadores del módulo (confirmar en el diccionario)."""
    s = set(names)
    if "idmunici" in s: return "Municipalidad"
    if "iruc" in s or ("ruc" in s and "ciiu" in s): return "Empresa"
    if s & {"cod_mod", "codmod", "cod_local", "codlocal"}: return "Institución educativa o local escolar"
    if any(v.startswith("codperso_") for v in s): s = s | {"codperso"}
    if any(v.startswith("hogar_") for v in s): s = s | {"hogar"}
    if "hwidx" in s or "hc0" in s: return "Niña o niño menor de 5 años"
    if "midx" in s or "bidx" in s or "bord" in s: return "Nacimiento (hijo de la mujer entrevistada)"
    if "mmidx" in s: return "Hermana de la mujer entrevistada"
    if "caseid" in s: return "Mujer de 15 a 49 años"
    if "qsnumero" in s: return "Persona de 15 años a más (cuestionario de salud)"
    per = s & {"codperso", "p201", "codper", "nro_persona", "c201", "orden", "p201a", "pers_nro"}
    if re.search(r"agr[ií]col|pecuari|forestal|subproducto", nombre, re.I): return "Productor × producto o actividad"
    if per:
        if nhog and n > 4.5 * nhog: return "Persona × ítem"
        if nhog and n <= 1.05 * nhog: return "Persona informante (una por hogar)"
        return "Persona"
    if s & {"hogar", "hhid", "num_hog"}:
        return "Hogar" if not nhog or n <= 1.15 * nhog else "Hogar × ítem (varias filas por hogar)"
    return None


def main():
    cat = json.load(open(DATOS / "catalogo_portal.json", encoding="utf-8"))
    F = json.load(open(RAIZ / "scripts" / "familias.json", encoding="utf-8"))
    vidx = cargar_indice()

    reglas = [(fam["id"], s["id"], s.get("cat"), s["patron"]) for fam in F["familias"] for s in fam["series"]]
    series = collections.OrderedDict()
    for fam in F["familias"]:
        for s in fam["series"]:
            series[s["id"]] = {"id": s["id"], "nombre": s["nombre"], "tipo": s["tipo"], "fam": fam["id"], "portal": None, "cat": None, "anios": {}}

    sin_clasificar = []

    def serie_de(e):
        lab = fix(e["label"]).upper()
        for fam, sid, catg, pat in reglas:
            if catg and catg != e["category"]: continue
            if re.search(pat, lab): return sid
        # encuesta nueva que familias.json todavía no clasifica: va a «Otras» y se avisa
        sid = "nueva_" + re.sub(r"[^a-z0-9]+", "_", lab.lower()).strip("_")[:40]
        if sid not in series:
            series[sid] = {"id": sid, "nombre": fix(e["label"]), "tipo": "Sin clasificar", "fam": "otras", "portal": None, "cat": None, "anios": {}}
            sin_clasificar.append(fix(e["label"]))
        return sid

    regla = reglas_unidad()
    # registros leídos de la cabecera de los archivos (scripts/registros.py) para módulos sin diccionario indexado
    _r = json.load(open(DATOS / "registros.json", encoding="utf-8")) if (DATOS / "registros.json").exists() else {}
    REG, NVAR = _r.get("registros", {}), _r.get("variables", {})
    lab2sid = {}
    for e in cat["catalog"]:
        sid = serie_de(e); se = series[sid]; lab2sid[(e["category"], fix(e["label"]))] = sid
        se["portal"] = fix(e["label"]); se["cat"] = e["category"]
        for y, pers in e["years"].items():
            for pl, d in pers.items():
                plf = fix(pl)
                info = [vidx.get((e["category"], fix(e["label"]), y, plf, m["spss_code"] or m["stata_code"] or m["csv_code"] or "")) for m in d["modules"]]
                nh = None   # nº de hogares: la Sumaria manda; si no hay, el módulo de vivienda y hogar
                for pat in (r"Sumaria", r"Vivienda y del Hogar|Caracteristicas del Hogar|CAPÍTULO 100"):
                    for vi in info:
                        if not nh and vi and re.search(pat, vi["module_name"]) and str(vi.get("n_rows", "")).isdigit():
                            nh = int(vi["n_rows"])
                mods = []
                for m, vi in zip(d["modules"], info):
                    code = m["csv_code"] or m["spss_code"] or m["stata_code"] or ""
                    fmts = "".join(f for f, k in (("C", "csv_code"), ("S", "spss_code"), ("T", "stata_code")) if m.get(k))
                    n = int(vi["n_rows"]) if vi and str(vi.get("n_rows", "")).isdigit() else REG.get(m["csv_code"] or m["spss_code"] or m["stata_code"] or "")
                    names = [a["name"].lower() for a in vi["variables"]] if vi else []
                    ur = regla(sid, m["module_name"])
                    ui = unidad(names, n or 0, nh, m["module_name"]) if vi else None
                    nv = len(names) or NVAR.get(code)   # solo números exactos: diccionario del periodo o cabecera del archivo
                    mods.append([code, fix(m["module_name"]), fmts, n, nv or None, ur or ui, "r" if ur else ("i" if ui else None)])
                docs = [[fix(x["doc_name"]), x["zip_path"]] for x in (d.get("docs") or []) if x.get("zip_path")]
                cod = d["modules"][0]["survey_code"] if d["modules"] else None
                se["anios"].setdefault(y, []).append({"p": plf, "per": periodicidad(plf), "cod": cod, "mods": mods, "docs": docs})

    # módulos sin unidad: la del mismo módulo en el periodo más cercano (primero hacia atrás, luego hacia adelante),
    # marcada como inferida. El nº de variables NO se copia entre periodos: solo se muestra si es exacto.
    for se in series.values():
        anios = sorted(se["anios"])
        for y in anios:
            for p in se["anios"][y]:
                for m in p["mods"]:
                    if m[5]: continue
                    num, nom = m[0].split("-", 1)[-1], llano(m[1])
                    orden = [a for a in reversed(anios) if a <= y] + [a for a in anios if a > y]
                    for yy in orden:
                        par = next((mm for pp in se["anios"][yy] for mm in pp["mods"] if mm is not m and mm[5]
                                    and (mm[0].split("-", 1)[-1] == num or llano(mm[1]) == nom)), None)
                        if par:
                            m[5], m[6] = par[5], ("r" if par[6] == "r" and llano(par[1]) == nom else "i"); break

    # diccionario de un año de referencia por serie: el más reciente con variables (periodo anual si existe)
    (RAIZ / "vars").mkdir(exist_ok=True)
    for f in (RAIZ / "vars").glob("*.json"): f.unlink()
    porserie = collections.defaultdict(list)
    for (cg, sv, y, p, m), x in vidx.items():
        sid = lab2sid.get((cg, sv))
        if sid and any(pp["p"] == p for pp in series[sid]["anios"].get(y, [])):
            porserie[sid].append((y, p, m, x))
    for sid, lst in porserie.items():
        y = max(t[0] for t in lst)
        p = sorted({t[1] for t in lst if t[0] == y}, key=lambda q: (periodicidad(q) != "Anual", q))[0]
        out = {"anio": y, "periodo": p, "mods": {}}
        for yy, pp, m, x in lst:
            if yy == y and pp == p:
                out["mods"][m] = {"nombre": fix(x["module_name"]), "n": x.get("n_rows"), "v": [[a["name"], fix(a.get("label") or "")] for a in x["variables"]]}
        json.dump(out, open(RAIZ / "vars" / f"{sid}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        series[sid]["ref"] = [y, p]

    # cobertura por serie y tamaño de muestra del periodo (cuando hay diccionario de ese periodo)
    COB = json.load(open(RAIZ / "scripts" / "cobertura.json", encoding="utf-8"))["series"]
    for sid, se in series.items():
        c = COB.get(sid)
        if not c: continue
        se["cob"] = {k: v for k, v in c.items() if k != "muestra"}
        if "muestra" in c:
            pat, que = re.compile(c["muestra"][0]), c["muestra"][1]
            for ps in se["anios"].values():
                for p in ps:
                    m = next((m for m in p["mods"] if pat.search(llano(m[1])) and m[3]), None)
                    if m: p["mu"] = [m[3], que, m[1]]
            # descarta tamaños anómalos (diccionarios incompletos): menos de un quinto de la mediana de la serie
            ns = sorted(p["mu"][0] for ps in se["anios"].values() for p in ps if "mu" in p)
            for ps in se["anios"].values():
                for p in ps:
                    if "mu" in p and p["mu"][0] < ns[len(ns) // 2] / 5: del p["mu"]
    sin_cob = [s for s in series if s not in COB]

    fams = []
    familias = F["familias"] + ([{"id": "otras", "ambito": "hog", "sigla": "Otras", "nombre": "Encuestas nuevas sin clasificar",
                                   "que": "Encuestas que aparecieron en el portal y todavía no se ubican en una familia (editar scripts/familias.json).",
                                   "unidades": "Ver la ficha técnica.", "cobertura": "Ver la ficha técnica.", "periodicidad": "Ver la ficha técnica.",
                                   "ojo": "Clasificarlas en scripts/familias.json y volver a construir.", "usos": [], "series": []}] if sin_clasificar else [])
    for fam in familias:
        ss = [series[s["id"]] for s in fam["series"]] + [s for s in series.values() if s["fam"] == fam["id"] and s["tipo"] == "Sin clasificar"]
        ss = [s for s in ss if s["anios"]]
        for s in ss: s["anios"] = {y: s["anios"][y] for y in sorted(s["anios"])}
        if ss:
            fam2 = {k: v for k, v in fam.items() if k != "series"}; fam2["series"] = ss; fams.append(fam2)
    vacias = [s for s in series.values() if not s["anios"] and s["tipo"] != "Sin clasificar"]
    leido = cat.get("crawled_at", "")[:10]
    out = {"leido": leido, "actualizado": cat.get("actualizado", leido), "ambitos": F["ambitos"], "familias": fams}
    json.dump(out, open(RAIZ / "catalogo.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    n_per = sum(len(ps) for f in fams for s in f["series"] for ps in s["anios"].values())
    print(f"catalogo.json: {len(fams)} familias, {sum(len(f['series']) for f in fams)} series, {n_per} periodos "
          f"({os.path.getsize(RAIZ / 'catalogo.json') // 1024} KB); diccionarios: {len(porserie)} series")
    if vacias: print("Series de familias.json sin datos en el portal:", ", ".join(s["id"] for s in vacias))
    tot = [m for f in fams for s in f["series"] for ps in s["anios"].values() for p in ps for m in p["mods"]]
    print(f"Unidad: {sum(m[6] == 'r' for m in tot)} revisada, {sum(m[6] == 'i' for m in tot)} inferida, "
          f"{sum(not m[5] for m in tot)} por confirmar (de {len(tot)} módulos). Sin texto de cobertura propio: {len(sin_cob)} series.")
    if sin_clasificar:
        print("\nATENCIÓN: encuestas nuevas sin familia (quedan en «Otras»). Agrégalas a scripts/familias.json:")
        for x in sin_clasificar: print("  -", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
