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
# Geometry: one threshold. Duplicate = at least SHARE of BOTH areas in common; inside/contains = at least SHARE of one of them; partial = at least MIN_SHARE.
# Category: an overlap between AOI of DIFFERENT categories is compatible (e.g. a military base inside a larger intelligence area: different requests).
# Same category, or a category not yet assigned, is a conflict: duplicates get "discard" pre-selected, containments and large partial
# overlaps are left to the user (no pre-selected action), small partial overlaps are kept.
SHARE, MIN_SHARE, BIG_PARTIAL = 0.85, 0.01, 0.5
LABELS = {"decide": "Da decidere", "duplicate": "Duplicato (stessa categoria)", "partial": "Sovrapposizione parziale (stessa categoria)",
          "compatible": "Compatibile (categoria diversa)", "id": "Solo ID gia' usato", "none": "Nessun conflitto"}
REL = {"duplicate": "duplicato", "inside": "contenuta nell'esistente", "contains": "contiene l'esistente", "partial": "sovrapposizione parziale"}
RANK = {"duplicate": 0, "inside": 1, "contains": 2, "partial": 3}


def relation(share_new, share_old):
    if min(share_new, share_old) >= SHARE: return "duplicate"
    if share_new >= SHARE: return "inside"
    if share_old >= SHARE: return "contains"
    if max(share_new, share_old) >= MIN_SHARE: return "partial"
    return None


def same_cat(a, b): return not a or not b or a == b          # unknown category counts as "same": better to ask


def decide(h, kn):
    """(status, pre-selected action or '' = the user must choose, suggested action, reason) for the strongest hit of a new AOI."""
    rel, ko = h["rel"], h["kind"]
    if not h["same_cat"] and rel == "duplicate":
        return "decide", "", "keep", f"stessa area ma categorie diverse ({h['cat_new']} / {h['cat']}): due richieste diverse o lo stesso oggetto classificato due volte?"
    if not h["same_cat"]:
        return "compatible", "keep", "keep", f"categorie diverse ({h['cat_new'] or '?'} / {h['cat']}): richieste di natura diversa, si tengono entrambe"
    unk = "" if h["cat_new"] else " (categoria non ancora assegnata: assegnala per un giudizio migliore)"
    if rel == "duplicate": return "duplicate", "discard", "discard", "stessa area e stessa categoria: tenerle entrambe raddoppierebbe la domanda" + unk
    if rel == "inside":
        if kn == "coverage" and ko == "coverage": return "decide", "", "discard", "area estesa dentro un'altra della stessa categoria: le celle verrebbero coperte due volte" + unk
        return "decide", "", "keep_child" if kn == "site" else "keep", "piu' piccola dentro un'AOI della stessa categoria: e' un oggetto distinto o lo stesso?" + unk
    if rel == "contains": return "decide", "", "keep", "contiene un'AOI della stessa categoria: e' un oggetto distinto o la stessa area ridisegnata piu' grande?" + unk
    if max(h["share_new"], h["share_old"]) >= BIG_PARTIAL:
        return "decide", "", "discard" if kn == ko == "coverage" else "keep", "sovrapposizione ampia con un'AOI della stessa categoria" + unk
    return "partial", "keep", "keep", "sovrapposizione limitata: le due AOI restano richieste distinte"


def analyse(new, existing, disaster_category, site_max_area_km2):
    """new: [{attrs, poly}]; existing: [{id, attrs, poly}] (the set currently in the editor). Returns rows (one per new AOI) and a summary."""
    ex = []
    for e in existing:
        a = area_km2(e["poly"]); ex.append(dict(id=e["id"], name=e["attrs"].get("AOI_Name", ""), cat=e["attrs"].get("Category") or "", poly=e["poly"], bb=bbox(e["poly"]),
                                                area=a, kind=kind(e["attrs"], a, disaster_category, site_max_area_km2)))
    used = {e["id"] for e in ex}; rows = []; nw = []
    for i, f in enumerate(new):
        a = area_km2(f["poly"]); nw.append(dict(i=i, poly=f["poly"], bb=bbox(f["poly"]), area=a, kind=kind(f["attrs"], a, disaster_category, site_max_area_km2),
                                                id=f["attrs"].get("AOI_ID") or "", name=f["attrs"].get("AOI_Name") or "", cat=f["attrs"].get("Category") or ""))
    for f in nw:
        hits = []
        for e in ex + [dict(g, id=f"(file) {g['id'] or g['name']}", file=True) for g in nw if g["i"] < f["i"]]:     # also duplicates inside the same KML
            b = e["bb"]
            if b[0] >= f["bb"][1] or b[1] <= f["bb"][0] or b[2] >= f["bb"][3] or b[3] <= f["bb"][2]: continue
            it = intersection_km2(f["poly"], e["poly"])
            if it <= 0: continue
            sn, so = it / f["area"] if f["area"] else 0, it / e["area"] if e["area"] else 0
            rel = relation(sn, so)
            if rel: hits.append(dict(id=e["id"], name=e["name"], kind=e["kind"], cat=e["cat"], cat_new=f["cat"], same_cat=same_cat(f["cat"], e["cat"]),
                                     area=round(e["area"], 1), inter_km2=round(it, 1), share_new=round(sn, 3), share_old=round(so, 3), rel=rel, rel_label=REL[rel], file=bool(e.get("file"))))
        hits.sort(key=lambda h: (not h["same_cat"], RANK[h["rel"]], -h["share_new"]))           # conflicts (same category) first
        clash = bool(f["id"]) and f["id"] in used
        if hits:
            status, action, sugg, why = decide(hits[0], f["kind"])
            if hits[0]["file"] and sugg == "keep_child": sugg = "keep"
        else: status, action, sugg, why = ("id", "keep", "keep", "nessuna sovrapposizione: si tiene con un ID nuovo") if clash else ("none", "keep", "keep", "")
        rows.append(dict(i=f["i"], id=f["id"], name=f["name"], cat=f["cat"], kind=f["kind"], area=round(f["area"], 1), status=status, label=LABELS[status],
                         id_clash=clash, hits=hits[:6], n_hits=len(hits), n_conflicts=sum(h["same_cat"] for h in hits), action=action, suggested=sugg, reason=why))
    summary = {LABELS[k]: sum(r["status"] == k for r in rows) for k in LABELS}
    return dict(rows=rows, summary=summary, thresholds=dict(share=SHARE, min_share=MIN_SHARE, big_partial=BIG_PARTIAL))
