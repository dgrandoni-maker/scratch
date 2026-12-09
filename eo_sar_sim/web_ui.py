#!/usr/bin/env python3
"""Local web interface for the simulator: edit parameters (with the YAML comments as help), save scenarios, launch runs, browse results.
Usage: python3 -I web_ui.py [--port 8765]   then open http://127.0.0.1:8765  (listens on localhost only)."""
import argparse, csv, json, os, re, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes, yaml
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from simulator.config import load_config, ConfigError, FILES, deep_merge
CFG = os.path.join(HERE, "config"); SCEN = os.path.join(HERE, "scenarios")
OUT = os.path.join(HERE, yaml.safe_load(open(os.path.join(CFG, "output.yaml")))["output_root"])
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


def check(scenario):
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, dir=SCEN) as f:
        yaml.safe_dump(scenario, f); p = f.name
    try:
        load_config(CFG, p); return []
    except ConfigError as e: return str(e).split("\n")
    except Exception as e: return [f"{type(e).__name__}: {e}"]
    finally: os.unlink(p)


def aoi_layer():
    """AOI of the input files for the map: attributes + polygon [[lat, lon], ...] + role in the simulation (site / coverage / disaster)."""
    import pandas as pd
    from simulator.geo import read_kml_polygons
    cfg = load_config(CFG); g = cfg["geometry"]; d = os.path.join(HERE, "..", "input")
    a = pd.read_csv(os.path.join(d, "AOI_Master_UDM_384.csv")); polys = read_kml_polygons(os.path.join(d, "AOI_Master_UDM_384.kml"))
    out = []
    for r in a.itertuples():
        if r.AOI_ID not in polys: continue
        kind = "disaster" if r.Category == g["disaster_category"] else ("coverage" if r.AOI_Area_km2 > g["site_max_area_km2"] else "site")
        f = lambda v: None if pd.isna(v) else (v if isinstance(v, str) else float(v) if isinstance(v, float) else int(v) if not isinstance(v, bool) else bool(v))
        out.append(dict(id=r.AOI_ID, name=r.AOI_Name, category=r.Category, sub=f(r.Subcategory) or "", tier=f(r.Priority_Tier) or "UNSET", area=round(float(r.AOI_Area_km2), 1),
                        kind=kind, parent=f(r.Parent_AOI_ID), udm=f(r.UDM_Eligible), hazard=f(r.Hazard_Context) or "", poly=[[lat, lon] for lon, lat in polys[r.AOI_ID]]))
    return out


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


def run_job(name, path):
    try: _run_job(name, path)
    except Exception as e:
        with LOCK: JOB["log"].append(f"ERRORE interno: {type(e).__name__}: {e}"); JOB["state"] = "failed"


def _run_job(name, path):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"); env.pop("SCENARIO", None)
    if path: env["SCENARIO"] = path
    p = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "run_all.py")], cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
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
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = self.path.split("?")[0]
        if u == "/": return self.send(200, open(os.path.join(HERE, "web_ui.html"), "rb").read(), "text/html; charset=utf-8")
        if u == "/api/config": return self.send(200, base())
        if u == "/api/aoi": return self.send(200, aoi_layer())
        if u == "/api/runs": return self.send(200, runs())
        if u == "/api/job":
            with LOCK: return self.send(200, dict(JOB, log=JOB["log"][-60:]))
        if u == "/api/scenarios":
            return self.send(200, {f[:-5]: yaml.safe_load(open(os.path.join(SCEN, f))) for f in sorted(os.listdir(SCEN)) if f.endswith(".yaml")})
        if u.startswith("/out/"):
            p = os.path.realpath(os.path.join(OUT, u[5:]))
            if p.startswith(os.path.realpath(OUT) + os.sep) and os.path.isfile(p):
                return self.send(200, open(p, "rb").read(), mimetypes.guess_type(p)[0] or "application/octet-stream")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = json.loads(self.rfile.read(n) or b"{}"); u = self.path
        sc = body.get("scenario") or {}
        if u == "/api/validate": return self.send(200, {"errors": check(sc)})
        if u == "/api/save" or u == "/api/run":
            name = re.sub(r"[^A-Za-z0-9_-]", "_", body.get("name") or "scenario")
            errs = check(sc)
            if errs: return self.send(200, {"errors": errs})
            path = os.path.join(SCEN, f"{name}.yaml") if sc else None
            if sc:
                with open(path, "w", encoding="utf-8") as f: f.write(f"# Scenario '{name}': only the parameters that differ from config/\n"); yaml.safe_dump(sc, f, sort_keys=False, allow_unicode=True)
            if u == "/api/save": return self.send(200, {"errors": [], "saved": name})
            with LOCK:
                if JOB["state"] == "running": return self.send(200, {"errors": ["un run e' gia' in corso"]})
                JOB.update(state="running", name=name if sc else "(base)", log=[], started=time.time(), run=None)
            threading.Thread(target=run_job, args=(name, path), daemon=True).start()
            return self.send(200, {"errors": [], "started": name})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765); a = ap.parse_args()
    os.makedirs(SCEN, exist_ok=True)
    print(f"Interfaccia su http://127.0.0.1:{a.port}  (Ctrl+C per fermare)")
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
