"""
Lee los libros Excel de data/ (modelo de datos del informe), valida su coherencia y genera data-bundle.js,
que el sitio carga como <script> (funciona en GitHub Pages y abriendo index.html directamente).

Uso:   pip install openpyxl     (una sola vez)
       python scripts/bundle_data.py            -> valida y regenera data-bundle.js
       python scripts/bundle_data.py --check    -> solo valida
"""
import json, os, sys
from collections import OrderedDict
from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ERR = []


def err(m):
    ERR.append(m)


def hoja(libro, nombre):
    """Filas de una hoja como lista de dicts (celdas vacías = None; texto sin espacios sobrantes)."""
    wb = load_workbook(os.path.join(DATA, libro), data_only=True, read_only=True)
    if nombre not in wb.sheetnames:
        err("%s: falta la hoja '%s'" % (libro, nombre)); return []
    it = wb[nombre].iter_rows(values_only=True)
    cols = [c for c in next(it, [])]
    filas = []
    for r in it:
        if all(v is None or v == "" for v in r):
            continue
        d = OrderedDict()
        for c, v in zip(cols, r):
            if c is None:
                continue
            d[c] = (v.strip() if isinstance(v, str) else v) if v != "" else None
        filas.append(d)
    return filas


def texto(v):
    if v is None: return None
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return str(v)


def num(v):
    if v is None: return None
    return int(v) if isinstance(v, float) and v.is_integer() else v


def ordenar(rows, *claves):
    return sorted(rows, key=lambda r: tuple(r[c] if r[c] is not None else 0 for c in claves))


def meta(libro):
    return {r["clave"]: r["valor"] for r in hoja(libro, "meta")}


def limpiar(r, textos=(), nums=()):
    d = OrderedDict(r)
    for k in textos:
        if k in d: d[k] = texto(d[k])
    for k in nums:
        if k in d: d[k] = num(d[k])
    return d


def construir():
    P = OrderedDict()
    # ---------------- PDI
    f = "pdi/pdi.xlsx"
    ident = {r["clave"]: r["valor"] for r in hoja(f, "identidad")}
    for k in ("proposito", "mision", "vision"): P[k] = ident.get(k)
    P["valores"] = [[r["valor"], r["descripcion"]] for r in ordenar(hoja(f, "valores"), "orden")]
    metas = hoja(f, "metas"); objs = hoja(f, "objetivos"); lineas = []
    for l in hoja(f, "lineas"):
        d = limpiar(l, textos=("id", "icono"), nums=("n",)); d["objetivos"] = []
        for o in ordenar([o for o in objs if o["linea_id"] == l["id"]], "orden"):
            d["objetivos"].append(OrderedDict(id=o["id"], nombre=o["nombre"], metas=[m["meta"] for m in ordenar([m for m in metas if m["objetivo_id"] == o["id"]], "orden")]))
        lineas.append(d)
    P["lineas"] = lineas
    P["ciclo"] = [OrderedDict(t=r["titulo"], d=r["descripcion"], x=r["detalle"]) for r in ordenar(hoja(f, "ciclo"), "orden")]
    P["hallazgos"] = [[texto(r["dato"]), r["texto"]] for r in ordenar(hoja(f, "hallazgos"), "orden")]
    P["dofa"] = None
    P["pestel"] = None
    P["tendencias"] = [r["tendencia"] for r in ordenar(hoja(f, "tendencias"), "orden")]
    P["pei"] = [[r["desafio"]] + [x.strip() for x in (r["lineas"] or "").split(",") if x.strip()] for r in ordenar(hoja(f, "pei"), "orden")]
    P["hitos"] = [[texto(r["anio"]), r["hito"]] for r in ordenar(hoja(f, "hitos"), "orden")]
    # ---------------- CONTEXTO
    f = "contexto/contexto.xlsx"
    P["dofa"] = OrderedDict((q, [r["factor"] for r in ordenar([r for r in hoja(f, "dofa") if r["cuadrante"] == q], "orden")]) for q in "FODA")
    pes = ordenar(hoja(f, "pestel"), "orden"); ph = hoja(f, "pestel_hallazgos")
    P["pestel"] = [[r["letra"], r["nombre"], [h["hallazgo"] for h in ordenar([h for h in ph if h["categoria"] == r["orden"]], "orden")]] for r in pes]
    d26i = hoja(f, "dofa_2026_items"); d26 = OrderedDict()
    for r in hoja(f, "dofa_2026"):
        d26[r["cuadrante"]] = OrderedDict(nombre=r["nombre"], estrategia=r["estrategia"], color=r["color"], tx=r["tx"],
                                         items=[[i["codigo"], i["factor"], num(i["valor"])] for i in ordenar([i for i in d26i if i["cuadrante"] == r["cuadrante"]], "orden")])
    P["dofa26"] = d26
    temas = hoja(f, "pestel_2026_temas"); items = hoja(f, "pestel_2026_items"); p26 = []
    for r in ordenar(hoja(f, "pestel_2026"), "orden"):
        tl = []
        for t in ordenar([t for t in temas if t["categoria"] == r["orden"]], "orden"):
            its = ordenar([i for i in items if i["categoria"] == r["orden"] and i["tema_orden"] == t["orden"]], "orden")
            tl.append([t["tema"], [[i["hallazgo"], i["tipo"]] for i in its]])
        p26.append(OrderedDict(l=r["letra"], n=r["nombre"], temas=tl))
    P["pestel26"] = p26
    # ---------------- PROYECTOS
    f = "proyectos/proyectos.xlsx"
    P["proyectosMeta"] = meta(f)
    P["proyectos"] = [limpiar(r, textos=("gid",)) for r in hoja(f, "proyectos")]
    # ---------------- CMI
    f = "cmi/cmi.xlsx"; m = meta(f)
    P["cmiMeta"] = OrderedDict(fuente=m.get("fuente"), anio=texto(m.get("anio")), extraido=texto(m.get("extraido")), cortes=[c.strip() for c in (m.get("cortes") or "").split(",") if c.strip()])
    NULOS = ("cumplimiento", "corte", "cierre", "meta", "ejecucion")
    P["cmi"] = [OrderedDict((k, ("" if v is None and k not in NULOS else v)) for k, v in limpiar(r, textos=("id", "corte", "cierre")).items()) for r in hoja(f, "indicadores")]
    # ---------------- RETOS
    f = "retos/retos.xlsx"; m = meta(f); R = OrderedDict()
    for k in ("anio", "corte", "fuente", "extraido"): R[k] = texto(m.get(k))
    R["institucional"] = OrderedDict((k, num(v)) for k, v in hoja(f, "institucional")[0].items())
    obj = hoja(f, "objetivos"); R["lineas"] = []
    for r in ordenar(hoja(f, "lineas"), "orden"):
        R["lineas"].append(OrderedDict(nombre=r["linea"], retos=num(r["retos"]), real=num(r["real"]), esperado=num(r["esperado"]), cumplimiento=num(r["cumplimiento"]), areas=num(r.get("areas")),
                                       objetivos=[OrderedDict(nombre=o["objetivo"], real=num(o["real"]), esperado=num(o["esperado"]), cumplimiento=num(o["cumplimiento"])) for o in ordenar([o for o in obj if o["linea"] == r["linea"]], "orden")]))
    R["unidades"] = [limpiar(r) for r in hoja(f, "unidades")]
    P["retos"] = R
    # ---------------- FICHAS
    f = "fichas/fichas.xlsx"
    P["fichasMeta"] = meta(f)
    fases = hoja(f, "fases"); tareas = hoja(f, "tareas"); ents = hoja(f, "entregables"); fichas = OrderedDict()
    for r in hoja(f, "fichas"):
        g = texto(r["gid"]); rep = OrderedDict((k[len("reporte_"):], v) for k, v in r.items() if k.startswith("reporte_"))
        tg = lambda t: [OrderedDict((k, num(v)) for k, v in (("actividad", x["actividad"]), ("fase", x["fase"]), ("vence", texto(x["vence"])), ("dias", x["dias"])) if not (k == "dias" and v is None))
                        for x in ordenar([x for x in tareas if texto(x["gid"]) == g and x["tipo"] == t], "orden")]
        fichas[g] = OrderedDict(
            reporte=(OrderedDict((k, ("" if v is None else texto(v))) for k, v in rep.items()) if rep.get("titulo") else None),
            fases=[OrderedDict(nombre=x["fase"], inicio=texto(x["inicio"]), fin=texto(x["fin"]), tareas=num(x["tareas"]), completadas=num(x["completadas"])) for x in ordenar([x for x in fases if texto(x["gid"]) == g], "orden")],
            tareas=OrderedDict(total=num(r["tareas_total"]), completadas=num(r["tareas_completadas"]), proximas=num(r["tareas_proximas"]), vencidas=num(r["tareas_vencidas"])),
            proximas=tg("proximas"), vencidas=tg("vencidas"), pendientes=tg("pendientes"),
            entregables=[e["entregable"] for e in ordenar([e for e in ents if texto(e["gid"]) == g], "orden")])
    P["fichas"] = fichas
    return P


def validar(P):
    ids = [l["id"] for l in P["lineas"]]
    if len(ids) != len(set(ids)): err("pdi: ids de línea duplicados")
    for l in P["lineas"]:
        for o in l["objetivos"]:
            if not o["metas"]: err("pdi: el objetivo '%s' no tiene metas" % o["id"])
    gids = [p["gid"] for p in P["proyectos"]]
    if len(gids) != len(set(gids)): err("proyectos: gid duplicado")
    for p in P["proyectos"]:
        if p["linea"] not in ids: err("proyectos: línea inválida '%s' en %s" % (p["linea"], p["nombre"]))
        if p["gid"] not in P["fichas"]: err("fichas: el proyecto '%s' no tiene ficha" % p["nombre"])
        for k in ("real", "esperado"):
            if p[k] is not None and not (0 <= p[k] <= 100): err("proyectos: %s fuera de rango en %s" % (k, p["nombre"]))
        if p["inicio"] and p["fin"] and str(p["inicio"]) > str(p["fin"]): err("proyectos: fechas invertidas en %s" % p["nombre"])
    for g in P["fichas"]:
        if g not in gids: err("fichas: ficha '%s' sin proyecto" % g)
    cids = [c["id"] for c in P["cmi"]]
    if len(cids) != len(set(cids)): err("cmi: id de indicador duplicado")
    for c in P["cmi"]:
        if c["linea"] not in ids: err("cmi: línea inválida en indicador %s" % c["id"])
        if c["cumplimiento"] is not None and c["nivel"] is None: err("cmi: indicador %s con cumplimiento y sin nivel" % c["id"])
    for k in ("proyectosMeta", "cmiMeta", "fichasMeta", "retos"):
        if not P[k].get("extraido"): err("%s: falta la fecha de extracción" % k)


def main():
    P = construir(); validar(P)
    print("Líneas %d · objetivos %d · proyectos %d · fichas %d · indicadores CMI %d · unidades %d" % (
        len(P["lineas"]), sum(len(l["objetivos"]) for l in P["lineas"]), len(P["proyectos"]), len(P["fichas"]), len(P["cmi"]), len(P["retos"]["unidades"])))
    if ERR:
        print("\nERRORES (%d):" % len(ERR)); [print(" -", e) for e in ERR]; sys.exit(1)
    if "--check" in sys.argv:
        print("OK: datos coherentes"); return
    out = os.path.join(ROOT, "data-bundle.js")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("// Generado por scripts/bundle_data.py desde los libros Excel de data/ — NO editar a mano.\n// Para actualizar: editar el Excel y ejecutar  python scripts/bundle_data.py\n")
        f.write("window.PDI26 = " + json.dumps(P, ensure_ascii=False, indent=1) + ";\n")
    print("OK: data-bundle.js regenerado (%d KB)" % (os.path.getsize(out) // 1024))


if __name__ == "__main__":
    main()
