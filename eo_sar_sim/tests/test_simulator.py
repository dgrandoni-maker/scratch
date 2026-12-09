"""Automatic tests (standard library only): python3 -I run_tests.py   (or: python3 -I -m unittest discover tests -v)

- determinism: same seed and configuration -> identical results (always strict)
- golden: KPIs and file hash equal to tests/golden.json (strict only with the same numpy version: numpy does not
  guarantee identical random streams across versions; otherwise the test is skipped with a message and the
  range checks below still apply)
- range checks and validate_sim.py on a real run
- configuration: schema, scenario merge with __DELETE__
- web interface security: Host, Origin, token, content type, file access
"""
import hashlib, json, os, subprocess, sys, tempfile, threading, unittest, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
GOLDEN = os.path.join(HERE, "golden.json")
AOI_CSV = os.path.join(ROOT, "..", "input", "AOI_Master_UDM_384.csv"); AOI_KML = os.path.join(ROOT, "..", "input", "AOI_Master_UDM_384.kml")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")


def sha(path): return hashlib.sha256(open(path, "rb").read()).hexdigest()


def simulate(out):
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "run_simulation.py"), AOI_CSV, AOI_KML, out], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
    if r.returncode: raise RuntimeError(r.stdout[-1500:] + r.stderr[-1500:])
    return json.load(open(os.path.join(out, "Run_Summary.json"))), r.stdout


def kpis(summary, out):
    return dict(scenes_in_month=summary["scenes_in_month"], ar_total=summary["ar_total_simulated"], scenes_total=summary["scenes_total_simulated"],
                ar_catalog_sha256=sha(os.path.join(out, "AR_Catalog.csv")), scene_sha256=sha(os.path.join(out, "Scene_Production.csv")))


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.a = os.path.join(cls.tmp.name, "a"); cls.b = os.path.join(cls.tmp.name, "b")
        cls.sa, _ = simulate(cls.a); cls.sb, _ = simulate(cls.b)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def test_determinism(self):
        self.assertEqual(kpis(self.sa, self.a), kpis(self.sb, self.b), "stesso seme e stessa config devono dare risultati identici")

    def test_golden(self):
        g = json.load(open(GOLDEN)); import numpy
        if numpy.__version__.split(".")[:2] != g["numpy"].split(".")[:2]:
            self.skipTest(f"numpy {numpy.__version__} diverso da quello del golden ({g['numpy']}): confronto esatto saltato")
        self.assertEqual(kpis(self.sa, self.a), g["kpis"], "i risultati sono cambiati: se e' voluto rigenera con 'python3 -I tests/make_golden.py'")

    def test_budget_and_mix(self):
        s = self.sa; tol = s["tolerance"]
        self.assertLessEqual(abs(s["deviation_from_target_pct"]) / 100, tol, "scene del mese fuori tolleranza")
        for c in ("PLANNED_TARGET", "PLANNED_COVERAGE", "EVENT", "CUE"):
            self.assertGreater(s["scenes_in_month_by_class"].get(c, 0), 0, f"nessuna scena della classe {c}")

    def test_exports_xlsx_kml_run(self):
        """Regression: columns that are entirely empty (season off: Sun_Elevation_Deg, ...) used to break the XLSX column widths with newer pandas."""
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "export_sim.py"), AOI_CSV, self.a], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-1200:])
        self.assertTrue(os.path.exists(os.path.join(self.a, "EO_SAR_Simulation.xlsx")))

    def test_validate_sim_passes(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "validate_sim.py"), AOI_CSV, self.a], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
        self.assertIn("FAILS: 0", r.stdout, "\n".join(l for l in r.stdout.splitlines() if l.startswith("FAIL")) or r.stdout[-800:] + r.stderr[-800:])


class ConfigTests(unittest.TestCase):
    def test_schema_rejects_unknown_key(self):
        from simulator.config import load_config, ConfigError
        import yaml
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f: yaml.safe_dump({"budget": {"scene_targett": 1}}, f)
        try:
            with self.assertRaises(ConfigError): load_config(os.path.join(ROOT, "config"), f.name)
        finally: os.unlink(f.name)

    def test_scenario_override_and_delete(self):
        """A scenario changes only what it lists; __DELETE__ removes a base entry; deleting an entry still referenced elsewhere is reported."""
        from simulator.config import load_config, ConfigError
        import yaml
        def load(sc):
            with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f: yaml.safe_dump(sc, f)
            try: return load_config(os.path.join(ROOT, "config"), f.name)
            finally: os.unlink(f.name)
        base = load_config(os.path.join(ROOT, "config")); cfg = load({"budget": {"scene_target": 12345}})
        self.assertEqual(cfg["budget"]["scene_target"], 12345); self.assertEqual(cfg["budget"]["tolerance"], base["budget"]["tolerance"])
        with self.assertRaises(ConfigError) as cm: load({"events": {"triggers": {"Tsunami": "__DELETE__"}}})
        self.assertIn("Tsunami", str(cm.exception))


class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import web_ui
        cls.w = web_ui; cls.srv = web_ui.ThreadingHTTPServer(("127.0.0.1", 0), web_ui.H); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls): cls.srv.shutdown(); cls.srv.server_close()

    def req(self, path, method="GET", body=None, headers=None):
        h = dict(headers or {}); data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=20) as x: return x.status, x.read()
        except urllib.error.HTTPError as e: return e.code, e.read()

    def test_brand_route_is_allowlisted(self):
        st, b = self.req("/brand/brand.css"); self.assertEqual(st, 200); self.assertIn(b"--acc", b)
        for bad in ("/brand/../web_ui.py", "/brand/..%2Fweb_ui.py", "/brand/LEGGIMI.txt", "/brand/logo_leonardo.exe", "/brand/"):
            self.assertEqual(self.req(bad)[0], 404, bad)
        self.assertIn(self.req("/brand/logo_egeos")[0], (200, 404))          # 404 until the official logo file is added
        st, b = self.req("/"); self.assertIn(b"/brand/brand.css", b)

    def good(self):
        return {"Content-Type": "application/json", "X-CSRF-Token": self.w.TOKEN, "Origin": self.base}

    def test_page_carries_token_and_headers(self):
        c, b = self.req("/"); self.assertEqual(c, 200); self.assertIn(self.w.TOKEN.encode(), b); self.assertNotIn(b"__CSRF_TOKEN__", b)

    def test_host_header_must_be_localhost(self):
        for path in ("/", "/api/config", "/api/runs", "/out/x"):
            c, _ = self.req(path, headers={"Host": "evil.example.com"}); self.assertEqual(c, 403, path)
        c, _ = self.req("/api/runs", headers={"Host": f"localhost:{self.port}"}); self.assertEqual(c, 200)

    def test_post_without_token_is_refused(self):
        h = self.good(); h.pop("X-CSRF-Token")
        c, _ = self.req("/api/validate", "POST", {"scenario": {}}, h); self.assertEqual(c, 403)

    def test_post_with_wrong_token_is_refused(self):
        h = self.good(); h["X-CSRF-Token"] = "x" * len(self.w.TOKEN)
        c, _ = self.req("/api/validate", "POST", {"scenario": {}}, h); self.assertEqual(c, 403)

    def test_post_from_other_origin_is_refused(self):
        h = self.good(); h["Origin"] = "http://evil.example.com"
        c, _ = self.req("/api/validate", "POST", {"scenario": {}}, h); self.assertEqual(c, 403)
        h = self.good(); h["Sec-Fetch-Site"] = "cross-site"
        c, _ = self.req("/api/validate", "POST", {"scenario": {}}, h); self.assertEqual(c, 403)

    def test_post_requires_json_content_type(self):
        h = self.good(); h["Content-Type"] = "text/plain"
        c, _ = self.req("/api/validate", "POST", {"scenario": {}}, h); self.assertEqual(c, 415)

    def test_valid_post_works_and_bad_bodies_get_400(self):
        c, b = self.req("/api/validate", "POST", {"scenario": {}}, self.good()); self.assertEqual(c, 200); self.assertIn("errors", json.loads(b))
        c, _ = self.req("/api/validate", "POST", b"{not json", self.good()); self.assertEqual(c, 400)
        c, _ = self.req("/api/validate", "POST", b"[1,2]", self.good()); self.assertEqual(c, 400)

    def test_options_preflight_not_granted(self):
        c, _ = self.req("/api/run", "OPTIONS", headers={"Origin": "http://evil.example.com", "Access-Control-Request-Method": "POST"}); self.assertIn(c, (501, 403, 405))

    def test_oversized_body_refused(self):
        h = self.good(); h["Content-Length"] = str(self.w.MAX_BODY + 1)
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10); conn.putrequest("POST", "/api/validate"); [conn.putheader(k, v) for k, v in h.items()]; conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413); conn.close()

    def test_file_access_confined(self):
        for p in ("/out/../config/budget.yaml", "/out/%2e%2e/config/budget.yaml", "/out/..%2f..%2fREADME_v2.md"):
            c, _ = self.req(p); self.assertEqual(c, 404, p)
        for f in ("../../etc/passwd", "../config/budget.yaml", "/etc/passwd", "profile_sets/../../x.csv"):
            c, b = self.req("/api/profiles?file=" + urllib.parse.quote(f)); self.assertIn("error", json.loads(b), f)

    def test_scenario_cannot_point_to_arbitrary_profile_file(self):
        sc = {"planning": {"window_profiles": {"file": "../../etc/passwd"}}}
        c, b = self.req("/api/validate", "POST", {"scenario": sc}, self.good()); self.assertEqual(c, 200)
        self.assertTrue(any("non consentito" in e for e in json.loads(b)["errors"]), b)

    def test_unknown_aoi_set_rejected(self):
        with self.assertRaises(ValueError): self.w._run_job("x", None, "../../tmp")


import urllib.parse  # noqa: E402
if __name__ == "__main__": unittest.main(verbosity=2)
