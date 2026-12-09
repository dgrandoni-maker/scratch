"""Optional seasonality and climate (simulator/season.py, config/season.yaml)."""
import copy, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
import yaml
from simulator.config import load_config, ConfigError
from simulator.season import Season

CFG = os.path.join(ROOT, "config")


def season(**over):
    c = yaml.safe_load(open(os.path.join(CFG, "season.yaml"), encoding="utf-8")); c["enabled"] = True; c.update(over)
    return Season(c, yaml.safe_load(open(os.path.join(CFG, "calendar.yaml"), encoding="utf-8")))


class Model(unittest.TestCase):
    def test_default_is_off(self):
        self.assertFalse(yaml.safe_load(open(os.path.join(CFG, "season.yaml"), encoding="utf-8"))["enabled"])

    def test_sun_elevation(self):
        s = season(month=3)                                   # near the equinox: declination ~ 0
        self.assertAlmostEqual(s.sun_elevation(0, 12.0), 90 - abs(s.decl), places=6)
        self.assertLess(s.sun_elevation(0, 0.0), 0)
        self.assertLess(season(month=12).sun_elevation(70, 12.0), 5)      # polar night at 70N in December
        self.assertGreater(season(month=6).sun_elevation(70, 12.0), 40)

    def test_event_shape_is_normalised_and_hemispheric(self):
        s = season()
        for t, bands in s.shape.items():
            for b, v in bands.items(): self.assertAlmostEqual(sum(v) / 12, 1.0, places=9)
        sep = season(month=9); feb = season(month=2)
        self.assertGreater(sep.event_factor("Cyclone", 20), 0)
        self.assertGreater(sep.event_factor("Cyclone", 30), 2); self.assertLess(sep.event_factor("Cyclone", -30), 0.5)
        self.assertGreater(feb.event_factor("Cyclone", -30), 2)
        self.assertEqual(sep.event_factor("Earthquake", 40), 1.0)         # no seasonality defined
        self.assertEqual(season(enabled=False).event_factor("Cyclone", 30), 1.0)

    def test_cloud_factor(self):
        s = season()
        self.assertLess(s.eo_factor(50, None, 10), 1 < s.eo_factor(15, None, 10))       # cloudy mid-latitudes vs clear subtropics
        self.assertLess(s.eo_factor(50, None, 10), s.eo_factor(50, None, 30) + 1e-9)    # a looser cap hurts less
        lo, hi = s.fmin, s.fmax
        for lat in range(-90, 91, 10): self.assertTrue(lo <= s.eo_factor(lat, None, 10) <= hi)
        self.assertGreater(season().p_clear(20, 10), season().p_clear(80, 10))
        c = season(); c.over["X"] = 5.0; self.assertEqual(c.cloud_pct(50, "X"), 5.0)

    def test_betainc_closed_forms_and_no_scipy(self):
        from simulator.season import betainc
        for x in (0.05, 0.3, 0.9):
            self.assertAlmostEqual(betainc(1, 1, x), x, places=12)
            self.assertAlmostEqual(betainc(2.5, 1, x), x ** 2.5, places=12)
            self.assertAlmostEqual(betainc(1, 3.5, x), 1 - (1 - x) ** 3.5, places=12)
        # the Windows package has no scipy: the simulator must import without it
        import subprocess
        code = "import sys; sys.modules['scipy'] = None; sys.path.insert(0, %r); import simulator.engine, simulator.season" % ROOT
        self.assertEqual(subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True).returncode, 0)

    def test_invalid_config_rejected(self):
        def load(over):
            sc = {"season": over}
            with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f: yaml.safe_dump(sc, f)
            try: return load_config(CFG, f.name)
            finally: os.unlink(f.name)
        with self.assertRaises(ConfigError): load({"month": 13})
        with self.assertRaises(ConfigError): load({"cloud": {"factor_range": [1.2, 1.5]}})
        with self.assertRaises(ConfigError): load({"events": {"monthly_shape": {"Tsunamix": {"north": [1] * 12, "tropics": [1] * 12, "south": [1] * 12}}}})
        with self.assertRaises(ConfigError): load({"cloud": {"bands": [{"lat_min": 0, "lat_max": 30, "mean_pct": 50, "amplitude_pct": 5, "peak_month_north": 1}]}})


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from simulator.geo import build_geo
        from simulator.engine import generate
        cls.cfg = load_config(CFG); cls.generate = staticmethod(generate)
        cls.geo = build_geo(os.path.join(ROOT, "..", "input", "AOI_Master_UDM_384.csv"), os.path.join(ROOT, "..", "input", "AOI_Master_UDM_384.kml"), cls.cfg)

    def run_(self, **over):
        cfg = copy.deepcopy(self.cfg)
        for k, v in over.items(): cfg["season"][k] = v
        return self.generate(cfg, self.geo, 0.5, cfg["calendar"]["seed"])

    def test_off_leaves_columns_empty(self):
        sc = self.run_(enabled=False)["scenes"]
        self.assertTrue(sc.Sun_Elevation_Deg.isna().all() and sc.Cloud_Climatology_pct.isna().all())

    def test_on_fills_eo_only_and_changes_outcomes_not_times(self):
        off = self.run_(enabled=False)["scenes"]; on = self.run_(enabled=True, events={**self.cfg["season"]["events"], "enabled": False})["scenes"]
        self.assertEqual(len(off), len(on))                                          # without the events effect the demand is identical
        self.assertTrue((off.Planned_Acq_Time_UTC.values == on.Planned_Acq_Time_UTC.values).all())
        eo = on.Sensor_Type == "EO"
        self.assertTrue(on[eo].Sun_Elevation_Deg.notna().all() and on[~eo].Sun_Elevation_Deg.isna().all())
        self.assertTrue(on[eo].Cloud_Climatology_pct.between(2, 98).all())
        self.assertTrue((off[~eo].Simulated_Outcome.values == on[~eo].Simulated_Outcome.values).all())    # SAR unaffected
        low = on[eo & (on.Pass_Aligned.astype(str) == "True") & (on.Sun_Elevation_Deg < self.cfg["season"]["solar"]["min_sun_elevation_deg"])]
        self.assertTrue((low.Simulated_Outcome == "Failed").all())

    def test_events_follow_the_season(self):
        def n(month, trig):
            ar = self.run_(enabled=True, month=month, cloud={**self.cfg["season"]["cloud"], "enabled": False})["ar"]
            return ar[(ar.Trigger_Type == trig)].Series_ID.nunique()
        self.assertGreater(n(9, "Wildfire"), n(2, "Wildfire"))                       # fire season is mostly northern in the AOI set: more in September than February


if __name__ == "__main__": unittest.main(verbosity=2)
