"""Versioning and user data: data folder, migration from the old layout, import from another installation, manifest, package, scripts."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools")); sys.path.insert(0, HERE)
import datamgr
from test_simulator import ENV

DM = os.path.join(ROOT, "tools", "datamgr.py")


def dm(*args):
    r = subprocess.run([sys.executable, "-I", DM, *args], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def mkrun(out, name, payload):
    d = os.path.join(out, name); os.makedirs(d)
    json.dump({"scene_target": 18000, "scenes_in_month": payload, "deviation_from_target_pct": 0, "ar_in_month_catalog": 1, "seed": 1, "config_hash": str(payload)},
              open(os.path.join(d, "Run_Summary.json"), "w"))
    open(os.path.join(d, "EO_SAR_Explorer.html"), "w").write("x")


def old_install(root, runs=(("run1_20261201_100000", 1), ("run2_20261202_100000", 2))):
    """Installation with the layout before 2.14: user data inside eo_sar_sim\\."""
    p = os.path.join(root, "eo_sar_sim"); out = os.path.join(p, "output"); os.makedirs(out)
    for n, v in runs: mkrun(out, n, v)
    open(os.path.join(out, "runs_index.csv"), "w").write("run,scene_target,scenes_in_month,deviation_pct,ar_in_month,seed,config_hash\n" + "".join(f"{n},18000,{v},0,1,1,{v}\n" for n, v in runs))
    os.makedirs(os.path.join(p, "scenarios")); open(os.path.join(p, "scenarios", "stagione_aprile.yaml"), "w").write("example")
    open(os.path.join(p, "scenarios", "mio.yaml"), "w").write("budget: {scene_target: 1}")
    os.makedirs(os.path.join(p, "aoi_sets", "set1")); open(os.path.join(p, "aoi_sets", "set1", "AOI.csv"), "w").write("a")
    os.makedirs(os.path.join(p, "profile_sets")); open(os.path.join(p, "profile_sets", "prof.csv"), "w").write("p")
    os.makedirs(os.path.join(root, "python")); open(os.path.join(root, "python", "python.exe"), "w").write("")
    return p


class Paths(unittest.TestCase):
    def test_data_dir_env_and_resolve(self):
        from simulator import paths
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.get("EO_SAR_DATA"); os.environ["EO_SAR_DATA"] = d
            try:
                self.assertEqual(paths.data_dir(), d); self.assertEqual(paths.data("output"), os.path.join(d, "output"))
                os.makedirs(os.path.join(d, "profile_sets")); open(os.path.join(d, "profile_sets", "x.csv"), "w").write("")
                self.assertEqual(paths.resolve("profile_sets/x.csv"), os.path.join(d, "profile_sets", "x.csv"))
                self.assertTrue(paths.resolve("config/budget.yaml").startswith(paths.PROG))
            finally:
                if old is None: os.environ.pop("EO_SAR_DATA", None)
                else: os.environ["EO_SAR_DATA"] = old
        self.assertRegex(paths.version(), r"^\d+\.\d+")


class DataManager(unittest.TestCase):
    def test_migrate_moves_user_data_and_keeps_examples(self):
        with tempfile.TemporaryDirectory() as root:
            p = old_install(root); out = dm("migrate", "--root", root)
            dati = os.path.join(root, "dati")
            self.assertEqual(sorted(x for x in os.listdir(os.path.join(dati, "output")) if x.startswith("run") and not x.endswith(".csv")), ["run1_20261201_100000", "run2_20261202_100000"])
            self.assertTrue(os.path.exists(os.path.join(dati, "output", "runs_index.csv")))
            self.assertEqual(os.listdir(os.path.join(dati, "scenarios")), ["mio.yaml"])
            self.assertTrue(os.path.exists(os.path.join(p, "scenarios", "stagione_aprile.yaml")))                  # shipped example stays
            self.assertTrue(os.path.exists(os.path.join(dati, "aoi_sets", "set1", "AOI.csv")) and os.path.exists(os.path.join(dati, "profile_sets", "prof.csv")))
            self.assertFalse([x for x in os.listdir(os.path.join(p, "output")) if x.startswith("run") and not x.endswith(".csv")])
            self.assertIn("spostati", out); self.assertEqual(dm("migrate", "--root", root).strip(), "")              # second time: nothing to do

    def test_import_copies_renames_and_skips_duplicates(self):
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            old_install(old)
            os.makedirs(os.path.join(new, "eo_sar_sim")); mkrun(os.path.join(new, "dati", "output"), "run1_20261213_090000", 99)
            os.makedirs(os.path.join(new, "dati", "scenarios")); open(os.path.join(new, "dati", "scenarios", "mio.yaml"), "w").write("other content")
            dm("import", "--root", new, "--from", old)
            runs = sorted(x for x in os.listdir(os.path.join(new, "dati", "output")) if x.startswith("run") and not x.endswith(".csv"))
            self.assertEqual(runs, ["run1_20261213_090000", "run2_20261201_100000", "run3_20261202_100000"])      # numbers already used -> next free number
            idx = open(os.path.join(new, "dati", "output", "runs_index.csv")).read()
            self.assertIn("run2_20261201_100000", idx); self.assertIn("run3_20261202_100000", idx)
            self.assertEqual(sorted(os.listdir(os.path.join(new, "dati", "scenarios"))), ["mio.yaml", "mio_importato.yaml"])
            self.assertTrue(os.path.exists(os.path.join(new, "python", "python.exe")))                             # python copied
            self.assertTrue(os.path.exists(os.path.join(old, "eo_sar_sim", "output", "run1_20261201_100000")))    # old installation untouched
            # identical summaries (rerun of the same configuration) but different folder times: both are kept
            src = os.path.join(old, "eo_sar_sim", "output"); shutil.copytree(os.path.join(src, "run2_20261202_100000"), os.path.join(src, "run5_20261205_100000"))
            dm("import", "--root", new, "--from", old); self.assertTrue(os.path.exists(os.path.join(new, "dati", "output", "run5_20261205_100000")))
            shutil.rmtree(os.path.join(src, "run5_20261205_100000")); shutil.rmtree(os.path.join(new, "dati", "output", "run5_20261205_100000"))
            out2 = dm("import", "--root", new, "--from", old)                                                       # again: nothing new
            self.assertIn("gia' presenti", out2); self.assertEqual(len([x for x in os.listdir(os.path.join(new, "dati", "output")) if x.startswith("run") and not x.endswith(".csv")]), 3)

    def test_import_from_new_layout_and_refuses_itself(self):
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            old_install(old); dm("migrate", "--root", old)                      # old installation already in the 2.14 layout
            os.makedirs(os.path.join(new, "eo_sar_sim")); dm("import", "--root", new, "--from", old)
            self.assertEqual(len([x for x in os.listdir(os.path.join(new, "dati", "output")) if x.startswith("run") and not x.endswith(".csv")]), 2)
            r = subprocess.run([sys.executable, "-I", DM, "import", "--root", new, "--from", new], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)

    def test_manifest_and_local_changes(self):
        with tempfile.TemporaryDirectory() as root:
            p = os.path.join(root, "eo_sar_sim"); os.makedirs(os.path.join(p, "config")); open(os.path.join(p, "VERSION"), "w").write("9.9")
            open(os.path.join(p, "config", "a.yaml"), "w").write("x: 1")
            dm("manifest", "--prog", p, "--out", os.path.join(p, "MANIFEST.json"))
            self.assertEqual(dm("changed", "--root", root).strip(), "")
            open(os.path.join(p, "config", "a.yaml"), "w").write("x: 2"); self.assertIn("modificato: config/a.yaml", dm("changed", "--root", root))


class Package(unittest.TestCase):
    def test_package_contents_and_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "windows", "make_package.py"), d], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
            v = open(os.path.join(ROOT, "VERSION")).read().strip(); z = zipfile.ZipFile(os.path.join(d, f"EO_SAR_Simulator_v{v}.zip")); top = f"EO_SAR_Simulator_v{v}/"
            names = set(z.namelist())
            for f in ("START.bat", "SETUP.bat", "AGGIORNA.bat", "RIPRISTINA.bat", "IMPORTA_DATI.bat", "LEGGIMI.txt", "CHANGELOG.md", "eo_sar_sim/VERSION", "eo_sar_sim/MANIFEST.json",
                      "eo_sar_sim/tools/datamgr.py", "input/AOI_Master_UDM_384.csv"): self.assertIn(top + f, names)
            self.assertFalse([n for n in names if re.search(r"/(output|aoi_sets|profile_sets|dati|__pycache__)/", n)])
            m = json.loads(z.read(top + "eo_sar_sim/MANIFEST.json")); self.assertEqual(m["version"], v)
            import hashlib
            for k, h in m["files"].items(): self.assertEqual(hashlib.sha256(z.read(top + "eo_sar_sim/" + k)).hexdigest(), h, k)


class Scripts(unittest.TestCase):
    """Static checks of the Windows scripts (they cannot run here): ASCII for PowerShell 5.1, CRLF batch files, referenced files exist."""
    def test_scripts(self):
        w = os.path.join(ROOT, "windows")
        for f in os.listdir(w):
            b = open(os.path.join(w, f), "rb").read()
            if f.endswith(".ps1"):
                self.assertTrue(all(c < 128 for c in b), f)
                t = re.sub(r'"[^"\n]*"|\'[^\'\n]*\'', '""', "\n".join(l for l in b.decode().splitlines() if not l.lstrip().startswith("#")))
                for o, c in ("{}", "()", "[]"): self.assertEqual(t.count(o), t.count(c), (f, o))
            if f.endswith(".bat"):
                self.assertNotIn(b"\n", b.replace(b"\r\n", b""), f)
                m = re.search(rb'%~dp0(\w+\.ps1)', b)
                if m: self.assertTrue(os.path.exists(os.path.join(w, m.group(1).decode())), f)


class EndToEnd(unittest.TestCase):
    def test_run_writes_into_data_folder_with_version(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(ENV, EO_SAR_DATA=d)
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "run_all.py")], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout[-1500:])
            runs = [x for x in os.listdir(os.path.join(d, "output")) if x.startswith("run") and not x.endswith(".csv")]; self.assertEqual(len(runs), 1)
            s = json.load(open(os.path.join(d, "output", runs[0], "Run_Summary.json")))
            self.assertEqual(s["simulator_version"], open(os.path.join(ROOT, "VERSION")).read().strip())
            self.assertIn(runs[0], open(os.path.join(d, "output", "runs_index.csv")).read())
            self.assertIn('"version":"' + s["simulator_version"] + '"', open(os.path.join(d, "output", runs[0], "EO_SAR_Explorer.html"), encoding="utf-8").read())


if __name__ == "__main__": unittest.main(verbosity=2)
