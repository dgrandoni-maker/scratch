"""JSON Schema of the configuration (config/*.yaml). Catches typos, wrong types and out-of-range values before a run.
Cross-field rules (e.g. window vs cadence) stay in config.validate. The web UI reads this schema to build its forms."""
PR = ["P1", "P2", "P3", "P4"]


def num(lo=None, hi=None, xlo=None, xhi=None, integer=False, nullable=False):
    s = {"type": "integer" if integer else "number"}
    for k, v in (("minimum", lo), ("maximum", hi), ("exclusiveMinimum", xlo), ("exclusiveMaximum", xhi)):
        if v is not None: s[k] = v
    return {"anyOf": [s, {"type": "null"}]} if nullable else s


def rng(lo=None, hi=None, integer=False):
    return {"type": "array", "items": num(lo, hi, integer=integer), "minItems": 2, "maxItems": 2}


def mix(extra=None):
    return {"type": "object", "additionalProperties": num(0), "minProperties": 1}


def per_priority(item):
    return obj({p: item for p in PR})


def obj(props, required=None, extra=False):
    return {"type": "object", "properties": props, "required": list(props) if required is None else required, "additionalProperties": extra}


S = {"type": "string"}; B = {"type": "boolean"}; STRS = {"type": "array", "items": S}
TRIGGER = obj({
    "monthly_count": num(0), "latency_min": rng(0), "revisits_total": num(1, integer=True), "scenes_per_revisit": num(1, integer=True),
    "nominal_interval_h": num(xlo=0), "revisits_per_ar": num(1, integer=True), "window_h": rng(1, 24), "short_window_probability": num(0, 1),
    "modes": mix(), "priority_mix": mix()}, required=["monthly_count", "latency_min", "revisits_total", "scenes_per_revisit", "nominal_interval_h",
                                                          "revisits_per_ar", "window_h", "short_window_probability", "modes"], extra=True)
RULE = obj({"category": S, "subcategory_regex": S, "hazard_regex": S, "triggers": mix()}, required=["triggers"])
MONTHS = {"type": "array", "items": num(0), "minItems": 12, "maxItems": 12}
BAND = obj({"lat_min": num(0, 90), "lat_max": num(0, 90), "mean_pct": num(0, 100), "amplitude_pct": num(0, 100), "peak_month_north": num(1, 12, integer=True)})
PLANE = obj({"name": S, "node": {"enum": ["ascending", "descending"]}, "local_time_h": num(0, xhi=24), "passes": {"enum": ["ascending", "descending", "both"]}, "weight": num(0)})
PLAN = obj({"interval_h": num(xlo=0, nullable=True), "revisits": rng(1, integer=True), "materialization": {"enum": ["single", "split"]}})

SCHEMAS = {
    "calendar": obj({"reference_month_start": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}, "month_days": num(28, 31, integer=True),
                     "warmup_days": rng(0), "cooldown_days": rng(0), "seed": {"type": "integer"}}),
    "geometry": obj({"disaster_category": S, "site_max_area_km2": num(xlo=0), "coverage_cell_target_km2": num(xlo=0), "max_ca_per_aoi": num(1, integer=True),
                     "event_ta_km2": {"type": "object", "properties": {"default": num(xlo=0)}, "required": ["default"], "additionalProperties": num(xlo=0)}}),
    "sensors": obj({
        "modes": {"type": "object", "minProperties": 1, "additionalProperties": obj({
            "sensor": {"enum": ["EO", "SAR"]}, "gsd_m": num(xlo=0), "swath_km": num(xlo=0), "scene_km2": num(xlo=0),
            "scenes_per_revisit_target": num(1, integer=True, nullable=True)})},
        "target_allowed_modes": STRS, "coverage_allowed_modes": STRS,
        "max_cloud_cover_pct_by_priority": per_priority(num(0, 100)),
        "success_probability": obj({"SAR": num(0, 1), "EO_by_cloud_cap_pct": {"type": "object", "additionalProperties": num(0, 1), "minProperties": 1}})}),
    "season": obj({
        "enabled": B, "month": num(1, 12, integer=True, nullable=True),
        "events": obj({"enabled": B, "tropic_deg": num(0, 90), "monthly_shape": {"type": "object", "additionalProperties": obj({"north": MONTHS, "tropics": MONTHS, "south": MONTHS})}}),
        "cloud": obj({"enabled": B, "reference_cloud_pct": num(1, 99), "concentration": num(xlo=0), "sensitivity": num(0, 1), "factor_range": rng(0),
                      "bands": {"type": "array", "minItems": 1, "items": BAND}, "aoi_override": {"type": "object", "additionalProperties": num(0, 100)}}),
        "solar": obj({"enabled": B, "min_sun_elevation_deg": num(-10, 60)})}),
    "orbit": obj({"enabled": B, "altitude_km": num(300, 1500), "access_jitter_h": num(0, 3), "eo_planes": {"type": "array", "minItems": 1, "items": PLANE}, "sar_planes": {"type": "array", "minItems": 1, "items": PLANE}}),
    "coverage": obj({
        "overlap_fraction": num(0, xhi=0.5), "stripmap_max_scenes": num(1, integer=True), "scenes_per_day": num(xlo=0),
        "min_window_h": num(xlo=0), "max_window_h": num(xlo=0), "passes_per_ca_per_month": {"type": "object", "additionalProperties": num(0), "minProperties": 1},
        "lead_time_h": per_priority(rng(0)), "priority_mix": per_priority(num(0)),
        "recovery": obj({"enabled": B, "max_retries": num(1, integer=True), "resubmit_delay_h": rng(0), "min_window_h": num(xlo=0), "tight_min_window_h": num(xlo=0), "grace_h": num(0), "lead_time_fraction": num(xlo=0, hi=1)})}),
    "tipcue": obj({
        "trigger_name": S, "source_modes": STRS, "only_acquired_scenes": B,
        "cue_probability": obj({"default": num(0, 1), "by_category": {"type": "object", "additionalProperties": num(0, 1)}}, required=["default"]),
        "detection_latency_min": rng(0), "window_h": rng(1, 24), "short_window": obj({"probability": num(0, 1), "window_h": rng(1, 24)}),
        "target_area_km2": num(xlo=0),
        "modes": obj({"default": mix(), "by_category": {"type": "object", "additionalProperties": mix()}}, required=["default"])}),
    "events": obj({"clustering": obj({"enabled": B, "triggers": {"type": "object", "additionalProperties": obj({"follow_on_fraction": num(0, 1), "decay_h": num(xlo=0), "radius_km": num(0)})}}), "priority_mix": mix(), "large_aoi_event_mode": S, "triggers": {"type": "object", "minProperties": 1, "additionalProperties": TRIGGER},
                   "aoi_rules": {"type": "array", "minItems": 1, "items": RULE}}),
    "planning": obj({
        "planned_target_series_per_month": num(0), "materialization_override": {"enum": [None, "single", "split"]}, "tier_weights": {"type": "object", "additionalProperties": num(0)},
        "priority_mix": per_priority(num(0)), "monitoring_plan_weights": per_priority({"type": "object", "additionalProperties": num(0), "minProperties": 1}),
        "monitoring_plans": {"type": "object", "minProperties": 1, "additionalProperties": PLAN},
        "submission_rhythm": obj({"enabled": B, "hourly_weights": {"type": "array", "items": num(0), "minItems": 24, "maxItems": 24}, "weekday_weights": {"type": "array", "items": num(0), "minItems": 7, "maxItems": 7}}),
        "window_profiles": obj({"enabled": B, "file": S, "fallback": {"enum": ["category_median", "table"]}}),
        "single_shot_window_h": obj({"SAR": per_priority(num(xlo=0)), "EO": per_priority(num(xlo=0))}),
        "lead_time_h": per_priority(rng(0)), "target_mode_mix": mix()}),
    "budget": obj({"scene_target": num(xlo=0), "tolerance": num(xlo=0, xhi=1), "calibration": obj({"enabled": B, "max_iterations": num(1, integer=True), "stop_tolerance": num(xlo=0, xhi=1)}),
                       "mode_mix": obj({"pct": {"type": "object", "additionalProperties": num(0, 100)}, "calibrate": B, "tolerance_pp": num(xlo=0, xhi=100),
                                        "max_iterations": num(1, integer=True)})}),
    "output": obj({"output_root": S, "run_dir_pattern": S, "timezone": S, "kml": obj({"max_kml_mb": num(xlo=0)})}),
}


def schema_errors(name, data):
    """Readable messages 'file.yaml: path: problem' for every violation."""
    from jsonschema import Draft202012Validator
    out = []
    for e in sorted(Draft202012Validator(SCHEMAS[name]).iter_errors(data), key=lambda e: list(map(str, e.absolute_path))):
        path = ".".join(map(str, e.absolute_path)) or "(radice)"
        msg = e.message
        if e.validator == "required": msg = f"manca il parametro {e.message.split(chr(39))[1]}"
        elif e.validator == "additionalProperties": msg = "parametro non previsto (errore di battitura?): " + e.message.split("(")[1].split(" was")[0].split(" were")[0].strip("'") if "(" in e.message else msg
        elif e.validator in ("anyOf", "type", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"): msg = f"valore non valido ({e.instance!r}): {e.message if e.validator != 'anyOf' else 'tipo o intervallo non ammesso'}"
        out.append(f"{name}.yaml: {path}: {msg}")
    return out
