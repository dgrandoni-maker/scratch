"""Orbit geometry and scene times (simulator/orbit.py, config/orbit.yaml)."""
import copy, os, sys, unittest
from datetime import datetime, timedelta
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
from simulator.orbit import Orbit, sso_inclination_deg, lst_at_latitude, plane_ltan, solar_time_h
from simulator.config import load_config, ConfigError
import yaml, tempfile


class Geometry(unittest.TestCase):
    def test_sun_synchronous_inclination(self):
        self.assertAlmostEqual(sso_inclination_deg(550), 97.59, places=1)
        self.assertGreater(sso_inclination_deg(800), sso_inclination_deg(500))     # higher orbit, larger inclination

    def test_equator_and_descending_node(self):
        i = sso_inclination_deg(550)
        self.assertAlmostEqual(lst_at_latitude(18.0, 0.0, i, True), 18.0, places=6)
        self.assertAlmostEqual(lst_at_latitude(18.0, 0.0, i, False), 6.0, places=6)
        self.assertAlmostEqual(plane_ltan({"node": "descending", "local_time_h": 10.5}), 22.5)

    def test_local_time_drift_with_latitude(self):
        i = sso_inclination_deg(550)                     # descending 10:30 plane: later local time towards the poles (known behaviour of Sentinel-2/Landsat-like orbits)
        a = [lst_at_latitude(22.5, lat, i, False) for lat in (0, 30, 60, 75)]
        self.assertTrue(all(x < y for x, y in zip(a, a[1:])), a); self.assertAlmostEqual(a[2], 11.39, delta=0.05)
        self.assertTrue(0 <= lst_at_latitude(10.0, 89.0, i, True) < 24)             # beyond the highest latitude: clamped, no error

    def test_solar_time(self):
        self.assertAlmostEqual(solar_time_h(datetime(2027, 1, 1, 12, 0), 15.0), 13.0)
        self.assertAlmostEqual(solar_time_h(datetime(2027, 1, 1, 23, 0), 30.0), 1.0)


class Times(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config(os.path.join(ROOT, "config"))["orbit"]; cls.o = Orbit(cls.cfg)

    def test_pick_inside_window_and_at_pass_hour(self):
        rng = np.random.default_rng(1); t0 = datetime(2027, 1, 10, 0, 0); lon, lat = 12.0, 41.0
        for _ in range(200):
            t = self.o.pick_time("EO", lat, lon, t0, t0 + timedelta(days=3), rng)
            self.assertIsNotNone(t); self.assertTrue(t0 <= t <= t0 + timedelta(days=3))
            h = solar_time_h(t, lon); d = min(abs(h - l) for _, l in self.o.passes("EO", lat))
            self.assertLessEqual(d, self.cfg["access_jitter_h"] + 1e-6)

    def test_short_window_without_pass_returns_none(self):
        rng = np.random.default_rng(2)
        t0 = datetime(2027, 1, 10, 0, 0) + timedelta(hours=18)                                  # 18:00 UTC = 18:48 local: no EO pass within an hour
        self.assertIsNone(self.o.pick_time("EO", 41.0, 12.0, t0, t0 + timedelta(hours=1), rng))

    def test_dawn_dusk_sar_has_two_passes_a_day(self):
        rng = np.random.default_rng(3); t0 = datetime(2027, 1, 10, 0, 0)
        got = [self.o.pick_time("SAR", 41.0, 12.0, t0 + timedelta(hours=12 * k), t0 + timedelta(hours=12 * k + 12), rng) for k in range(6)]
        self.assertTrue(all(g is not None for g in got))                             # every 12 h window holds a pass (ascending ~18:00, descending ~06:00)

    def test_invalid_orbit_config_rejected(self):
        def load(change):
            sc = {"orbit": change}
            with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f: yaml.safe_dump(sc, f)
            try: return load_config(os.path.join(ROOT, "config"), f.name)
            finally: os.unlink(f.name)
        with self.assertRaises(ConfigError): load({"altitude_km": 50})
        with self.assertRaises(ConfigError): load({"eo_planes": [{"name": "a", "node": "sideways", "local_time_h": 10.5, "passes": "descending", "weight": 1}]})
        with self.assertRaises(ConfigError): load({"sar_planes": [{"name": "a", "node": "ascending", "local_time_h": 18, "passes": "both", "weight": 0}]})


class Engine(unittest.TestCase):
    def test_disabled_gives_uniform_times_and_no_flag(self):
        from simulator.geo import build_geo
        from simulator.engine import generate
        cfg = load_config(os.path.join(ROOT, "config")); cfg["orbit"]["enabled"] = False
        geo = build_geo(os.path.join(ROOT, "..", "input", "AOI_Master_UDM_384.csv"), os.path.join(ROOT, "..", "input", "AOI_Master_UDM_384.kml"), cfg)
        sc = generate(cfg, geo, 0.5, cfg["calendar"]["seed"])["scenes"]
        self.assertTrue(sc.Pass_Aligned.isna().all()); self.assertIn("Local_Solar_Time", sc.columns)
        cfg["orbit"]["enabled"] = True
        sc2 = generate(cfg, geo, 0.5, cfg["calendar"]["seed"])["scenes"]
        self.assertEqual(len(sc), len(sc2), "le orbite cambiano solo gli orari, non il numero di richieste e scene")
        self.assertGreater((sc2.Pass_Aligned.astype(str) == "True").mean(), 0.8)


if __name__ == "__main__": unittest.main(verbosity=2)
