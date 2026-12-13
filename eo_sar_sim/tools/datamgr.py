#!/usr/bin/env python3
"""User data and program versions of the Windows package. Uses only the standard library (runs before any update).

Layout of an installation (ROOT):  START.bat ... | python\\ | eo_sar_sim\\ (program) | input\\ | dati\\ (user data) | versioni\\ (backups)
  migrate  --root ROOT [--manifest M]  create dati\\ and move there the user data still inside eo_sar_sim\\ (old layout)
  import   --root ROOT --from OLD       copy runs, scenarios, AOI sets, profile sets (and python\\ if missing) from another installation
  manifest --prog DIR --out FILE        write MANIFEST.json (version + sha256 of every program file)
  changed  --root ROOT                  program files modified locally since installation (compared with eo_sar_sim\\MANIFEST.json)
"""
import argparse, csv, hashlib, json, os, re, shutil, sys

KINDS = ("output", "scenarios", "aoi_sets", "profile_sets")
SKIP_DIRS = {"__pycache__", "output", "aoi_sets", "profile_sets", ".git", "versioni"}
RUN_RE = re.compile(r"run(\d+)_(.*)")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def manifest_files(prog):
    out = {}
    for d, dirs, files in os.walk(prog):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            if f.endswith((".pyc", ".log")) or f == "MANIFEST.json": continue
            p = os.path.join(d, f); out[os.path.relpath(p, prog).replace("\\", "/")] = sha(p)
    return out


def load_manifest(path):
    try: return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError): return None


def shipped_scenarios(*manifests):
    names = {"stagione_aprile.yaml"}                                   # shipped before manifests existed
    for m in manifests:
        if m: names |= {k.split("/", 1)[1] for k in m["files"] if k.startswith("scenarios/")}
    return names


# ---------------------------------------------------------------- runs
def run_key(run_dir):
    """Identity of a run: date-time part of the folder name (kept when the number changes) + content of Run_Summary.json.
    Two reruns of the same configuration have the same summary but different folder times, so both are kept."""
    p = os.path.join(run_dir, "Run_Summary.json"); m = RUN_RE.match(os.path.basename(run_dir))
    return ((m.group(2) if m else os.path.basename(run_dir)), sha(p)) if os.path.exists(p) else None


def index_rows(out_dir):
    p = os.path.join(out_dir, "runs_index.csv")
    if not os.path.exists(p): return [], None
    with open(p, newline="", encoding="utf-8", errors="replace") as f:
        r = csv.DictReader(f); return list(r), r.fieldnames


def row_from_summary(run_dir):
    s = json.load(open(os.path.join(run_dir, "Run_Summary.json"), encoding="utf-8"))
    return {"run": os.path.basename(run_dir), "scene_target": s.get("scene_target"), "scenes_in_month": s.get("scenes_in_month"),
            "deviation_pct": s.get("deviation_from_target_pct"), "ar_in_month": s.get("ar_in_month_catalog"), "seed": s.get("seed"), "config_hash": s.get("config_hash")}


def bring_runs(src_out, dst_out, move, report):
    """Copy (or move) every run folder of src_out into dst_out. The same run already there (same Run_Summary.json) is skipped;
    a different run with the same name gets the next free run number. runs_index.csv is merged."""
    os.makedirs(dst_out, exist_ok=True)
    src_rows, _ = index_rows(src_out); src_idx = {r.get("run"): r for r in src_rows}
    dst_rows, fields = index_rows(dst_out); fields = fields or ["run", "scene_target", "scenes_in_month", "deviation_pct", "ar_in_month", "seed", "config_hash"]
    have = {run_key(os.path.join(dst_out, d)): d for d in os.listdir(dst_out) if os.path.isdir(os.path.join(dst_out, d))}
    used = {int(m.group(1)) for d in os.listdir(dst_out) if (m := RUN_RE.match(d))}
    runs = sorted((d for d in os.listdir(src_out) if os.path.isdir(os.path.join(src_out, d))), key=lambda d: (int(RUN_RE.match(d).group(1)) if RUN_RE.match(d) else 10**9, d))
    added = []
    for d in runs:
        src = os.path.join(src_out, d); k = run_key(src)
        if k and k in have: report["runs_skipped"].append(d); continue
        name, m = d, RUN_RE.match(d)
        if (m and int(m.group(1)) in used) or os.path.exists(os.path.join(dst_out, name)):     # run numbers stay unique: next free number
            name = f"run{max(used | {0}) + 1}_{m.group(2)}" if m else f"{d}_importato"
        if (m := RUN_RE.match(name)): used.add(int(m.group(1)))
        (shutil.move if move else shutil.copytree)(src, os.path.join(dst_out, name))
        row = dict(src_idx.get(d) or (row_from_summary(os.path.join(dst_out, name)) if os.path.exists(os.path.join(dst_out, name, "Run_Summary.json")) else {"run": name}))
        row["run"] = name; added.append(row); report["runs"].append(d if name == d else f"{d} -> {name}")
        if k: have[k] = name
    if added:
        rows = dst_rows + added
        with open(os.path.join(dst_out, "runs_index.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    if move and os.path.exists(os.path.join(src_out, "runs_index.csv")) and not any(os.path.isdir(os.path.join(src_out, d)) for d in os.listdir(src_out)):
        os.remove(os.path.join(src_out, "runs_index.csv"))


def bring_items(src, dst, move, report, key, skip=()):
    """Scenario files, AOI-set folders, profile-set files: same name and same content -> skip; same name, other content -> '_importato'."""
    if not os.path.isdir(src): return
    os.makedirs(dst, exist_ok=True)
    for n in sorted(os.listdir(src)):
        if n in skip or n.startswith(".") or n == "__pycache__": continue
        s = os.path.join(src, n); t = os.path.join(dst, n)
        if os.path.exists(t):
            if os.path.isfile(s) and os.path.isfile(t) and sha(s) == sha(t): continue
            if os.path.isdir(s) and os.path.isdir(t) and manifest_files(s) == manifest_files(t): continue
            stem, ext = os.path.splitext(n) if os.path.isfile(s) else (n, ""); i = 1
            while os.path.exists(t): t = os.path.join(dst, f"{stem}_importato{'' if i == 1 else i}{ext}"); i += 1
        if move: shutil.move(s, t)
        elif os.path.isdir(s): shutil.copytree(s, t)
        else: shutil.copy2(s, t)
        report[key].append(n if os.path.basename(t) == n else f"{n} -> {os.path.basename(t)}")


def bring_all(src_base, dati, move, shipped):
    rep = {k: [] for k in ("runs", "runs_skipped", "scenarios", "aoi_sets", "profile_sets")}
    same = lambda k: os.path.realpath(os.path.join(src_base, k)) == os.path.realpath(os.path.join(dati, k))      # a link (junction) to dati\ itself
    if all(same(k) or not os.path.isdir(os.path.join(src_base, k)) for k in KINDS): return rep
    if os.path.isdir(os.path.join(src_base, "output")) and not same("output"): bring_runs(os.path.join(src_base, "output"), os.path.join(dati, "output"), move, rep)
    if not same("scenarios"): bring_items(os.path.join(src_base, "scenarios"), os.path.join(dati, "scenarios"), move, rep, "scenarios", skip=shipped)
    if not same("aoi_sets"): bring_items(os.path.join(src_base, "aoi_sets"), os.path.join(dati, "aoi_sets"), move, rep, "aoi_sets")
    if not same("profile_sets"): bring_items(os.path.join(src_base, "profile_sets"), os.path.join(dati, "profile_sets"), move, rep, "profile_sets")
    return rep


def ensure_dati(root):
    dati = os.path.join(root, "dati")
    for k in KINDS: os.makedirs(os.path.join(dati, k), exist_ok=True)
    return dati


def print_report(rep, verb):
    labels = {"runs": f"run {verb}", "runs_skipped": "run gia' presenti, saltati", "scenarios": f"scenari {verb}", "aoi_sets": f"set di AOI {verb}", "profile_sets": f"set di profili {verb}"}
    any_ = False
    for k, lab in labels.items():
        if rep[k]: any_ = True; print(f"  {lab}: {len(rep[k])}" + ("" if len(rep[k]) > 12 else "  (" + ", ".join(rep[k]) + ")"))
    if not any_: print("  nessun dato da " + ("spostare" if verb == "spostati" else "copiare"))


# ---------------------------------------------------------------- commands
def cmd_migrate(a):
    root = os.path.abspath(a.root); prog = os.path.join(root, "eo_sar_sim"); dati = ensure_dati(root)
    shipped = shipped_scenarios(load_manifest(os.path.join(prog, "MANIFEST.json")), load_manifest(a.manifest) if a.manifest else None)
    rep = bring_all(prog, dati, True, shipped)
    if any(rep.values()):
        print(f"Dati spostati da {prog} a {dati}:"); print_report(rep, "spostati")


def find_base(old):
    """Where the data of another installation are: its dati\\ folder, or (old layout) its eo_sar_sim\\ folder."""
    old = os.path.abspath(old); cands = [os.path.join(old, "dati"), old, os.path.join(old, "eo_sar_sim")]
    if os.path.basename(old).lower() == "eo_sar_sim": cands.insert(0, os.path.join(old, "..", "dati"))
    bases = [c for c in cands if os.path.isdir(c) and any(os.path.isdir(os.path.join(c, k)) for k in KINDS)]
    # an old-layout installation can have data in both places: take all of them
    return [os.path.normpath(b) for b in dict.fromkeys(bases)]


def cmd_import(a):
    root = os.path.abspath(a.root); dati = ensure_dati(root); old = os.path.abspath(a.src)
    if os.path.normpath(old) in (os.path.normpath(root), os.path.normpath(dati)): sys.exit("La cartella indicata e' questa stessa installazione.")
    bases = find_base(old)
    if not bases: sys.exit(f"In {old} non trovo dati del simulatore (cartelle output, scenarios, aoi_sets o profile_sets).")
    shipped = shipped_scenarios(load_manifest(os.path.join(root, "eo_sar_sim", "MANIFEST.json")))
    tot = {k: [] for k in ("runs", "runs_skipped", "scenarios", "aoi_sets", "profile_sets")}
    for b in bases:
        if os.path.normpath(b).startswith(os.path.normpath(root) + os.sep): continue
        rep = bring_all(b, dati, False, shipped)
        for k in tot: tot[k] += rep[k]
    print(f"Copiati in {dati} da {old}:"); print_report(tot, "copiati")
    py_old = next((p for p in (os.path.join(old, "python"), os.path.join(old, "..", "python")) if os.path.exists(os.path.join(p, "python.exe"))), None)
    if a.python and py_old and not os.path.exists(os.path.join(root, "python", "python.exe")):
        shutil.copytree(py_old, os.path.join(root, "python")); print("  Python portatile copiato dalla vecchia installazione: SETUP.bat non serve.")


def cmd_manifest(a):
    prog = os.path.abspath(a.prog); v = open(os.path.join(prog, "VERSION"), encoding="utf-8").read().strip()
    json.dump({"version": v, "files": manifest_files(prog)}, open(a.out, "w", encoding="utf-8"), indent=0)


def cmd_changed(a):
    prog = os.path.join(os.path.abspath(a.root), "eo_sar_sim"); m = load_manifest(os.path.join(prog, "MANIFEST.json"))
    if not m: print("(versione installata senza MANIFEST.json: modifiche locali non verificabili)"); return
    now = manifest_files(prog)
    for f in sorted(set(m["files"]) | set(now)):
        if f.startswith("scenarios/") and f not in m["files"]: continue
        if m["files"].get(f) != now.get(f): print(("modificato: " if f in now and f in m["files"] else "aggiunto: " if f in now else "mancante: ") + f)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("migrate"); p.add_argument("--root", required=True); p.add_argument("--manifest")
    p = sp.add_parser("import"); p.add_argument("--root", required=True); p.add_argument("--from", dest="src", required=True); p.add_argument("--no-python", dest="python", action="store_false")
    p = sp.add_parser("manifest"); p.add_argument("--prog", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("changed"); p.add_argument("--root", required=True)
    a = ap.parse_args(); {"migrate": cmd_migrate, "import": cmd_import, "manifest": cmd_manifest, "changed": cmd_changed}[a.cmd](a)
