"""Lee el número de registros y de variables de los módulos que no tienen diccionario indexado.

No descarga los módulos completos: con peticiones parciales (HTTP Range) lee el índice del zip y la cabecera
del archivo de datos (STATA .dta o SPSS .sav), donde vienen el número de observaciones y de variables (en SPSS, las
cadenas muy largas ocupan varios segmentos y se cuentan una vez). Cuando el zip trae varios archivos, toma el
principal: el que no es de deflactores ni tablas auxiliares y cuyo nombre es la raíz de otro más una o dos letras
(enaho01a-2011-300 frente a enaho01a-2011-300a); si no hay raíz, el primero. Es la misma regla que dan los
diccionarios del índice: se verificó en 46 módulos para registros y en 60 para variables.

Uso:  python scripts/registros.py      (luego python scripts/construir.py)
Salida: datos/registros.json
Autor: Dante Baldeon Molleda, Principal Data Scientist
"""
import json
import re
import struct
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

RAIZ = Path(__file__).resolve().parent.parent
URL = "https://proyectos.inei.gob.pe/iinei/srienaho/descarga/{fmt}/{code}.zip"


def rango(url, a, b=None):
    r = Request(url, headers={"Range": f"bytes={a}" if b is None else f"bytes={a}-{b}", "User-Agent": "Mozilla/5.0"})
    with urlopen(r, timeout=60) as f:
        return f.read(), f.headers.get("Content-Range", "")


def nvars_sav(h, le):
    e = "<" if le else ">"; i32 = lambda q: struct.unpack(e + "i", h[q:q + 4])[0]
    p, c = 176, 0
    while p + 32 <= len(h) and i32(p) == 2:
        ty, hl, nm = i32(p + 4), i32(p + 8), i32(p + 12); p += 32
        if hl == 1: p += 4 + -(-i32(p) // 4) * 4
        p += abs(nm) * 8
        if ty != -1: c += 1
    extra = 0
    while p + 4 <= len(h):
        t = i32(p)
        if t == 3:
            n = i32(p + 4); p += 8
            for _ in range(n): p += 8 + -(-(h[p + 8] + 1) // 8) * 8
        elif t == 4: p += 8 + i32(p + 4) * 4
        elif t == 6: p += 8 + i32(p + 4) * 80
        elif t == 7:
            sub, sz, cnt = i32(p + 4), i32(p + 8), i32(p + 12)
            if sub == 14:
                for par in re.split(r"[\t\0]+", h[p + 16:p + 16 + sz * cnt].decode("latin1")):
                    m = re.match(r"^(.+)=0*(\d+)$", par)
                    if m: extra += -(-int(m.group(2)) // 252) - 1
            p += 16 + sz * cnt
        else: break
        if p > len(h): return None
    return c - extra if p + 4 <= len(h) else None


def cabecera(h):
    """(registros, variables) leídos de la cabecera del archivo."""
    if h.startswith(b"<stata_dta>"):
        rel = int(re.search(rb"<release>(\d+)</release>", h).group(1)); e = "<" if b"<byteorder>LSF" in h else ">"
        k, n = h.index(b"<K>") + 3, h.index(b"<N>") + 3
        return (struct.unpack(e + ("Q" if rel >= 118 else "I"), h[n:n + (8 if rel >= 118 else 4)])[0],
                struct.unpack(e + ("I" if rel >= 119 else "H"), h[k:k + (4 if rel >= 119 else 2)])[0])
    if 102 <= h[0] <= 115:
        e = "<" if h[1] == 2 else ">"
        return struct.unpack(e + "I", h[6:10])[0], struct.unpack(e + "H", h[4:6])[0]
    if h[:4] in (b"$FL2", b"$FL3"):
        le = struct.unpack("<i", h[64:68])[0] in (2, 3)
        n = struct.unpack(("<" if le else ">") + "i", h[80:84])[0]
        return (n if n >= 0 else None), nvars_sav(h, le)
    return None, None


def archivos(fmt, code):
    url = URL.format(fmt=fmt, code=code)
    tail, cr = rango(url, "-65536"); total = int(cr.split("/")[-1])
    e = tail.rfind(b"PK\x05\x06"); nent, cdsz, cdoff = struct.unpack("<HII", tail[e + 10:e + 20])
    ini = total - len(tail)
    cd = tail[cdoff - ini:cdoff - ini + cdsz] if cdoff >= ini else rango(url, cdoff, cdoff + cdsz - 1)[0]
    o, out = 0, []
    for _ in range(nent):
        meth, = struct.unpack("<H", cd[o + 10:o + 12]); csize, = struct.unpack("<I", cd[o + 20:o + 24])
        nl, xl, cl = struct.unpack("<HHH", cd[o + 28:o + 34]); lo, = struct.unpack("<I", cd[o + 42:o + 46])
        name = cd[o + 46:o + 46 + nl].decode("latin1"); o += 46 + nl + xl + cl
        if not re.search(r"\.(dta|sav)$", name, re.I): continue
        sav = name.lower().endswith(".sav"); lim, need = (1048576, 3000000) if sav else (32768, 4096)
        lh, _ = rango(url, lo, lo + 30 + 1024 + min(csize, lim))
        ds = 30 + struct.unpack("<H", lh[26:28])[0] + struct.unpack("<H", lh[28:30])[0]
        comp = lh[ds:ds + min(csize, lim)]
        h = comp[:need] if meth == 0 else zlib.decompressobj(-15).decompress(comp, need)
        try: n, k = cabecera(h)
        except Exception: n, k = None, None
        out.append((name.split("/")[-1], n, k))
    return out


def principal(fs):
    st = lambda n: re.sub(r"[-_\s]", "", re.sub(r"\.(dta|sav)$", "", n.lower()))
    c = [f for f in fs if not re.search(r"deflac|deflat|ubigeo|tabla", f[0], re.I)]
    if not c: return None
    raiz = [f for f in c if any(g is not f and st(g[0]).startswith(st(f[0])) and re.fullmatch("[a-z]{1,2}", st(g[0])[len(st(f[0])):]) for g in c)]
    return sorted(raiz, key=lambda f: len(st(f[0])))[0] if raiz else c[0]


def main():
    C = json.load(open(RAIZ / "catalogo.json", encoding="utf-8"))
    pend = [("STATA" if "T" in m[2] else "SPSS", m[0]) for f in C["familias"] for s in f["series"]
            for ps in s["anios"].values() for p in ps for m in p["mods"] if (m[3] is None or m[4] is None) and re.search("[TS]", m[2] or "")]
    print(f"Módulos sin número de registros o de variables: {len(pend)}")

    def uno(t):
        for fmt in (t[0], "SPSS" if t[0] == "STATA" else "STATA"):
            try:
                p = principal(archivos(fmt, t[1])); return t[1], (p[1], p[2]) if p else (None, None)
            except Exception: pass
        return t[1], (None, None)

    with ThreadPoolExecutor(8) as ex: res = dict(ex.map(uno, pend))
    dest = RAIZ / "datos" / "registros.json"
    prev = json.load(open(dest, encoding="utf-8")) if dest.exists() else {}
    reg, var = prev.get("registros", {}), prev.get("variables", {})
    reg.update({c: v[0] for c, v in res.items() if v[0] is not None}); var.update({c: v[1] for c, v in res.items() if v[1] is not None})
    json.dump({"_nota": "Número de registros y de variables del archivo principal de cada módulo, leídos de la cabecera del archivo STATA o SPSS del portal del INEI (scripts/registros.py). Solo módulos sin diccionario indexado.",
               "leido": date.today().isoformat(), "registros": reg, "variables": var}, open(dest, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"Leídos: {sum(v[0] is not None for v in res.values())} registros y {sum(v[1] is not None for v in res.values())} variables de {len(res)} módulos. Guardado en {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
