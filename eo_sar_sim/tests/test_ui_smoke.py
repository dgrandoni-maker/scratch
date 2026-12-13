"""Browser smoke test of the web UI (skipped when Playwright/Chromium are not installed, e.g. in the Windows package).
Catches JavaScript errors that the page only shows in a status line, such as a failing map paint."""
import os, sys, threading, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
try:
    from playwright.sync_api import sync_playwright
except ImportError: sync_playwright = None

KML = """<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark><name>T_DUP</name><Polygon><outerBoundaryIs><LinearRing><coordinates>55,25.5,0 57.4,25.5,0 57.4,27.1,0 55,27.1,0 55,25.5,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><name>T_FAR</name><Polygon><outerBoundaryIs><LinearRing><coordinates>-120.2,-40.2,0 -119.8,-40.2,0 -119.8,-39.8,0 -120.2,-39.8,0 -120.2,-40.2,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
</Document></kml>"""


@unittest.skipIf(sync_playwright is None, "Playwright non installato")
class UISmoke(unittest.TestCase):
    def test_map_draws_and_import_wizard(self):
        import tempfile, web_ui
        srv = web_ui.ThreadingHTTPServer(("127.0.0.1", 0), web_ui.H); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        kml = tempfile.NamedTemporaryFile("w", suffix=".kml", delete=False); kml.write(KML); kml.close()
        try:
            with sync_playwright() as p:
                try: b = p.chromium.launch()
                except Exception as e: self.skipTest(f"Chromium non disponibile: {e}")
                pg = b.new_page(viewport={"width": 1300, "height": 850}); errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.route("**/*", lambda r: r.abort() if "127.0.0.1" not in r.request.url else r.continue_())     # no network: tiles and CDN off
                pg.goto(f"http://127.0.0.1:{port}"); pg.wait_for_selector("#tabs button")
                pg.click("#tmap"); pg.wait_for_function("FEATS.length > 300", timeout=30000); pg.select_option("#mbase", "none"); time.sleep(0.5)
                self.assertNotIn("Errore di disegno", pg.inner_text("#mnote"))
                pg.set_input_files("#fkml", kml.name); pg.wait_for_selector("#wiz", timeout=30000)
                pg.click("#wiz tr[data-r] td >> nth=0"); time.sleep(0.4)
                self.assertNotIn("Errore di disegno", pg.inner_text("#mnote"))
                st = pg.evaluate("__aoiWiz().rows.map(r => r.status)"); self.assertEqual(st, ["duplicate", "none"])    # T_DUP: same area as AOI001, no category -> duplicate
                pg.click("#wcancel"); time.sleep(0.3); self.assertNotIn("Errore di disegno", pg.inner_text("#mnote"))
                # modes follow sensors.yaml in every tab: add one and look for it in the budget table and in the target mix
                pg.evaluate("CUR.sensors.modes.EO_HR={sensor:'EO',gsd_m:1,swath_km:20,scene_km2:400,scenes_per_revisit_target:1};upd()")
                pg.click('#tabs button[data-k="budget"]'); time.sleep(0.3)
                self.assertIn("EO_HR", pg.eval_on_selector_all(".mixp td b", "e => e.map(x => x.textContent)"))
                pg.click('#tabs button[data-k="planning"]'); time.sleep(0.3)
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('#pform .row label')].some(l => l.textContent === 'EO_HR')"))
                self.assertEqual(errs, []); b.close()
        finally:
            os.unlink(kml.name); srv.shutdown(); srv.server_close()


    def test_explorer_stats_panel(self):
        """Statistics card of the explorer: totals match the visible AR and scenes, 'Area visibile' narrows them, the pie view renders."""
        import subprocess, tempfile
        from test_simulator import simulate, AOI_CSV, ENV
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "run"); simulate(out)
            for script in ("export_sim.py", "build_explorer.py"):
                r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, script), AOI_CSV, out], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stdout[-500:] + r.stderr[-1000:])
            with sync_playwright() as p:
                try: b = p.chromium.launch()
                except Exception as e: self.skipTest(f"Chromium non disponibile: {e}")
                pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.route("**/*", lambda r: r.abort() if not r.request.url.startswith("file:") else r.continue_())
                pg.add_init_script("try{localStorage.removeItem('eoSarStatPie')}catch(e){}")
                pg.goto("file://" + os.path.join(out, "EO_SAR_Explorer.html")); pg.wait_for_selector("#stat .kp", timeout=30000)
                pg.click('button[data-w="4320"]'); time.sleep(0.3)
                nums = lambda: [int(x.replace(".", "")) for x in pg.eval_on_selector_all("#stat .kp b", "e => e.slice(0, 2).map(x => x.textContent)")]
                nA, nS = nums(); self.assertEqual((nA, nS), tuple(pg.evaluate("[vis.length, visSc.length]")))
                self.assertGreater(nS, 0)
                pg.click('#stat .seg button[data-a="1"]')
                for _ in range(4): pg.mouse.move(700, 380); pg.mouse.wheel(0, -300); time.sleep(0.25)
                time.sleep(0.5); zA, zS = nums(); self.assertLessEqual(zA, nA); self.assertLess(zS, nS)
                pg.click('#stat .seg button[data-p="1"]'); time.sleep(0.3)
                self.assertGreaterEqual(len(pg.query_selector_all("#stat .pie svg")), 4)
                pg.click('#stat .seg button[data-p="0"]'); time.sleep(0.2); self.assertIsNone(pg.query_selector("#stat .pie"))
                pg.click('nav.views button[data-v="budget"]'); time.sleep(0.3)
                self.assertIn("per modo di acquisizione", pg.inner_text("#vBudget").lower()); self.assertGreaterEqual(len(pg.query_selector_all("#vBudget .cmp .tr")), 4)
                pg.click('nav.views button[data-v="help"]'); time.sleep(0.2); self.assertIn("vista budget", pg.inner_text("#vHelp").lower())
                pg.click('nav.views button[data-v="map"]'); time.sleep(0.2); self.assertTrue(pg.is_hidden("#vHelp"))
                self.assertEqual(errs, []); b.close()


if __name__ == "__main__": unittest.main(verbosity=2)
