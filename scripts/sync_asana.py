"""
Sincroniza el portafolio de Asana «PDI 2026 - 2030» con los libros Excel del informe:
  data/proyectos/proyectos.xlsx  (hojas meta, proyectos)
  data/fichas/fichas.xlsx        (hojas meta, fichas, fases, tareas; 'entregables' no se toca)
y después hay que ejecutar scripts/bundle_data.py (el workflow diario lo hace).

Uso:
  ASANA_TOKEN=...  python scripts/sync_asana.py --discover   # lista portafolios y campos personalizados (para ajustar asana_config.json)
  ASANA_TOKEN=...  python scripts/sync_asana.py              # sincroniza
  ASANA_TOKEN=...  python scripts/sync_asana.py --dry-run    # muestra qué cambiaría, sin escribir

Variables: ASANA_TOKEN (obligatoria, token personal), ASANA_PORTFOLIO_GID (opcional; si falta se busca por nombre).
Requiere: pip install requests openpyxl
"""
import datetime as dt
import json
import os
import sys
import time
import unicodedata

import requests
from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "asana_config.json")
API = "https://app.asana.com/api/1.0"
HOY = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date()  # hora de Colombia
AVISOS = []


def aviso(m):
    AVISOS.append(m)
    print("AVISO:", m)


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace("%", " ").split())


# ---------------------------------------------------------------- Asana API
S = requests.Session()


def get(path, **params):
    """GET con paginación; devuelve la lista completa de 'data'."""
    params.setdefault("limit", 100)
    out, url = [], API + path
    while url:
        for intento in range(5):
            r = S.get(url, params=params, headers={"Authorization": "Bearer " + os.environ["ASANA_TOKEN"]}, timeout=60)
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", "10"))); continue
            break
        if r.status_code >= 400:
            sys.exit("Asana %s -> HTTP %s: %s" % (path, r.status_code, r.text[:300]))
        j = r.json()
        d = j.get("data")
        if isinstance(d, list):
            out += d
        else:
            return d
        nxt = (j.get("next_page") or {}).get("uri")
        url, params = nxt, {}
    return out


def buscar_portafolio(cfg):
    gid = os.environ.get("ASANA_PORTFOLIO_GID") or cfg.get("portfolio_gid")
    if gid:
        return gid
    ws = get("/workspaces")
    for w in ws:
        for p in get("/portfolios", workspace=w["gid"], owner="me", opt_fields="name"):
            if norm(p["name"]) == norm(cfg["portfolio_nombre"]):
                return p["gid"]
    sys.exit("No se encontró el portafolio '%s' (ejecuta --discover o define ASANA_PORTFOLIO_GID)." % cfg["portfolio_nombre"])


def discover(cfg):
    for w in get("/workspaces"):
        print("Workspace", w["gid"], w["name"])
        for p in get("/portfolios", workspace=w["gid"], owner="me", opt_fields="name"):
            print("  Portafolio", p["gid"], p["name"])
    gid = buscar_portafolio(cfg)
    items = get("/portfolios/%s/items" % gid, opt_fields="name,custom_fields.name,custom_fields.resource_subtype,custom_fields.display_value,custom_fields.number_value")
    print("\nPortafolio", gid, "-", len(items), "proyectos. Campos personalizados del primer proyecto:")
    for cf in (items[0].get("custom_fields") or []) if items else []:
        print("  - %-35s %-12s ejemplo: %s" % (cf["name"], cf.get("resource_subtype"), cf.get("display_value")))


# ---------------------------------------------------------------- utilidades de mapeo
def campo(p, nombres):
    """Primer custom field del proyecto cuyo nombre coincide (normalizado) con alguno de 'nombres'."""
    objetivo = [norm(n) for n in nombres]
    for cf in p.get("custom_fields") or []:
        if norm(cf.get("name")) in objetivo:
            return cf
    return None


def numero(cf):
    if not cf or cf.get("number_value") is None:
        return None
    return float(cf["number_value"])


def texto(cf):
    if not cf:
        return None
    ev = cf.get("enum_value")
    if ev and ev.get("name"):
        return ev["name"]
    return cf.get("display_value") or cf.get("text_value")


def a_entero(x):
    return None if x is None else int(round(x))


def fecha(s):
    return s[:10] if s else None


# ---------------------------------------------------------------- Excel
def leer_hoja(libro, hoja):
    wb = load_workbook(os.path.join(DATA, libro), data_only=True)
    ws = wb[hoja]
    filas = list(ws.iter_rows(values_only=True))
    cols = list(filas[0])
    return cols, [dict(zip(cols, r)) for r in filas[1:] if any(v is not None for v in r)]


def escribir_hojas(libro, hojas, dry):
    """hojas = {nombre: (cols, [dict])}; reemplaza el contenido de esas hojas y deja las demás intactas."""
    ruta = os.path.join(DATA, libro)
    wb = load_workbook(ruta)
    for nombre, (cols, filas) in hojas.items():
        ws = wb[nombre]
        ws.delete_rows(1, ws.max_row)
        ws.append(cols)
        for f in filas:
            ws.append([f.get(c) for c in cols])
    if not dry:
        wb.save(ruta)


def meta_con(libro, cambios):
    cols, filas = leer_hoja(libro, "meta")
    d = {f["clave"]: f["valor"] for f in filas}
    d.update(cambios)
    return ["clave", "valor"], [{"clave": k, "valor": v} for k, v in d.items()]


# ---------------------------------------------------------------- principal
def main():
    cfg = json.load(open(CFG_PATH, encoding="utf-8"))
    if not os.environ.get("ASANA_TOKEN"):
        sys.exit("Falta la variable de entorno ASANA_TOKEN.")
    if "--discover" in sys.argv:
        return discover(cfg)
    dry = "--dry-run" in sys.argv

    pcols, previos = leer_hoja("proyectos/proyectos.xlsx", "proyectos")
    prev = {str(p["gid"]): p for p in previos}
    fcols, fprev = leer_hoja("fichas/fichas.xlsx", "fichas")
    fprev = {str(f["gid"]): f for f in fprev}

    gid_pf = buscar_portafolio(cfg)
    items = get("/portfolios/%s/items" % gid_pf, opt_fields=",".join([
        "name", "permalink_url", "start_on", "due_on", "archived", "completed",
        "custom_fields.name", "custom_fields.resource_subtype", "custom_fields.number_value",
        "custom_fields.text_value", "custom_fields.display_value", "custom_fields.enum_value.name"]))
    items = [i for i in items if not i.get("archived")]
    print("Asana: %d proyectos en el portafolio (antes: %d)." % (len(items), len(prev)))
    if prev and len(items) < 0.5 * len(prev):
        sys.exit("Abortado: el portafolio devolvió menos de la mitad de los proyectos conocidos (%d vs %d); no se sobrescribe." % (len(items), len(prev)))

    F = cfg["campos"]
    filas_p, filas_f, filas_fases, filas_t = [], [], [], []
    for p in items:
        gid = p["gid"]
        ant = prev.get(gid, {})
        real, esp, spi = (numero(campo(p, F[k])) for k in ("real", "esperado", "spi"))
        p["_n"] = (real, esp, spi)
        p["_ant"] = ant
    # Si los porcentajes llegan como fracción (0-1) en todos los proyectos, se pasan a 0-100.
    vals = [v for p in items for v in p["_n"][:2] if v is not None]
    escala = 100 if (vals and max(vals) <= 1.0 and cfg.get("fraccion_a_porcentaje", True)) else 1

    hoy = HOY.isoformat()
    for p in items:
        gid, ant = p["gid"], p["_ant"]
        real, esp, spi = p["_n"]
        real = a_entero(real * escala) if real is not None else ant.get("real")
        esp = a_entero(esp * escala) if esp is not None else ant.get("esperado")
        if spi is None:
            spi = round(real / esp, 2) if real is not None and esp else ant.get("spi")
        # línea
        ln = None
        txt = norm(texto(campo(p, F["linea"])) or "")
        for clave, lid in cfg["lineas"].items():
            if clave in txt:
                ln = lid
        ln = ln or ant.get("linea")
        if not ln:
            aviso("Proyecto '%s' (%s) sin línea estratégica reconocible: se omite hasta que tenga el campo o se agregue a mano al Excel." % (p["name"], gid))
            continue
        estado = texto(campo(p, F["estado"])) or ant.get("estado") or "Ejecución"
        unidad = texto(campo(p, F["unidad"])) or ant.get("unidad")
        il = texto(campo(p, F["ilumno"]))
        il = ("SI" if norm(il) in ("si", "yes", "true", "1") else "NO") if il else ant.get("ilumno")
        filas_p.append(dict(gid=gid, nombre=p["name"], linea=ln, estado=estado, real=real, esperado=esp, spi=spi,
                            inicio=fecha(p.get("start_on")) or ant.get("inicio"), fin=fecha(p.get("due_on")) or ant.get("fin"),
                            unidad=unidad, ilumno=il, url=p.get("permalink_url") or ant.get("url")))

        # ---- ficha: secciones (fases) y tareas
        secs = get("/projects/%s/sections" % gid, opt_fields="name")
        tareas = get("/projects/%s/tasks" % gid, opt_fields="name,completed,due_on,start_on,parent.gid,memberships.project.gid,memberships.section.name")
        tareas = [t for t in tareas if not t.get("parent")]
        def seccion(t):
            for m in t.get("memberships") or []:
                if (m.get("project") or {}).get("gid") == gid and m.get("section"):
                    return m["section"]["name"]
            return ""
        orden = {s["name"]: i for i, s in enumerate(secs)}
        por_fase = {}
        for t in tareas:
            por_fase.setdefault(seccion(t), []).append(t)
        n_fase = 0
        for nombre, ts in sorted(por_fase.items(), key=lambda kv: orden.get(kv[0], 99)):
            fechas = [d for t in ts for d in (t.get("start_on"), t.get("due_on")) if d]
            if not fechas:
                continue
            n_fase += 1
            filas_fases.append(dict(gid=gid, orden=n_fase, fase=nombre or "Sin sección", inicio=min(fechas), fin=max(fechas),
                                    tareas=len(ts), completadas=sum(1 for t in ts if t["completed"])))
        abiertas = [t for t in tareas if not t["completed"]]
        con_fecha = sorted((t for t in abiertas if t.get("due_on")), key=lambda t: t["due_on"])
        prox = [t for t in con_fecha if hoy <= t["due_on"] <= (HOY + dt.timedelta(days=30)).isoformat()]
        venc = [t for t in con_fecha if t["due_on"] < hoy]
        def fila(tipo, t, i):
            d = (HOY - dt.date.fromisoformat(t["due_on"])).days if tipo == "vencidas" else None
            return dict(gid=gid, tipo=tipo, orden=i, actividad=t["name"], fase=seccion(t), vence=t.get("due_on"), dias=d)
        for tipo, lst in (("proximas", prox), ("vencidas", venc), ("pendientes", sorted(abiertas, key=lambda t: t.get("due_on") or "9999"))):
            for i, t in enumerate(lst, 1):
                filas_t.append(fila(tipo, t, i))
        # último reporte de estado
        rep = get("/status_updates", parent=gid, opt_fields="title,text,created_at")
        rep = sorted(rep, key=lambda r: r.get("created_at") or "")[-1:] or [None]
        rep = rep[0]
        a = fprev.get(gid, {})
        filas_f.append(dict(gid=gid, tareas_total=len(tareas), tareas_completadas=sum(1 for t in tareas if t["completed"]),
                            tareas_proximas=len(prox), tareas_vencidas=len(venc),
                            reporte_titulo=rep["title"] if rep else a.get("reporte_titulo"),
                            reporte_fecha=fecha(rep["created_at"]) if rep else a.get("reporte_fecha"),
                            reporte_resumen=rep["text"] if rep else a.get("reporte_resumen"),
                            reporte_proximos=a.get("reporte_proximos")))
        print("  ok:", p["name"], "| real", real, "esperado", esp, "| tareas", len(tareas))

    if not filas_p:
        sys.exit("Abortado: no quedó ningún proyecto válido.")
    gids = {f["gid"] for f in filas_p}
    filas_f = [f for f in filas_f if f["gid"] in gids]

    tcols = lambda libro, hoja: leer_hoja(libro, hoja)[0]
    escribir_hojas("proyectos/proyectos.xlsx", {
        "proyectos": (pcols, filas_p),
        "meta": meta_con("proyectos/proyectos.xlsx", {"seguimiento": hoy, "extraido": hoy})}, dry)
    escribir_hojas("fichas/fichas.xlsx", {
        "fichas": (fcols, filas_f),
        "fases": (tcols("fichas/fichas.xlsx", "fases"), filas_fases),
        "tareas": (tcols("fichas/fichas.xlsx", "tareas"), filas_t),
        "meta": meta_con("fichas/fichas.xlsx", {"corte": hoy, "extraido": hoy})}, dry)
    print("%s: %d proyectos, %d fases, %d tareas." % ("DRY-RUN (sin escribir)" if dry else "Excel actualizados", len(filas_p), len(filas_fases), len(filas_t)))
    if AVISOS and os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("### Avisos de sincronización Asana\n" + "\n".join("- " + a for a in AVISOS) + "\n")


if __name__ == "__main__":
    main()
