#!/usr/bin/env python3
"""Local web interface for the simulator: edit parameters (with the YAML comments as help), save scenarios, launch runs, browse results.
Usage: python3 -I web_ui.py [--port 8765]   then open http://127.0.0.1:8765  (listens on localhost only)."""
import argparse, csv, hmac, json, os, re, secrets, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes, yaml
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from simulator.config import load_config, ConfigError, FILES, deep_merge
from simulator.paths import data, resolve, version as prog_version
CFG = os.path.join(HERE, "config"); SCEN = data("scenarios"); SCEN_EX = os.path.join(HERE, "scenarios")    # user scenarios / examples shipped with the program
os.makedirs(SCEN, exist_ok=True)
OUT = data(yaml.safe_load(open(os.path.join(CFG, "output.yaml")))["output_root"])
TOKEN = secrets.token_urlsafe(24)      # sent only inside the page we serve: a page of another site cannot read it
MAX_BODY = 20 * 1024 * 1024
JOB = dict(state="idle", name=None, log=[], started=None, run=None)
LOCK = threading.Lock()


def comments(name):
    """{dotted.path: preceding comment text} read from the YAML source."""
    out, stack, buf = {}, [], []
    for line in open(os.path.join(CFG, f"{name}.yaml"), encoding="utf-8"):
        s = line.rstrip("\n")
        if s.strip().startswith("#"): buf.append(s.strip().lstrip("#").strip()); continue
        m = re.match(r"^(\s*)([A-Za-z0-9_&'\"][^:#]*?):(\s|$)", s)
        if m:
            ind = len(m.group(1)); key = m.group(2).strip("'\"")
            while stack and stack[-1][0] >= ind: stack.pop()
            stack.append((ind, key))
            if buf: out[".".join(k for _, k in stack)] = " ".join(buf)
        buf = []
    return out


def base():
    return {n: dict(values=yaml.safe_load(open(os.path.join(CFG, f"{n}.yaml"), encoding="utf-8")), help=comments(n)) for n in FILES}


def check(scenario, aoi_set=None):
    """Configuration errors (schema + cross-field) and, with a valid configuration, the blocking errors of the input checks run before every simulation."""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, dir=SCEN) as f:
        yaml.safe_dump(scenario, f); p = f.name
    try:
        cfg = load_config(CFG, p)
    except ConfigError as e: return str(e).split("\n")
    except Exception as e: return [f"{type(e).__name__}: {e}"]
    finally: os.unlink(p)
    try:
        from simulator.inputs import check_aoi, check_profiles
        if cfg["planning"]["window_profiles"]["enabled"]:
            try: prof_path(cfg["planning"]["window_profiles"]["file"])
            except ValueError: return [f"planning.window_profiles.file: file non consentito dall'interfaccia ({cfg['planning']['window_profiles']['file']}): usa il file originale o un set in profile_sets/"]
        csv_, kml_ = set_paths(aoi_set); msgs = check_aoi(csv_, kml_, cfg)
        if cfg["planning"]["window_profiles"]["enabled"]: msgs += check_profiles(resolve(cfg["planning"]["window_profiles"]["file"]), csv_, cfg)
        return [f"{c}: {m}" for lv, c, m in msgs if lv == "ERRORE"]
    except Exception as e: return [f"controllo input: {type(e).__name__}: {e}"]


BASE_AOI = (os.path.join(HERE, "..", "input", "AOI_Master_UDM_384.csv"), os.path.join(HERE, "..", "input", "AOI_Master_UDM_384.kml"))
SETS = data("aoi_sets")


def set_paths(name):
    if not name or name == "base": return BASE_AOI
    n = re.sub(r"[^A-Za-z0-9_-]", "_", name); return os.path.join(SETS, n, "AOI.csv"), os.path.join(SETS, n, "AOI.kml")


def set_names():
    return ["base"] + (sorted(d for d in os.listdir(SETS) if os.path.exists(os.path.join(SETS, d, "AOI.csv"))) if os.path.isdir(SETS) else [])


def aoi_layer(name):
    """AOI of a set for the map/editor: attributes, polygon [[lat, lon], ...] (open ring), plus the option lists and geometry thresholds."""
    from simulator.aoiedit import read_set, features_json
    cfg = load_config(CFG); g = cfg["geometry"]; csv_, kml_ = set_paths(name)
    a, polys = read_set(csv_, kml_); feats = features_json(a, polys, g)
    subs = {}
    for r in a.itertuples():
        subs.setdefault(r.Category, set()).add(r.Subcategory if isinstance(r.Subcategory, str) else "")
    opts = dict(categories=sorted(subs), subcategories={k: sorted(x for x in v if x) for k, v in subs.items()}, tiers=sorted(cfg["planning"]["tier_weights"]),
                hazards=sorted({x for x in a.Hazard_Context.dropna().unique()}), disaster_category=g["disaster_category"], site_max_area_km2=g["site_max_area_km2"])
    return dict(set=name or "base", features=feats, options=opts)


def save_set(body):
    from simulator.aoiedit import write_set
    from simulator.inputs import check_aoi, check_profiles
    name = re.sub(r"[^A-Za-z0-9_-]", "_", body.get("name") or "")
    if not name or name == "base": return {"errors": ["scegli un nome per il set (diverso da 'base': i file originali non si modificano)"]}
    feats = body.get("features") or []
    if not feats: return {"errors": ["il set non contiene AOI"]}
    ids = [f["attrs"].get("AOI_ID") for f in feats]; bad = [i for i in ids if not i]
    dup = sorted({i for i in ids if i and ids.count(i) > 1})
    if bad: return {"errors": ["alcune AOI non hanno AOI_ID"]}
    if dup: return {"errors": [f"AOI_ID duplicati: {dup[:8]}"]}
    for f in feats:
        if len(f["poly"]) < 3: return {"errors": [f"{f['attrs'].get('AOI_ID')}: servono almeno 3 vertici"]}
    bcsv, bkml = set_paths(body.get("base_set"))
    write_set(bcsv, bkml, feats, os.path.join(SETS, name))
    csv_, kml_ = set_paths(name); cfg = load_config(CFG)
    msgs = check_aoi(csv_, kml_, cfg)
    if cfg["planning"]["window_profiles"]["enabled"]: msgs += check_profiles(resolve(cfg["planning"]["window_profiles"]["file"]), csv_, cfg)
    return {"errors": [], "saved": name, "checks": [f"[{a}] {c}: {m}" for a, c, m in msgs]}


def delete_set(body):
    import shutil
    name = body.get("name") or ""
    if name in ("", "base"): return {"errors": ["il set 'base' (file originali) non si puo' eliminare"]}
    if name not in set_names(): return {"errors": [f"set non trovato: {name}"]}
    shutil.rmtree(os.path.join(SETS, name)); return {"errors": [], "deleted": name}


PROF_BASE = "../input/Acquisition_Window_Profiles.csv"; PSETS = data("profile_sets")
PCOLS = ["Profile_ID", "Category", "Subcategory", "AR_Mode", "Window_Min_Hours", "Window_Nominal_Hours", "Window_Max_Hours", "Distribution"]


def prof_path(rel):
    """Only the master profile file or a file inside profile_sets/ can be read or written from the UI."""
    rel = (rel or PROF_BASE).replace("\\", "/")
    if rel == PROF_BASE: return os.path.join(HERE, rel)
    m = re.fullmatch(r"profile_sets/([A-Za-z0-9_-]+)\.csv", rel)
    if not m: raise ValueError(f"file profili non consentito: {rel}")
    return os.path.join(PSETS, m.group(1) + ".csv")


def prof_files():
    return [PROF_BASE] + (["profile_sets/" + f for f in sorted(os.listdir(PSETS)) if f.endswith(".csv")] if os.path.isdir(PSETS) else [])


def aoi_pairs(aoi_set=None):
    import pandas as pd
    a = pd.read_csv(set_paths(aoi_set)[0]); a["Subcategory"] = a.Subcategory.fillna("")
    return sorted(set(zip(a.Category, a.Subcategory)))


def prof_rows(rel):
    import pandas as pd
    w = pd.read_csv(prof_path(rel)).fillna("")
    return [{c: (r[c] if c in r else "") for c in PCOLS} for r in w.to_dict("records")]


def prof_check(rows, aoi_set=None):
    """Messages from the same checks run before every simulation + the list of AOI (category, subcategory) pairs without a profile."""
    import pandas as pd
    from simulator.inputs import check_profiles
    cfg = load_config(CFG)
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, dir=data(), encoding="utf-8", newline="") as f:
        pd.DataFrame(rows, columns=PCOLS).to_csv(f, index=False); p = f.name
    try: msgs = check_profiles(p, set_paths(aoi_set)[0], cfg)
    except Exception as e: msgs = [("ERRORE", "profili", f"{type(e).__name__}: {e}")]
    finally: os.unlink(p)
    df = pd.DataFrame(rows, columns=PCOLS); df["Subcategory"] = df.Subcategory.fillna("")
    have = set(zip(df.Category, df.Subcategory)); missing = [list(x) for x in aoi_pairs(aoi_set) if x not in have]
    med = {}
    for cat, g in df.groupby("Category"):
        try: med[cat] = [float(pd.to_numeric(g[c], errors="coerce").median()) for c in ("Window_Min_Hours", "Window_Nominal_Hours", "Window_Max_Hours")]
        except Exception: pass
    return dict(checks=[list(m) for m in msgs], missing=missing, medians=med)


def prof_save(body):
    name = re.sub(r"[^A-Za-z0-9_-]", "_", body.get("name") or "")
    rows = body.get("rows") or []
    if not name: return {"errors": ["scegli un nome per il set di profili"]}
    if not rows: return {"errors": ["la tabella dei profili e' vuota"]}
    import pandas as pd
    os.makedirs(PSETS, exist_ok=True)
    pd.DataFrame(rows, columns=PCOLS).to_csv(os.path.join(PSETS, name + ".csv"), index=False)
    rel = f"profile_sets/{name}.csv"; res = prof_check(rows, body.get("aoi_set"))
    return dict(errors=[], saved=rel, **res)


def prof_delete(body):
    rel = body.get("file") or ""
    if rel == PROF_BASE or not rel.startswith("profile_sets/"): return {"errors": ["il file originale non si puo' eliminare"]}
    p = prof_path(rel)
    if not os.path.exists(p): return {"errors": ["file non trovato"]}
    os.remove(p); return {"errors": [], "deleted": rel}


def parse_kml(body):
    from simulator.aoiedit import parse_kml_text
    try: feats, notes = parse_kml_text(body.get("text") or "")
    except Exception as e: return {"errors": [f"KML non leggibile: {type(e).__name__}: {e}"]}
    return {"errors": [] if feats else ["nessun poligono trovato nel KML"], "features": feats, "notes": notes}


def overlaps(body):
    """KML import wizard: classify every imported AOI against the AOI currently in the editor (and against the other imported ones)."""
    from simulator.overlap import analyse
    g = load_config(CFG)["geometry"]
    try:
        new = [dict(attrs=f.get("attrs") or {}, poly=[[float(p[0]), float(p[1])] for p in f["poly"]]) for f in body.get("new") or []]
        ex = [dict(id=str(f.get("id") or ""), attrs=f.get("attrs") or {}, poly=[[float(p[0]), float(p[1])] for p in f["poly"]]) for f in body.get("existing") or []]
    except Exception as e: return {"errors": [f"geometrie non valide: {type(e).__name__}: {e}"]}
    if any(len(f["poly"]) < 3 for f in new + ex): return {"errors": ["poligoni con meno di 3 vertici"]}
    return dict(analyse(new, ex, g["disaster_category"], g["site_max_area_km2"]), errors=[])


def runs():
    idx = os.path.join(OUT, "runs_index.csv"); rows = list(csv.DictReader(open(idx))) if os.path.exists(idx) else []
    for r in rows:
        d = os.path.join(OUT, r["run"]); r["scenario"] = None
        try: r["scenario"] = json.load(open(os.path.join(d, "Run_Summary.json"))).get("scenario")
        except Exception: pass
        r["links"] = {k: f"/out/{r['run']}/{v}" for k, v in (("explorer", "EO_SAR_Explorer.html"), ("xlsx", "EO_SAR_Simulation.xlsx"), ("kml_ar", "EO_SAR_AR_TimeBar.kmz"), ("kml_scenes", "EO_SAR_Scenes_TimeBar.kmz")) if os.path.exists(os.path.join(d, v))}
        for k, v in (("kml_ar", "EO_SAR_AR_TimeBar.kml"), ("kml_scenes", "EO_SAR_Scenes_TimeBar.kml")):
            if k not in r["links"] and os.path.exists(os.path.join(d, v)): r["links"][k] = f"/out/{r['run']}/{v}"
    return rows[::-1]


def run_job(name, path, aoi_set=None):
    try: _run_job(name, path, aoi_set)
    except Exception as e:
        with LOCK: JOB["log"].append(f"ERRORE interno: {type(e).__name__}: {e}"); JOB["state"] = "failed"


def _run_job(name, path, aoi_set=None):
    if aoi_set and aoi_set not in set_names(): raise ValueError(f"set di AOI sconosciuto: {aoi_set}")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"); env.pop("SCENARIO", None)
    if path: env["SCENARIO"] = path
    cmd = [sys.executable, "-u", os.path.join(HERE, "run_all.py")] + (["--aoi-set", aoi_set] if aoi_set and aoi_set != "base" else [])
    p = subprocess.Popen(cmd, cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in p.stdout:
        with LOCK:
            JOB["log"].append(line.rstrip())
            m = re.match(r"Run folder: (.*)", line)
            if m: JOB["run"] = os.path.basename(m.group(1).strip())
    rc = p.wait()
    with LOCK: JOB["state"] = "done" if rc == 0 else "failed"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, default=str)).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("X-Frame-Options", "DENY"); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(b)

    def allowed_hosts(self):
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def guard(self, post=False):
        """Protection of the local server against other web pages and other machines. Returns True if the request may proceed.
        - Host must be localhost: blocks DNS rebinding (a hostile site resolving its own name to 127.0.0.1) and access by name from the network.
        - POST: Origin (if sent) must be this page; Content-Type JSON and the per-session token in a custom header, which a cross-site page
          can neither add without a CORS preflight (never granted: OPTIONS is not implemented) nor read from our page."""
        host = (self.headers.get("Host") or "").lower()
        if host not in self.allowed_hosts(): self.send(403, {"error": "host non consentito"}); return False
        if not post: return True
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() not in {"http://" + h for h in self.allowed_hosts()}: self.send(403, {"error": "origine non consentita"}); return False
        if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"): self.send(403, {"error": "richiesta da un altro sito"}); return False
        if not (self.headers.get("Content-Type") or "").lower().startswith("application/json"): self.send(415, {"error": "serve Content-Type application/json"}); return False
        if not hmac.compare_digest(self.headers.get("X-CSRF-Token") or "", TOKEN): self.send(403, {"error": "token mancante o non valido: ricarica la pagina"}); return False
        return True

    def do_GET(self):
        if not self.guard(): return
        u = self.path.split("?")[0]
        if u == "/": return self.send(200, open(os.path.join(HERE, "web_ui.html"), "rb").read().replace(b"__CSRF_TOKEN__", TOKEN.encode()).replace(b"__VERSION__", prog_version().encode()), "text/html; charset=utf-8")
        if u.startswith("/brand/"):                         # theme and logos: fixed allowlist of names, never a path built from the request
            n = u[7:]; d = os.path.join(HERE, "brand")
            cands = {"brand.css": ["brand.css"], "logo_leonardo": ["logo_leonardo.svg", "logo_leonardo.png"], "logo_egeos": ["logo_egeos.svg", "logo_egeos.png"]}.get(n, [])
            for f in cands:
                p_ = os.path.join(d, f)
                if os.path.isfile(p_): return self.send(200, open(p_, "rb").read(), mimetypes.guess_type(p_)[0] or "application/octet-stream")
            return self.send(404, {"error": "not found"})
        if u == "/help": return self.send(200, open(os.path.join(HERE, "help.html"), "rb").read(), "text/html; charset=utf-8")
        if u == "/api/config": return self.send(200, base())
        if u == "/api/aoi":
            q = dict(x.split("=", 1) for x in (self.path.split("?", 1)[1].split("&") if "?" in self.path else []) if "=" in x)
            try: return self.send(200, aoi_layer(q.get("set")))
            except Exception as e: return self.send(200, {"error": f"{type(e).__name__}: {e}"})
        if u == "/api/profiles":
            q = dict(x.split("=", 1) for x in (self.path.split("?", 1)[1].split("&") if "?" in self.path else []) if "=" in x)
            try:
                from urllib.parse import unquote
                rel = unquote(q.get("file", "")) or PROF_BASE
                return self.send(200, dict(file=rel, rows=prof_rows(rel), files=prof_files(), aoi_pairs=aoi_pairs(), categories=sorted({c for c, _ in aoi_pairs()}),
                                           subcategories={c: sorted({s for cc, s in aoi_pairs() if cc == c and s}) for c in {c for c, _ in aoi_pairs()}}))
            except Exception as e: return self.send(200, {"error": f"{type(e).__name__}: {e}"})
        if u == "/api/aoisets": return self.send(200, set_names())
        if u == "/api/runs": return self.send(200, runs())
        if u == "/api/job":
            with LOCK: return self.send(200, dict(JOB, log=JOB["log"][-3000:], now=time.time()))
        if u == "/api/scenarios":
            out_ = {}
            for d_ in (SCEN_EX, SCEN):                               # examples first, then the user's (same name: the user's wins)
                if os.path.isdir(d_): out_.update({f[:-5]: yaml.safe_load(open(os.path.join(d_, f), encoding="utf-8")) for f in sorted(os.listdir(d_)) if f.endswith(".yaml")})
            return self.send(200, out_)
        if u.startswith("/out/"):
            p = os.path.realpath(os.path.join(OUT, u[5:]))
            if p.startswith(os.path.realpath(OUT) + os.sep) and os.path.isfile(p):
                return self.send(200, open(p, "rb").read(), mimetypes.guess_type(p)[0] or "application/octet-stream")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if not self.guard(post=True): return
        try: n = int(self.headers.get("Content-Length", 0))
        except ValueError: return self.send(400, {"error": "Content-Length non valido"})
        if n < 0 or n > MAX_BODY: return self.send(413, {"error": "richiesta troppo grande"})
        try: body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError: return self.send(400, {"error": "JSON non valido"})
        if not isinstance(body, dict): return self.send(400, {"error": "il corpo deve essere un oggetto JSON"})
        u = self.path
        sc = body.get("scenario") or {}
        if u == "/api/aoi/save": return self.send(200, save_set(body))
        try:
            if u == "/api/profiles/check": return self.send(200, prof_check(body.get("rows") or [], body.get("aoi_set")))
            if u == "/api/profiles/save": return self.send(200, prof_save(body))
            if u == "/api/profiles/delete": return self.send(200, prof_delete(body))
        except Exception as e: return self.send(200, {"errors": [f"{type(e).__name__}: {e}"]})
        if u == "/api/aoi/delete": return self.send(200, delete_set(body))
        if u == "/api/kml/parse": return self.send(200, parse_kml(body))
        if u == "/api/aoi/overlaps": return self.send(200, overlaps(body))
        if u == "/api/validate": return self.send(200, {"errors": check(sc, body.get("aoi_set"))})
        if u == "/api/save" or u == "/api/run":
            name = re.sub(r"[^A-Za-z0-9_-]", "_", body.get("name") or "scenario")
            errs = check(sc, body.get("aoi_set"))
            if errs: return self.send(200, {"errors": errs})
            path = os.path.join(SCEN, f"{name}.yaml") if sc else None
            if sc:
                with open(path, "w", encoding="utf-8") as f: f.write(f"# Scenario '{name}': only the parameters that differ from config/\n"); yaml.safe_dump(sc, f, sort_keys=False, allow_unicode=True)
            if u == "/api/save": return self.send(200, {"errors": [], "saved": name})
            with LOCK:
                if JOB["state"] == "running": return self.send(200, {"errors": ["un run e' gia' in corso"]})
                JOB.update(state="running", name=name if sc else "(base)", log=[], started=time.time(), run=None)
            threading.Thread(target=run_job, args=(name, path, body.get("aoi_set")), daemon=True).start()
            return self.send(200, {"errors": [], "started": name})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765); a = ap.parse_args()
    os.makedirs(SCEN, exist_ok=True)
    print(f"Interfaccia su http://127.0.0.1:{a.port}  (Ctrl+C per fermare)")
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
