"""Loading and validation of the YAML configuration (config/*.yaml). All simulation logic parameters live there."""
import hashlib, os
import yaml

FILES = ["calendar", "geometry", "sensors", "orbit", "season", "coverage", "tipcue", "events", "planning", "budget", "output"]
PRIORITIES = ["P1", "P2", "P3", "P4"]


class ConfigError(ValueError):
    pass


DELETE = "__DELETE__"


def deep_merge(base, over):
    """Dicts merge key by key; any other value (lists, numbers) in `over` replaces the one in `base`.
    A key whose value in `over` is the string "__DELETE__" is removed from the result (how a scenario drops an entry of the base configuration)."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            if v == DELETE: out.pop(k, None)
            else: out[k] = deep_merge(base[k], v) if k in base else v
        return out
    return over


def load_scenario(path):
    """A scenario is a YAML file with only the parameters that differ from config/: {file_name: {nested: values}}."""
    if not path: return {}
    with open(path, encoding="utf-8") as f: s = yaml.safe_load(f) or {}
    bad = [k for k in s if k not in FILES and k != "scenario"]
    if bad: raise ConfigError(f"scenario {path}: unknown sections {bad} (expected {FILES})")
    return s


def load_config(cfg_dir, scenario=None):
    from .schema import schema_errors
    cfg = {}
    for name in FILES:
        path = os.path.join(cfg_dir, f"{name}.yaml")
        if not os.path.exists(path):
            raise ConfigError(f"missing configuration file: {path}")
        with open(path, encoding="utf-8") as f:
            cfg[name] = yaml.safe_load(f)
    sc = load_scenario(scenario)
    for name in FILES:
        if name in sc: cfg[name] = deep_merge(cfg[name], sc[name])
    errs = [m for name in FILES for m in schema_errors(name, cfg[name])]
    if errs: raise ConfigError("configuration not valid:\n  " + "\n  ".join(errs))
    validate(cfg)
    return cfg


def config_hash(cfg_dir, scenario=None):
    h = hashlib.sha256()
    for name in FILES:
        h.update(open(os.path.join(cfg_dir, f"{name}.yaml"), "rb").read())
    if scenario: h.update(open(scenario, "rb").read())
    return h.hexdigest()[:12]


def _need(cond, msg):
    if not cond:
        raise ConfigError(msg)


def _range(v, where, lo=None, hi=None):
    _need(isinstance(v, list) and len(v) == 2 and v[0] <= v[1], f"{where}: expected [min, max] with min <= max, got {v}")
    if lo is not None: _need(v[0] >= lo, f"{where}: min {v[0]} < {lo}")
    if hi is not None: _need(v[1] <= hi, f"{where}: max {v[1]} > {hi}")


def _mix(d, where):
    _need(isinstance(d, dict) and d and all(isinstance(x, (int, float)) and x >= 0 for x in d.values()) and sum(d.values()) > 0,
          f"{where}: expected non-negative weights with a positive sum")


def validate(cfg):
    c = cfg["calendar"]
    _need(28 <= c["month_days"] <= 31, "calendar.month_days must be 28..31")
    _range(c["warmup_days"], "calendar.warmup_days", 0); _range(c["cooldown_days"], "calendar.cooldown_days", 0)

    s = cfg["sensors"]
    for m, v in s["modes"].items():
        for k in ("sensor", "gsd_m", "swath_km", "scene_km2"):
            _need(k in v, f"sensors.modes.{m}.{k} missing")
        _need(v["sensor"] in ("EO", "SAR"), f"sensors.modes.{m}.sensor must be EO or SAR")
    for m in s["target_allowed_modes"] + s["coverage_allowed_modes"]:
        _need(m in s["modes"], f"sensors: unknown mode {m}")
    _need("SPOTLIGHT" not in s["coverage_allowed_modes"], "framework rule 1: coverage never uses SPOTLIGHT")
    for m in s["target_allowed_modes"]:
        _need(s["modes"][m].get("scenes_per_revisit_target"), f"sensors.modes.{m}.scenes_per_revisit_target required for target modes")

    cv = cfg["coverage"]
    _need(0 <= cv["overlap_fraction"] < 0.5, "coverage.overlap_fraction must be in [0, 0.5)")
    _need(cv["min_window_h"] <= cv["max_window_h"], "coverage: min_window_h > max_window_h")
    for p in PRIORITIES: _range(cv["lead_time_h"][p], f"coverage.lead_time_h.{p}", 0)
    _mix(cv["priority_mix"], "coverage.priority_mix")
    rc = cv["recovery"]; _need(isinstance(rc["enabled"], bool) and rc["max_retries"] >= 1, "coverage.recovery: enabled must be true/false and max_retries >= 1")
    _range(rc["resubmit_delay_h"], "coverage.recovery.resubmit_delay_h", 0)
    _need(0 < rc["min_window_h"] <= cv["max_window_h"] and 0 < rc["lead_time_fraction"] <= 1, "coverage.recovery: min_window_h in (0, max_window_h], lead_time_fraction in (0, 1]")

    t = cfg["tipcue"]
    _need(0 <= t["cue_probability"]["default"] <= 1, "tipcue.cue_probability.default must be in [0, 1]")
    for k, v in (t["cue_probability"].get("by_category") or {}).items():
        _need(0 <= v <= 1, f"tipcue.cue_probability.by_category.{k} must be in [0, 1]")
    _range(t["detection_latency_min"], "tipcue.detection_latency_min", 0); _range(t["window_h"], "tipcue.window_h", 1, 24)
    _range(t["short_window"]["window_h"], "tipcue.short_window.window_h", 1, 24)
    _mix(t["modes"]["default"], "tipcue.modes.default")
    for k, v in (t["modes"].get("by_category") or {}).items(): _mix(v, f"tipcue.modes.by_category.{k}")
    for m in t["source_modes"]: _need(m in s["modes"], f"tipcue.source_modes: unknown mode {m}")
    for m in list(t["modes"]["default"]) + [x for v in (t["modes"].get("by_category") or {}).values() for x in v]:
        _need(m in s["target_allowed_modes"], f"tipcue: mode {m} not allowed on targets")

    e = cfg["events"]
    _mix(e["priority_mix"], "events.priority_mix")
    _need(e["large_aoi_event_mode"] in s["modes"], "events.large_aoi_event_mode unknown mode")
    for name, tr in e["triggers"].items():
        w = f"events.triggers.{name}"
        for k in ("monthly_count", "latency_min", "revisits_total", "scenes_per_revisit", "nominal_interval_h",
                  "revisits_per_ar", "window_h", "short_window_probability", "modes"):
            _need(k in tr, f"{w}.{k} missing")
        _range(tr["latency_min"], f"{w}.latency_min", 0); _range(tr["window_h"], f"{w}.window_h", 1, 24)
        _need(tr["revisits_per_ar"] >= 1 and tr["revisits_total"] >= 1, f"{w}: revisits must be >= 1")
        _need(0 <= tr["short_window_probability"] <= 1, f"{w}.short_window_probability must be in [0, 1]")
        _need(tr["revisits_per_ar"] * tr["nominal_interval_h"] >= tr["window_h"][1],
              f"{w}: revisits_per_ar x nominal_interval_h must be >= window_h max (windows of a chain must not overlap)")
        _mix(tr["modes"], f"{w}.modes")
        if tr.get("priority_mix"): _mix(tr["priority_mix"], f"{w}.priority_mix")
        _need(tr["revisits_per_ar"] * tr["nominal_interval_h"] - 1 >= 6, f"{w}: revisits_per_ar x nominal_interval_h must leave room for a 6 h window")
        for m in tr["modes"]: _need(m in s["target_allowed_modes"], f"{w}: mode {m} not allowed on targets")
    for i, r in enumerate(e["aoi_rules"]):
        _need("triggers" in r, f"events.aoi_rules[{i}]: triggers missing")
        for tg in r["triggers"]: _need(tg in e["triggers"], f"events.aoi_rules[{i}]: unknown trigger {tg}")
    _need(cfg["tipcue"]["trigger_name"] not in e["triggers"], "tipcue.trigger_name clashes with an event trigger")

    mm = cfg["budget"]["mode_mix"]; md_ = cfg["sensors"]["modes"]
    for m_ in mm["pct"]: _need(m_ in md_, f"budget.mode_mix.pct: modo {m_} non definito in sensors.yaml (modi: {', '.join(md_)})")
    _need(abs(sum(mm["pct"].values()) - 100) <= 0.5, f"budget.mode_mix.pct: la somma deve essere 100 (ora {sum(mm['pct'].values()):g})")
    for m_ in md_: mm["pct"].setdefault(m_, 0)                    # a mode added in sensors.yaml and not yet in the mix counts as 0

    sn = cfg["season"]; ev_ = sn["events"]
    for t_, bands in ev_["monthly_shape"].items():
        _need(t_ in e["triggers"], f"season.events.monthly_shape: unknown trigger {t_}")
        for b_, v_ in bands.items(): _need(sum(v_) > 0, f"season.events.monthly_shape.{t_}.{b_}: needs at least one positive value")
    cl_ = sn["cloud"]; _range(cl_["factor_range"], "season.cloud.factor_range", 0)
    _need(cl_["factor_range"][0] <= 1 <= cl_["factor_range"][1], "season.cloud.factor_range must contain 1")
    prev_ = 0
    for i, b_ in enumerate(sorted(cl_["bands"], key=lambda x: x["lat_min"])):
        _need(b_["lat_min"] < b_["lat_max"] and abs(b_["lat_min"] - prev_) < 1e-9, f"season.cloud.bands[{i}]: bands must be contiguous from 0 to 90 degrees of absolute latitude")
        prev_ = b_["lat_max"]
    _need(abs(prev_ - 90) < 1e-9, "season.cloud.bands must end at 90 degrees")
    for a_, v_ in cl_["aoi_override"].items(): _need(0 <= v_ <= 100, f"season.cloud.aoi_override.{a_} must be in [0, 100]")

    p = cfg["planning"]
    _mix(p["priority_mix"], "planning.priority_mix"); _mix(p["target_mode_mix"], "planning.target_mode_mix")
    _need(p["materialization_override"] in (None, "single", "split"), "planning.materialization_override must be null, single or split")
    for plan, v in p["monitoring_plans"].items():
        _range(v["revisits"], f"planning.monitoring_plans.{plan}.revisits", 1)
        _need(v["materialization"] in ("single", "split"), f"planning.monitoring_plans.{plan}.materialization")
        _need(v["revisits"][1] == 1 or v["interval_h"], f"planning.monitoring_plans.{plan}: interval_h required for recurring plans")
    for pr in PRIORITIES:
        _mix(p["monitoring_plan_weights"][pr], f"planning.monitoring_plan_weights.{pr}")
        for plan in p["monitoring_plan_weights"][pr]: _need(plan in p["monitoring_plans"], f"planning: unknown plan {plan}")
        _range(p["lead_time_h"][pr], f"planning.lead_time_h.{pr}", 0)
        for sensor in ("SAR", "EO"): _need(p["single_shot_window_h"][sensor][pr] > 0, "planning.single_shot_window_h must be > 0")

    ob = cfg["orbit"]
    _need(300 <= ob["altitude_km"] <= 1500, "orbit.altitude_km must be in [300, 1500] (sun-synchronous orbit)")
    for key in ("eo_planes", "sar_planes"):
        _need(len(ob[key]) >= 1 and sum(pl["weight"] for pl in ob[key]) > 0, f"orbit.{key}: at least one plane with positive weight")
        _need(len({pl["name"] for pl in ob[key]}) == len(ob[key]), f"orbit.{key}: plane names must be unique")

    o = cfg["output"]
    _need("{n}" in o["run_dir_pattern"], "output.run_dir_pattern must contain {n}")
    _need(o["kml"]["max_kml_mb"] > 0, "output.kml.max_kml_mb must be > 0")
    from zoneinfo import ZoneInfo; ZoneInfo(o["timezone"])

    b = cfg["budget"]
    _need(b["scene_target"] > 0 and 0 < b["tolerance"] < 1, "budget: scene_target > 0 and 0 < tolerance < 1")
