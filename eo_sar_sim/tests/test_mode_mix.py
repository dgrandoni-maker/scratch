"""Mode mix in the budget (budget.mode_mix): validation, joint calibration, report, new modes."""
import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import yaml
from simulator.config import load_config, ConfigError
from test_simulator import AOI_CSV, ENV

CFG = os.path.join(ROOT, "config"); KML = AOI_CSV[:-4] + ".kml"


def scen(d):
    f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False); yaml.safe_dump(d, f); f.close(); return f.name


def run(d, out):
    sp = scen(d)
    try:
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "run_simulation.py"), AOI_CSV, KML, out, "--scenario", sp], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout[-800:] + r.stderr[-1500:]
        return json.load(open(os.path.join(out, "Run_Summary.json"))), r.stdout
    finally: os.unlink(sp)


NEW = {"sensors": {"modes": {"EO_HR": {"sensor": "EO", "gsd_m": 1.0, "swath_km": 20, "scene_km2": 400, "scenes_per_revisit_target": 1}},
                   "target_allowed_modes": ["EO_VHR", "SPOTLIGHT", "STRIPMAP", "EO_HR"]},
       "planning": {"target_mode_mix": {"EO_VHR": 0.5, "SPOTLIGHT": 0.26, "STRIPMAP": 0.12, "EO_HR": 0.12}}}


class Validation(unittest.TestCase):
    def load(self, d):
        sp = scen(d)
        try: return load_config(CFG, sp)
        finally: os.unlink(sp)

    def test_default_sums_to_100_and_covers_all_modes(self):
        c = load_config(CFG); self.assertAlmostEqual(sum(c["budget"]["mode_mix"]["pct"].values()), 100)
        self.assertEqual(set(c["budget"]["mode_mix"]["pct"]), set(c["sensors"]["modes"]))

    def test_errors(self):
        with self.assertRaises(ConfigError): self.load({"budget": {"mode_mix": {"pct": {"EO_VHR": 50, "SPOTLIGHT": 20, "STRIPMAP": 20, "SCANSAR": 20}}}})   # 110
        with self.assertRaises(ConfigError): self.load({"budget": {"mode_mix": {"pct": {"EO_XX": 10}}}})                                              # unknown mode

    def test_new_mode_appears_with_zero(self):
        c = self.load(NEW); self.assertEqual(c["budget"]["mode_mix"]["pct"]["EO_HR"], 0)


class Calibration(unittest.TestCase):
    def test_default_mix_within_tolerance_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            sm, _ = run({}, d); mm = sm["mode_mix"]
            self.assertTrue(mm["within_tolerance"]); self.assertTrue(mm["calibrated"])
            self.assertAlmostEqual(sum(v["actual_pct"] for v in mm["modes"].values()), 100, delta=0.05)
            self.assertEqual(sum(v["actual_scenes"] for v in mm["modes"].values()), sm["scenes_in_month"])
            eo = mm["modes"]["EO_VHR"]; self.assertEqual(eo["actual_km2"], eo["actual_scenes"] * 64)

    def test_calibration_moves_the_mix(self):
        with tempfile.TemporaryDirectory() as d:
            mix = {"EO_VHR": 30, "SPOTLIGHT": 10, "STRIPMAP": 50, "SCANSAR": 10}
            sm, _ = run({"budget": {"mode_mix": {"pct": mix}}}, d); mm = sm["mode_mix"]
            for m, t in mix.items(): self.assertLessEqual(abs(mm["modes"][m]["actual_pct"] - t), 2.5, (m, mm["modes"][m]))
            self.assertLess(mm["coverage_factor"], 0.6)                                   # ScanSAR 26% -> 10%: less coverage
            sm2, _ = run({"budget": {"mode_mix": {"pct": mix, "calibrate": False}}}, d)    # without calibration the mix stays the configured one
            self.assertGreater(abs(sm2["mode_mix"]["modes"]["SCANSAR"]["deviation_pp"]), 8)

    def test_structural_limit_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            sm, out = run({"budget": {"mode_mix": {"pct": {"EO_VHR": 25, "SPOTLIGHT": 20, "STRIPMAP": 30, "SCANSAR": 25}}}}, d)
            st = sm["mode_mix"]["modes"]["STRIPMAP"]
            self.assertFalse(st["within_tolerance"]); self.assertTrue(st["structural_limit"]); self.assertIn("limite strutturale", out)

    def test_new_mode_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            sm, _ = run({**NEW, "budget": {"mode_mix": {"pct": {"EO_VHR": 15, "EO_HR": 5, "SPOTLIGHT": 14, "STRIPMAP": 40, "SCANSAR": 26}}}}, d)
            hr = sm["mode_mix"]["modes"]["EO_HR"]; self.assertGreater(hr["actual_scenes"], 0); self.assertEqual(hr["sensor"], "EO")
            self.assertEqual(hr["actual_km2"], hr["actual_scenes"] * 400)

    def test_requested_mode_never_generated_warns(self):
        with tempfile.TemporaryDirectory() as d:
            nm = {"sensors": NEW["sensors"], "budget": {"mode_mix": {"pct": {"EO_VHR": 15, "EO_HR": 5, "SPOTLIGHT": 14, "STRIPMAP": 40, "SCANSAR": 26}}}}
            _, out = run(nm, d); self.assertIn("nessuna configurazione genera richieste EO_HR", out)


if __name__ == "__main__": unittest.main(verbosity=2)
