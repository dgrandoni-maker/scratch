"""Overlaps between AOI polygons (pure Python: the Windows package has no shapely). Used by the KML import wizard of the AOI editor.
Polygons are [[lat, lon], ...] open rings. Areas in km2 in a sinusoidal (equal-area) projection centred on the shapes: straight edges between vertices, so expect differences of
around 1% from the areas of the CSV: enough to classify conflicts, not for survey-grade areas."""
import math

KM_LAT = 111.195


def _xy(poly, lon0):
    """Sinusoidal projection centred on lon0: equal-area, so polygon areas are preserved also for tall or high-latitude AOI."""
    return [((lo - lon0) * KM_LAT * math.cos(math.radians(la)), la * KM_LAT) for la, lo in poly]


def _area(p):
    s = 0.0
    for i in range(len(p)):
        x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]; s += x1 * y2 - x2 * y1
    return abs(s) / 2


def _convex(p):
    sg = 0
    for i in range(len(p)):
        (x1, y1), (x2, y2), (x3, y3) = p[i], p[(i + 1) % len(p)], p[(i + 2) % len(p)]
        c = (x2 - x1) * (y3 - y2) - (y2 - y1) * (x3 - x2)
        if abs(c) > 1e-12:
            if sg == 0: sg = 1 if c > 0 else -1
            elif (c > 0) != (sg > 0): return False
    return True


def _clip(subject, clip):
    """Sutherland-Hodgman: subject (any simple polygon) clipped by a CONVEX polygon. The area of the result is the exact intersection area."""
    if _area_signed(clip) < 0: clip = clip[::-1]
    out = subject
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]; inp, out = out, []
        if not inp: break
        inside = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0
        def cut(p, q):
            x1, y1 = p; x2, y2 = q; x3, y3 = a; x4, y4 = b
            d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
            if d == 0: return q
            t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
            return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
        for j in range(len(inp)):
            p, q = inp[j - 1], inp[j]
            if inside(q):
                if not inside(p): out.append(cut(p, q))
                out.append(q)
            elif inside(p): out.append(cut(p, q))
    return out


def _area_signed(p):
    return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p))) / 2


def _pip(x, y, p):
    c = False; j = len(p) - 1
    for i in range(len(p)):
        xi, yi = p[i]; xj, yj = p[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
        j = i
    return c


def bbox(poly):
    la = [p[0] for p in poly]; lo = [p[1] for p in poly]
    return min(la), max(la), min(lo), max(lo)


def intersection_km2(pa, pb, n=90):
    """Area (km2) of the intersection of two polygons. Exact when one of them is convex (most AOI), else a stratified grid estimate."""
    ba, bb = bbox(pa), bbox(pb)
    la0, la1, lo0, lo1 = max(ba[0], bb[0]), min(ba[1], bb[1]), max(ba[2], bb[2]), min(ba[3], bb[3])
    if la0 >= la1 or lo0 >= lo1: return 0.0
    lon0 = (lo0 + lo1) / 2; a, b = _xy(pa, lon0), _xy(pb, lon0)
    if _convex(b): r = _clip(a, b); return _area(r) if len(r) >= 3 else 0.0
    if _convex(a): r = _clip(b, a); return _area(r) if len(r) >= 3 else 0.0
    dla, dlo = (la1 - la0) / n, (lo1 - lo0) / n; tot = 0.0                 # grid in degrees, each cell weighted by its true area
    for i in range(n):
        la = la0 + (i + 0.5) * dla; y = la * KM_LAT; k = KM_LAT * math.cos(math.radians(la)); cell = dla * KM_LAT * dlo * k
        for j in range(n):
            x = (lo0 + (j + 0.5) * dlo - lon0) * k
            if _pip(x, y, a) and _pip(x, y, b): tot += cell
    return tot


def area_km2(poly):
    lo = [p[1] for p in poly]; return _area(_xy(poly, (min(lo) + max(lo)) / 2))


def kind(attrs, area, disaster_category, site_max_area_km2):
    return "disaster" if attrs.get("Category") == disaster_category else ("coverage" if area > site_max_area_km2 else "site")


# ---- classification
DUP_IOU, CONTAINED, MIN_SHARE = 0.85, 0.95, 0.01
LABELS = {"duplicate": "Duplicato", "inside": "Contenuta in un'AOI esistente", "contains": "Contiene un'AOI esistente",
          "partial": "Sovrapposizione parziale", "id": "Solo ID gia' usato", "none": "Nessun conflitto"}
RANK = {"duplicate": 0, "inside": 1, "contains": 2, "partial": 3}


def relation(share_new, share_old, iou):
    if iou >= DUP_IOU: return "duplicate"
    if share_new >= CONTAINED: return "inside"
    if share_old >= CONTAINED: return "contains"
    if max(share_new, share_old) >= MIN_SHARE: return "partial"
    return None


def suggest(rel, kn, ko, share_new, id_clash):
    """(action, reason). Actions: discard, replace, keep, keep_child."""
    if rel == "duplicate": return "discard", "stessa area di un'AOI esistente: tenerle entrambe raddoppierebbe la domanda in quel punto"
    if rel == "inside" and kn == "site" and ko in ("coverage", "disaster"):
        return "keep_child", "sito dentro un'area piu' grande: e' normale (es. un porto in una zona marittima); si collega come figlia"
    if rel == "inside" and kn == ko == "coverage": return "discard", "area di copertura dentro un'altra area di copertura: le stesse celle verrebbero coperte due volte"
    if rel == "inside": return "keep", "contenuta in un'AOI esistente di tipo diverso: probabilmente un oggetto diverso, verifica"
    if rel == "contains": return "keep", "contiene un'AOI esistente: l'area piu' grande e il sito interno sono richieste diverse"
    if rel == "partial" and kn == ko == "coverage" and share_new >= 0.5:
        return "discard", "piu' di meta' dell'area e' gia' coperta da un'altra area di copertura"
    if rel == "partial": return "keep", "sovrapposizione limitata: le due AOI restano richieste distinte"
    if id_clash: return "keep", "nessuna sovrapposizione: si tiene con un ID nuovo"
    return "keep", ""


def analyse(new, existing, disaster_category, site_max_area_km2):
    """new: [{attrs, poly}]; existing: [{id, attrs, poly}] (the set currently in the editor). Returns rows (one per new AOI) and a summary."""
    ex = []
    for e in existing:
        a = area_km2(e["poly"]); ex.append(dict(id=e["id"], name=e["attrs"].get("AOI_Name", ""), poly=e["poly"], bb=bbox(e["poly"]), area=a,
                                                kind=kind(e["attrs"], a, disaster_category, site_max_area_km2)))
    used = {e["id"] for e in ex}; rows = []
    nw = []
    for i, f in enumerate(new):
        a = area_km2(f["poly"]); nw.append(dict(i=i, poly=f["poly"], bb=bbox(f["poly"]), area=a, kind=kind(f["attrs"], a, disaster_category, site_max_area_km2),
                                                id=f["attrs"].get("AOI_ID") or "", name=f["attrs"].get("AOI_Name") or ""))
    for f in nw:
        hits = []
        for e in ex + [dict(g, id=f"(file) {g['id'] or g['name']}", file=True) for g in nw if g["i"] < f["i"]]:     # also duplicates inside the same KML
            b = e["bb"]
            if b[0] >= f["bb"][1] or b[1] <= f["bb"][0] or b[2] >= f["bb"][3] or b[3] <= f["bb"][2]: continue
            it = intersection_km2(f["poly"], e["poly"])
            if it <= 0: continue
            sn, so = it / f["area"] if f["area"] else 0, it / e["area"] if e["area"] else 0; iou = it / (f["area"] + e["area"] - it)
            rel = relation(sn, so, iou)
            if rel: hits.append(dict(id=e["id"], name=e["name"], kind=e["kind"], area=round(e["area"], 1), inter_km2=round(it, 1), share_new=round(sn, 3),
                                     share_old=round(so, 3), iou=round(iou, 3), rel=rel, file=bool(e.get("file"))))
        hits.sort(key=lambda h: (RANK[h["rel"]], -h["share_new"]))
        clash = bool(f["id"]) and f["id"] in used
        rel = hits[0]["rel"] if hits else ("id" if clash else "none")
        act, why = suggest(hits[0]["rel"] if hits else None, f["kind"], hits[0]["kind"] if hits else None, hits[0]["share_new"] if hits else 0, clash)
        if hits and hits[0]["file"] and act == "keep_child": act = "keep"
        rows.append(dict(i=f["i"], id=f["id"], name=f["name"], kind=f["kind"], area=round(f["area"], 1), rel=rel, label=LABELS[rel],
                         id_clash=clash, hits=hits[:6], n_hits=len(hits), action=act, reason=why))
    summary = {LABELS[k]: sum(r["rel"] == k for r in rows) for k in LABELS}
    return dict(rows=rows, summary=summary, thresholds=dict(duplicate_iou=DUP_IOU, contained_share=CONTAINED, min_share=MIN_SHARE))
