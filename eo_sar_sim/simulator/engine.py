"""Simulation engine: generates ARs and scenes for one run at a given intensity factor k.

Classes of requests:
  PLANNED_TARGET   series of monitoring requests on site AOI (single AR with N revisits, or one AR per revisit)
  PLANNED_COVERAGE low-resolution coverage passes of the CA grid (scenes cover the CA cell by cell)
  EVENT            post-event series: chain of ARs, window starts at submission and lasts <= 24 h
  CUE              tip&cue: high-resolution request triggered by an acquired low-resolution coverage scene
"""
from types import SimpleNamespace
import math
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from .geo import wkt, rect_ring
from .inputs import load_profiles
from .orbit import Orbit, solar_time_h
from .season import Season


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


class _AOI:
    """Read-only view of the AOI table with dict lookups: A.Tier[id] and A.loc[id].Category give the same values as the DataFrame,
    but pandas indexing one cell at a time was about half of the run time of the simulation."""
    def __init__(self, df): self._df = df; self._c = {}; self.loc = _AOIRows(df)
    def __getattr__(self, col):
        c = self.__dict__["_c"]
        if col not in c: c[col] = self.__dict__["_df"][col].to_dict()
        return c[col]


class _AOIRows:
    def __init__(self, df): self._df = df; self._r = {}
    def __getitem__(self, k):
        if k not in self._r: self._r[k] = SimpleNamespace(**self._df.loc[k].to_dict())        # attribute access on a pandas row is slow
        return self._r[k]


def _pick(rng, weights):
    keys = list(weights)
    w = np.array([weights[k] for k in keys], float)
    return keys[rng.choice(len(keys), p=w / w.sum())]


def period_from_calendar(cfg, seed):
    cal = cfg["calendar"]
    r = np.random.default_rng(seed + 7)
    wu = int(r.integers(cal["warmup_days"][0], cal["warmup_days"][1] + 1))
    cd = int(r.integers(cal["cooldown_days"][0], cal["cooldown_days"][1] + 1))
    m0 = datetime.fromisoformat(cal["reference_month_start"])
    m1 = m0 + timedelta(days=cal["month_days"])
    return dict(M0=m0, M1=m1, T0=m0 - timedelta(days=wu), T1=m1 + timedelta(days=cd), warmup_days=wu, cooldown_days=cd)


def assign_priorities(rng, items, tier_of, mix):
    """Quota assignment: items with better tier tend to get higher priority; counts follow the mix exactly."""
    if not items: return
    score = np.array([tier_rank(tier_of(x)) for x in items]) + rng.normal(0, 0.8, len(items))
    keys = list(mix); w = np.array([mix[k] for k in keys], float); w /= w.sum()
    counts = np.floor(w * len(items)).astype(int)
    for i in np.argsort(-(w * len(items) - counts))[: len(items) - counts.sum()]: counts[i] += 1
    labels = [k for k, c in zip(keys, counts) for _ in range(c)]
    for idx, p in zip(np.argsort(score), labels): items[idx]["priority"] = p


def tier_rank(tier):
    return {"Tier 1": 0, "Tier 2": 1, "Tier 3": 2}.get(tier, 1.5)


def generate(cfg, geo, k, seed, mode_f=None, cov_f=1.0):
    """k: global demand intensity (budget calibration). mode_f: weight multiplier per acquisition mode, applied to every mode choice
    (target mix, event modes, cue mix); cov_f: extra intensity of coverage passes. Both come from the mode-mix calibration (budget.yaml)."""
    rng = np.random.default_rng(seed)
    def wm(d):
        if not mode_f: return d
        w = {m: v * mode_f.get(m, 1.0) for m, v in d.items()}
        return w if sum(w.values()) > 0 else d                     # all allowed modes switched off: keep the configured weights
    per = period_from_calendar(cfg, seed)
    M0, M1, T0, T1 = per["M0"], per["M1"], per["T0"], per["T1"]
    span_s = (T1 - T0).total_seconds()
    factor = span_s / 86400 / cfg["calendar"]["month_days"]       # simulated period / month
    A = _AOI(geo.aoi)
    modes = cfg["sensors"]["modes"]
    pl, cv, tc, ev = cfg["planning"], cfg["coverage"], cfg["tipcue"], cfg["events"]
    cloud_cap = cfg["sensors"]["max_cloud_cover_pct_by_priority"]
    succ = cfg["sensors"]["success_probability"]

    ars, ta_extra = [], []
    ssn = Season(cfg["season"], cfg["calendar"])
    orb = Orbit(cfg["orbit"]); orng, orng_rec = np.random.default_rng([seed, 3141]), np.random.default_rng([seed, 3142])   # separate streams: pass choice never shifts other draws

    def t_uniform(): return T0 + timedelta(seconds=float(rng.uniform(0, span_s)))
    def u(lo, hi, g=None): return float((g or rng).uniform(lo, hi))

    # submission rhythm of planned requests: hour-of-day and weekday weights (rejection sampling on a separate stream)
    sr = pl["submission_rhythm"]; rrng = np.random.default_rng([seed, 6161])
    def t_planned():
        if not sr["enabled"]: return t_uniform()
        hw, dw = np.array(sr["hourly_weights"], float), np.array(sr["weekday_weights"], float); mx = hw.max() * dw.max()
        while True:
            t = T0 + timedelta(seconds=float(rrng.uniform(0, span_s)))
            if rrng.random() * mx <= hw[t.hour] * dw[t.weekday()]: return t

    g_ = None

    def add_ar(**kw):
        a = dict(uid=len(ars), scenes=[], trigger=None, event_time=None, parent_uid=None, parent_scene_uid=None,
                 nominal_interval=None, series_id=None, seq=1, series_len=1, plan="SINGLE_SHOT")
        a.update(kw); ars.append(a); return a

    def outcome(mode, priority, g, lat, lon, t, aoi, aligned):
        """(Acquired/Failed, sun elevation, cloud climatology %) of one scene. The success draw is always one random number, so seasonality changes
        probabilities but not the sequence of draws. EO: cloud climatology scales the probability; with the Sun below the minimum elevation the scene fails."""
        if modes[mode]["sensor"] == "SAR": return ("Acquired" if (g or rng).random() < succ["SAR"] else "Failed"), None, None
        cap = cloud_cap[priority]; p = succ["EO_by_cloud_cap_pct"][cap]; sun = cl = None
        if ssn.cl_on: p = min(0.99, p * ssn.eo_factor(lat, aoi, cap)); cl = ssn.cloud_pct(lat, aoi)
        ok = (g or rng).random() < p
        if ssn.sun_on:
            sun = ssn.sun_elevation(lat, solar_time_h(t, lon))
            if aligned and sun < ssn.min_sun: ok = False
        return ("Acquired" if ok else "Failed"), sun, cl

    def when(a, mode, lat, lon, t0, t1, t_uniform_, pad_min=0):
        """Acquisition time of a scene: a pass of the sun-synchronous planes over the point inside its sub-window [t0, t1] (orbit.yaml); if there is none,
        the pass of the whole request window closest to the sub-window; if there is none either, the uniform draw. Returns (time, aligned), with aligned
        None when orbits are disabled and False when the request window has no pass at all."""
        if not orb.enabled: return t_uniform_, None
        sensor, r_ = modes[mode]["sensor"], (orng if g_ is None else orng_rec)
        t = orb.pick_time(sensor, lat, lon, t0, t1, r_)
        if t is None: t = orb.pick_time(sensor, lat, lon, a["ws"], a["ws"] + timedelta(hours=a["window_h"], minutes=-pad_min), r_, near=t0 + (t1 - t0) / 2)
        return (t, True) if t is not None else (t_uniform_, False)

    def make_scenes(a, centre, cells=None, g=None):
        """Scenes of one AR. Coverage: spread over the window cell by cell. Others: revisits evenly spread over the window."""
        nonlocal g_
        g_ = g
        mode = a["acq_mode"]; n_rev, spr = a["n_rev"], a["spr"]; win = a["window_h"]
        if cells is not None:
            for i in range(spr):
                la1, la2, lo1, lo2 = cells[i]; clat, clon = (la1 + la2) / 2, (lo1 + lo2) / 2
                t_u = a["ws"] + timedelta(hours=(i + u(0.1, 0.9, g)) / spr * win)
                t, al = when(a, mode, clat, clon, a["ws"] + timedelta(hours=i / spr * win), a["ws"] + timedelta(hours=(i + 1) / spr * win), t_u)
                oc, sun, cl = outcome(mode, a["priority"], g, clat, clon, t, a["aoi"], al)
                a["scenes"].append(dict(uid=(a["uid"], i), rev=1, no=i + 1, t=t, lat=clat, lon=clon, aligned=al,
                                        bbox=cells[i], outcome=oc, sun=sun, cloud=cl))
        else:
            slot = win / n_rev
            for r in range(n_rev):
                t_u = a["ws"] + timedelta(hours=(r + u(0.1, 0.9, g)) * slot)
                t_rev, al = when(a, mode, centre[0], centre[1], a["ws"] + timedelta(hours=r * slot), a["ws"] + timedelta(hours=(r + 1) * slot, minutes=-spr), t_u, spr)
                for s in range(spr):
                    ts = t_rev + timedelta(minutes=s); oc, sun, cl = outcome(mode, a["priority"], g, centre[0], centre[1], ts, a["aoi"], al)
                    a["scenes"].append(dict(uid=(a["uid"], r * spr + s), rev=r + 1, no=s + 1, t=ts, aligned=al,
                                            lat=centre[0], lon=centre[1], bbox=None, outcome=oc, sun=sun, cloud=cl))

    # ------------------------------------------------------------ planned target series
    wp = pl["window_profiles"]; prof = None; grng = np.random.default_rng([seed, 4242])   # separate stream: profile draws do not shift other draws
    if wp["enabled"]:
        import os
        prof = load_profiles(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), wp["file"]))

    def profile_window(aoi_id, sensor, pr):
        """Window length (h) of a single planned request: triangular(min, nominal, max) of the AOI's profile, else table fallback."""
        if prof is not None:
            r = A.loc[aoi_id]; sub = r.Subcategory if pd.notna(r.Subcategory) else ""
            t = prof.get((r.Category, sub))
            if t is None and wp["fallback"] == "category_median": t = prof.get((r.Category, None))
            if t is not None:
                lo, mo, hi = t
                return float(grng.triangular(lo, mo, hi)) if hi > lo else lo
        return float(pl["single_shot_window_h"][sensor][pr])
    n_series = int(round(pl["planned_target_series_per_month"] * k * factor))
    site_ids = geo.site_ta_ids
    tw = np.array([pl["tier_weights"][A.Tier[geo.ta_by_id[t]["AOI_ID"]]] for t in site_ids], float)
    series = [dict(ta=site_ids[i], sub0=t_planned()) for i in rng.choice(len(site_ids), size=n_series, p=tw / tw.sum())]
    assign_priorities(rng, series, lambda s: A.Tier[geo.ta_by_id[s["ta"]]["AOI_ID"]], pl["priority_mix"])
    for si, s in enumerate(series):
        ta = geo.ta_by_id[s["ta"]]; pr = s["priority"]
        plan = _pick(rng, pl["monitoring_plan_weights"][pr]); pdef = pl["monitoring_plans"][plan]
        n = int(rng.integers(pdef["revisits"][0], pdef["revisits"][1] + 1))
        mode = _pick(rng, wm(pl["target_mode_mix"])); sensor = modes[mode]["sensor"]
        spr = modes[mode]["scenes_per_revisit_target"]; interval = pdef["interval_h"]
        mat = pl["materialization_override"] or pdef["materialization"]
        lead = lambda: u(*pl["lead_time_h"][pr])
        common = dict(cls="PLANNED_TARGET", mode_ar="Planned", ctype="Target", target_id=ta["TA_ID"], aoi=ta["AOI_ID"], priority=pr,
                      acq_mode=mode, spr=spr, area=ta["Target_Area_km2"], plan=plan, nominal_interval=interval,
                      centre=(ta["Center_Lat"], ta["Center_Lon"]))
        sid = f"SER-PT-{si:06d}"
        if n == 1:
            ws = s["sub0"] + timedelta(hours=lead()); win = profile_window(ta["AOI_ID"], sensor, pr)
            a = add_ar(**common, sub=s["sub0"], ws=ws, window_h=win, n_rev=1, series_id=sid, series_len=1)
            a["we"] = ws + timedelta(hours=win); make_scenes(a, common["centre"])
        elif mat == "split":
            ws0 = s["sub0"] + timedelta(hours=lead())
            for j in range(n):
                wj = min(profile_window(ta["AOI_ID"], sensor, pr), interval) if prof is not None else interval
                ws = ws0 + timedelta(hours=j * interval)
                sub = s["sub0"] if j == 0 else ws - timedelta(hours=u(0.2, 0.8) * interval)
                a = add_ar(**common, sub=sub, ws=ws, window_h=wj, n_rev=1, series_id=sid, seq=j + 1, series_len=n)
                a["we"] = ws + timedelta(hours=wj); make_scenes(a, common["centre"])
        else:
            ws = s["sub0"] + timedelta(hours=lead()); win = (profile_window(ta["AOI_ID"], sensor, pr) + (n - 1) * interval) if prof is not None else n * interval
            a = add_ar(**common, sub=s["sub0"], ws=ws, window_h=win, n_rev=n, series_id=sid, series_len=1)
            a["we"] = ws + timedelta(hours=win); make_scenes(a, common["centre"])

    # ------------------------------------------------------------ planned coverage passes
    passes = []
    for ca in geo.ca_rows:
        tier = A.Tier[ca["AOI_ID"]]
        expected = cv["passes_per_ca_per_month"][tier] * k * cov_f * factor
        m = int(expected) + (1 if rng.random() < expected - int(expected) else 0)
        for i in range(m):                                          # stratified in time: repeated coverage, not clumped
            passes.append(dict(ca=ca["CA_ID"], sub0=T0 + timedelta(seconds=(i + u(0.1, 0.9)) / m * span_s)))
    assign_priorities(rng, passes, lambda p_: A.Tier[geo.ca_by_id[p_["ca"]]["AOI_ID"]], cv["priority_mix"])
    for p_ in passes:
        ca = geo.ca_by_id[p_["ca"]]; cells = geo.ca_cells[ca["CA_ID"]]; pr = p_["priority"]
        win = float(min(max(math.ceil(len(cells) / cv["scenes_per_day"]) * 24, cv["min_window_h"]), cv["max_window_h"]))
        ws = p_["sub0"] + timedelta(hours=u(*cv["lead_time_h"][pr]))
        a = add_ar(cls="PLANNED_COVERAGE", mode_ar="Planned", ctype="Coverage", target_id=ca["CA_ID"], aoi=ca["AOI_ID"], priority=pr,
                   acq_mode=ca["Coverage_Mode"], spr=len(cells), area=ca["Coverage_Area_km2"], sub=p_["sub0"], ws=ws,
                   window_h=win, n_rev=1, centre=None)
        a["we"] = ws + timedelta(hours=win); make_scenes(a, None, cells)

    # ------------------------------------------------------------ event series (chains of ARs)
    pools = {}
    for aoi_id, prof in geo.profiles.items():
        for tg, w in prof.items(): pools.setdefault(tg, []).append((aoi_id, w))
    ev_counter, event_ta_n = 0, {}
    ev_items = []
    pool_f = lambda tg: [ssn.event_factor(tg, float(A.Latitude_dd[a_])) for a_, _ in pools.get(tg, [])]      # seasonal factor of each AOI of a trigger pool
    for name, tr in ev["triggers"].items():
        fm = 1.0
        if ssn.ev_on and pools.get(name): fm = sum(w_ * f_ for (_, w_), f_ in zip(pools[name], pool_f(name))) / sum(w_ for _, w_ in pools[name])
        for _ in range(int(round(tr["monthly_count"] * k * factor * fm))):
            ev_items.append(dict(trigger=name, tr=tr, event_time=t_uniform()))
    # correlated demand: a fraction of the events of a trigger are follow-ons (aftershocks, flood waves, fire spread) of another event of the
    # same type: same AOI, later time (exponential decay), nearby location. Totals per trigger stay unchanged.
    cl = ev["clustering"]; crng = np.random.default_rng([seed, 5151]); done = {}; n_follow = 0
    if cl["enabled"]:
        ev_items.sort(key=lambda e: e["event_time"])
        for tname, cdef in cl["triggers"].items():
            idx = [i for i, e in enumerate(ev_items) if e["trigger"] == tname]
            if len(idx) < 2: continue
            for i in idx:
                e = ev_items[i]; prev = [j for j in idx if j < i and ev_items[j].get("parent") is None]
                if prev and crng.random() < cdef["follow_on_fraction"]:
                    par = ev_items[int(crng.choice(prev))]
                    dt = float(crng.exponential(cdef["decay_h"]))
                    t = par["event_time"] + timedelta(hours=dt)
                    if t < T1: e["event_time"] = t; e["parent"] = par; e["radius_km"] = cdef["radius_km"]; n_follow += 1
    for e in ev_items:
        name, tr = e["trigger"], e["tr"]; pr = _pick(rng, tr.get("priority_mix") or ev["priority_mix"])
        if name not in pools: raise ValueError(f"no AOI can host trigger {name}: check events.aoi_rules")
        names, w = zip(*pools[name]); w = np.array(w, float)
        if ssn.ev_on: w = w * np.array(pool_f(name))
        aoi_id = names[rng.choice(len(names), p=w / w.sum())]
        par = e.get("parent")
        if par is not None and "aoi" in par: aoi_id = par["aoi"]     # follow-on: same AOI as the parent event
        e["aoi"] = aoi_id
        if A.Kind[aoi_id] == "coverage":                              # event TA inside the large AOI
            event_ta_n[aoi_id] = event_ta_n.get(aoi_id, 0) + 1
            area = cfg["geometry"]["event_ta_km2"].get(name, cfg["geometry"]["event_ta_km2"]["default"]); side = math.sqrt(area)
            r_ = A.loc[aoi_id]
            clat = u(r_.Min_Lat_dd, r_.Max_Lat_dd); clon = u(r_.Min_Lon_dd, r_.Max_Lon_dd)
            if par is not None and "centre" in par:                    # follow-on: within radius_km of the parent, inside the AOI
                rad = e["radius_km"] * math.sqrt(crng.random()); ang = crng.uniform(0, 2 * math.pi)
                clat = min(max(par["centre"][0] + rad * math.sin(ang) / 111.195, r_.Min_Lat_dd), r_.Max_Lat_dd)
                clon = min(max(par["centre"][1] + rad * math.cos(ang) / (111.195 * max(math.cos(math.radians(clat)), 0.05)), r_.Min_Lon_dd), r_.Max_Lon_dd)
            e["centre"] = (clat, clon)
            dlat = side / 111.195 / 2; dlon = side / (111.195 * max(math.cos(math.radians(clat)), 0.05)) / 2
            ta = dict(TA_ID=f"TA-{aoi_id}-E{event_ta_n[aoi_id]:02d}", AOI_ID=aoi_id, TA_Type="EVENT", Monitoring_Mode="Triggered",
                      Target_Area_km2=area, Center_Lat=clat, Center_Lon=clon, Min_Lat=clat - dlat, Max_Lat=clat + dlat,
                      Min_Lon=clon - dlon, Max_Lon=clon + dlon, Parent_Scene_ID=None,
                      Polygon_WKT=wkt(rect_ring(clat - dlat, clat + dlat, clon - dlon, clon + dlon)))
            ta_extra.append(ta); mode = ev["large_aoi_event_mode"]
        else:
            ta = geo.ta_by_id[f"TA-{aoi_id}"]; mode = _pick(rng, wm(tr["modes"])); e["centre"] = (ta["Center_Lat"], ta["Center_Lon"])
        spr = tr["scenes_per_revisit"]; rpa = tr["revisits_per_ar"]; step = rpa * tr["nominal_interval_h"]
        n_ar = math.ceil(tr["revisits_total"] / rpa)
        sub1 = e["event_time"] + timedelta(minutes=int(rng.integers(tr["latency_min"][0], tr["latency_min"][1] + 1)))
        ev_counter += 1; sid = f"EVT-{ev_counter:05d}"
        for j in range(n_ar):
            n_rev = min(rpa, tr["revisits_total"] - j * rpa)
            win = u(6, 8) if rng.random() < tr["short_window_probability"] else u(*tr["window_h"])
            win = round(min(win, step - 1.0), 2)          # 1 h margin: submission jitter never makes windows overlap
            sub = sub1 + timedelta(hours=j * step + (u(0, 1) if j else 0))
            a = add_ar(cls="EVENT", mode_ar="Triggered", ctype="Target", target_id=ta["TA_ID"], aoi=aoi_id, priority=pr, acq_mode=mode,
                       spr=spr, area=ta["Target_Area_km2"], sub=sub, ws=sub, window_h=win, n_rev=n_rev, trigger=name,
                       event_time=e["event_time"], plan="POST_EVENT_SERIES", nominal_interval=tr["nominal_interval_h"],
                       series_id=sid, seq=j + 1, series_len=n_ar, centre=(ta["Center_Lat"], ta["Center_Lon"]))
            a["we"] = sub + timedelta(hours=win); make_scenes(a, a["centre"])

    # ------------------------------------------------------------ recovery of missed coverage cells
    # Separate random stream: the rest of the simulation is unchanged by this step.
    rc = cv["recovery"]; rec_n = 0; H = T1 + timedelta(hours=rc["grace_h"])   # recovery horizon
    if rc["enabled"]:
        rg = np.random.default_rng([seed, 7919])
        by_ca = {}
        for a in ars:
            if a["cls"] == "PLANNED_COVERAGE": by_ca.setdefault(a["target_id"], []).append(a)
        missing_of = lambda a: [s for s in a["scenes"] if s["outcome"] != "Acquired" or s["t"] > H]
        for ca_id, plist in by_ca.items():
            if any(not missing_of(a) for a in plist): continue                    # a complete coverage already exists
            for base in sorted(plist, key=lambda a: (len(missing_of(a)), a["ws"])):
                last, missing, tries = base, missing_of(base), 0
                while missing and tries < rc["max_retries"]:
                    tries += 1; n = len(missing)
                    win = float(min(max(math.ceil(n / cv["scenes_per_day"]) * 24, rc["min_window_h"]), cv["max_window_h"]))
                    sub = last["we"] + timedelta(hours=u(*rc["resubmit_delay_h"], rg))
                    lo_, hi_ = cv["lead_time_h"][base["priority"]]; ws = sub + timedelta(hours=u(lo_, lo_ + (hi_ - lo_) * rc["lead_time_fraction"], rg)); we = ws + timedelta(hours=win)
                    if we > H:       # no room for the normal timing: tight retry (shortest delay and lead, window up to the horizon)
                        sub = last["we"] + timedelta(hours=rc["resubmit_delay_h"][0]); ws = sub + timedelta(hours=lo_); we = H
                        win = round((we - ws).total_seconds() / 3600, 2)
                        if win < rc["tight_min_window_h"]: break
                    rec_n += 1
                    r_ = add_ar(cls="PLANNED_COVERAGE", mode_ar="Planned", ctype="Coverage", target_id=ca_id, aoi=base["aoi"], priority=base["priority"],
                                acq_mode=base["acq_mode"], spr=n, area=round(base["area"] * n / base["spr"], 2), sub=sub, ws=ws, window_h=win, n_rev=1,
                                centre=None, plan="COVERAGE_RECOVERY", parent_uid=last["uid"], series_id=f"COVREC-{rec_n:05d}")
                    r_["we"] = we; make_scenes(r_, None, [s["bbox"] for s in missing], rg)
                    last, missing = r_, [s for s in r_["scenes"] if s["outcome"] != "Acquired"]
                if not missing: break

    # ------------------------------------------------------------ tip & cue from acquired low-resolution coverage scenes
    cue_n = 0
    pcue = tc["cue_probability"]; src_modes = set(tc["source_modes"])
    for par in [a for a in ars if a["cls"] == "PLANNED_COVERAGE" and a["acq_mode"] in src_modes]:
        cat = A.Category[par["aoi"]]; p = pcue.get("by_category", {}).get(cat, pcue["default"])
        mix = (tc["modes"].get("by_category") or {}).get(cat, tc["modes"]["default"])
        for sc in par["scenes"]:
            if tc["only_acquired_scenes"] and sc["outcome"] != "Acquired": continue
            if rng.random() >= p: continue
            cue_n += 1
            la1, la2, lo1, lo2 = sc["bbox"]
            clat, clon = u(la1, la2), u(lo1, lo2); side = math.sqrt(tc["target_area_km2"])
            dlat = side / 111.195 / 2; dlon = side / (111.195 * max(math.cos(math.radians(clat)), 0.05)) / 2
            ta = dict(TA_ID=f"TA-CUE-{cue_n:06d}", AOI_ID=par["aoi"], TA_Type="CUE", Monitoring_Mode="Triggered",
                      Target_Area_km2=tc["target_area_km2"], Center_Lat=clat, Center_Lon=clon, Min_Lat=clat - dlat, Max_Lat=clat + dlat,
                      Min_Lon=clon - dlon, Max_Lon=clon + dlon, Parent_Scene_ID=sc["uid"],
                      Polygon_WKT=wkt(rect_ring(clat - dlat, clat + dlat, clon - dlon, clon + dlon)))
            ta_extra.append(ta)
            mode = _pick(rng, wm(mix))
            sub = sc["t"] + timedelta(minutes=u(*tc["detection_latency_min"]))
            win = u(*tc["short_window"]["window_h"]) if rng.random() < tc["short_window"]["probability"] else u(*tc["window_h"])
            a = add_ar(cls="CUE", mode_ar="Triggered", ctype="Target", target_id=ta["TA_ID"], aoi=par["aoi"], priority=par["priority"],
                       acq_mode=mode, spr=modes[mode]["scenes_per_revisit_target"], area=tc["target_area_km2"], sub=sub, ws=sub,
                       window_h=round(win, 2), n_rev=1, trigger=tc["trigger_name"], event_time=sc["t"], plan="SINGLE_SHOT",
                       parent_uid=par["uid"], parent_scene_uid=sc["uid"], series_id=f"CUE-{cue_n:06d}", centre=(clat, clon))
            a["we"] = sub + timedelta(hours=a["window_h"]); make_scenes(a, a["centre"])

    return finalize(cfg, geo, ars, ta_extra, per, k)


def finalize(cfg, geo, ars, ta_extra, per, k):
    modes = cfg["sensors"]["modes"]; cloud_cap = cfg["sensors"]["max_cloud_cover_pct_by_priority"]; A = _AOI(geo.aoi)
    M0, M1 = per["M0"], per["M1"]
    sec = lambda d: d.replace(microsecond=0) if d is not None else None
    for a in ars:                                   # whole seconds everywhere: exact arithmetic on the ISO strings
        for f in ("sub", "ws", "we", "event_time"): a[f] = sec(a[f])
        for s_ in a["scenes"]: s_["t"] = sec(s_["t"])
    ars.sort(key=lambda a: (a["sub"], a["uid"]))
    ar_id = {a["uid"]: f"AR-{i:07d}" for i, a in enumerate(ars, 1)}
    scene_id, n = {}, 0
    for a in ars:
        for s in sorted(a["scenes"], key=lambda s: (s["t"], s["uid"])):
            n += 1; scene_id[s["uid"]] = f"SC-{n:07d}"
    ta_rows = [dict(t) for t in geo.ta_rows + ta_extra]
    for t in ta_rows:
        if t.get("Parent_Scene_ID") is not None: t["Parent_Scene_ID"] = scene_id[t["Parent_Scene_ID"]]
    ar_rows, sc_rows = [], []
    for a in ars:
        mode = a["acq_mode"]; sensor, gsd = modes[mode]["sensor"], modes[mode]["gsd_m"]
        sub = a["sub"].replace(microsecond=0); trig = a["mode_ar"] == "Triggered"
        cov = a["ctype"] == "Coverage"; total = a["n_rev"] * a["spr"]
        assert len(a["scenes"]) == total
        ar_rows.append({
            "AR_ID": ar_id[a["uid"]], "AR_Class": a["cls"], "AOI_ID": a["aoi"], "AOI_Name": A.AOI_Name[a["aoi"]],
            "AOI_Category": A.Category[a["aoi"]], "AOI_Subcategory": A.Subcategory[a["aoi"]],
            "Target_ID": a["target_id"], "Collection_Type": a["ctype"], "TA_ID": None if cov else a["target_id"],
            "CA_ID": a["target_id"] if cov else None, "AR_Mode": a["mode_ar"], "Trigger_Type": a["trigger"],
            "Event_Time_UTC": iso(a["event_time"]) if trig else None, "Submission_Time_UTC": iso(sub),
            "Submission_Latency_Min": int(round((sub - a["event_time"]).total_seconds() / 60)) if trig else None,
            "Priority": a["priority"], "Sensor_Type": sensor, "Acquisition_Mode": mode, "Required_GSD_m": gsd,
            "Max_Cloud_Cover_pct": cloud_cap[a["priority"]] if sensor == "EO" else None,
            "Acq_Window_Start_UTC": iso(a["ws"]), "Acq_Window_End_UTC": iso(a["we"]), "Acq_Window_Hours": round(a["window_h"], 2),
            "Requested_Response_Time_h": int(round((a["we"] - sub).total_seconds() / 3600)),
            "Recurrent_Monitoring": "Y" if (a["series_len"] > 1 or a["n_rev"] > 1) else "N", "Monitoring_Plan": a["plan"],
            "Revisit_Interval_h": a["nominal_interval"], "Effective_Revisit_Interval_h": round(a["window_h"] / a["n_rev"], 2) if a["n_rev"] > 1 else None,
            "Planned_Revisits": a["n_rev"], "Expected_Scenes_Per_Revisit": a["spr"], "Expected_Total_Scenes": total,
            "Expected_Coverage_km2": a["area"], "Series_ID": a["series_id"], "Series_Seq": a["seq"], "Series_Len": a["series_len"],
            "Parent_AR_ID": ar_id[a["parent_uid"]] if a["parent_uid"] is not None else None,
            "Parent_Scene_ID": scene_id[a["parent_scene_uid"]] if a["parent_scene_uid"] is not None else None,
            "Status": "Open" if trig else "Scheduled", "Collection_Status": "Pending" if trig else "Planned",
            "In_Month_Catalog": bool(M0 <= sub < M1)})
        for s in sorted(a["scenes"], key=lambda s: (s["t"], s["uid"])):
            bb = s["bbox"]; t = s["t"].replace(microsecond=0)
            sc_rows.append({
                "Scene_ID": scene_id[s["uid"]], "AR_ID": ar_id[a["uid"]], "AR_Class": a["cls"], "AOI_ID": a["aoi"],
                "AOI_Category": A.Category[a["aoi"]], "Target_ID": a["target_id"], "Collection_Type": a["ctype"], "AR_Mode": a["mode_ar"],
                "Trigger_Type": a["trigger"], "Priority": a["priority"], "Sensor_Type": sensor, "Acquisition_Mode": mode, "GSD_m": gsd,
                "Nominal_Scene_km2": modes[mode]["scene_km2"], "Revisit_No": s["rev"], "Scene_No": s["no"],
                "Planned_Acq_Time_UTC": iso(t), "Center_Lat": round(s["lat"], 5), "Center_Lon": round(s["lon"], 5),
                "Scene_Min_Lat": bb[0] if bb else None, "Scene_Max_Lat": bb[1] if bb else None,
                "Scene_Min_Lon": bb[2] if bb else None, "Scene_Max_Lon": bb[3] if bb else None,
                "Local_Solar_Time": "%02d:%02d" % divmod(int(solar_time_h(t, s["lon"]) * 60), 60), "Pass_Aligned": s.get("aligned"),
                "Sun_Elevation_Deg": None if s.get("sun") is None else round(s["sun"], 1),
                "Cloud_Climatology_pct": None if s.get("cloud") is None else round(s["cloud"], 1), "Simulated_Outcome": s["outcome"], "In_Month": bool(M0 <= t < M1)})
    ar = pd.DataFrame(ar_rows); sc = pd.DataFrame(sc_rows)
    for c in ("Revisit_Interval_h", "Submission_Latency_Min", "Max_Cloud_Cover_pct"): ar[c] = ar[c].astype("Int64")
    return dict(ar=ar, scenes=sc, ta=pd.DataFrame(ta_rows), period=per, k=k)
