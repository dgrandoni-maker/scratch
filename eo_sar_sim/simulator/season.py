"""Optional seasonality and climate (config/season.yaml): event counts by month and hemisphere, cloud climatology -> EO success probability,
sun elevation -> EO usability. Simple, indicative models: they make requests and outcomes realistic, they do not forecast weather."""
import math
from datetime import date


def betainc(a, b, x):
    """Regularised incomplete beta function I_x(a, b), pure Python (continued fraction, Numerical Recipes): the Windows package has no scipy."""
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))

    def cf(a, b, x):
        tiny = 1e-300; qab, qap, qam = a + b, a + 1.0, a - 1.0
        c = 1.0; d = 1.0 - qab * x / qap
        d = 1.0 / (d if abs(d) > tiny else tiny); h = d
        for m in range(1, 300):
            m2 = 2 * m
            aa = m * (b - m) * x / ((qam + m2) * (a + m2))
            d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c; c = c if abs(c) > tiny else tiny; h *= d * c
            aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
            d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c; c = c if abs(c) > tiny else tiny; de = d * c; h *= de
            if abs(de - 1.0) < 3e-16: break
        return h
    if x < (a + 1.0) / (a + b + 2.0): return front * cf(a, b, x) / a
    return 1.0 - front * cf(b, a, 1.0 - x) / b


class Season:
    def __init__(self, scfg, calendar):
        self.cfg = scfg; self.enabled = bool(scfg["enabled"])
        m = scfg["month"] or int(str(calendar["reference_month_start"])[5:7])
        self.month = int(m)
        y = int(str(calendar["reference_month_start"])[:4])
        doy = date(y, self.month, 15).timetuple().tm_yday
        self.decl = 23.44 * math.sin(math.radians(360.0 * (284 + doy) / 365.0))       # solar declination (deg), mid-month
        ev = scfg["events"]; self.ev_on = self.enabled and ev["enabled"]; self.tropic = ev["tropic_deg"]
        self.shape = {t: {b: [x / (sum(v) / 12.0) for x in v] for b, v in bands.items()} for t, bands in (ev.get("monthly_shape") or {}).items()}
        c = scfg["cloud"]; self.cl_on = self.enabled and c["enabled"]; self.bands = c["bands"]; self.kappa = c["concentration"]
        self.ref = c["reference_cloud_pct"]; self.fmin, self.fmax = c["factor_range"]; self.gamma = c["sensitivity"]; self.over = c.get("aoi_override") or {}
        so = scfg["solar"]; self.sun_on = self.enabled and so["enabled"]; self.min_sun = so["min_sun_elevation_deg"]
        self._pc = {}

    # ---- events
    def band(self, lat):
        return "north" if lat >= self.tropic else "south" if lat <= -self.tropic else "tropics"

    def event_factor(self, trigger, lat):
        if not self.ev_on or trigger not in self.shape: return 1.0
        return self.shape[trigger][self.band(lat)][self.month - 1]

    # ---- cloud
    def cloud_pct(self, lat, aoi=None):
        """Typical cloud fraction (%) at the latitude in the reference month, or the AOI override."""
        if aoi in self.over: return float(self.over[aoi])
        a = abs(lat)
        b = next((x for x in self.bands if x["lat_min"] <= a <= x["lat_max"]), self.bands[-1])
        peak = b["peak_month_north"] + (0 if lat >= 0 else 6)
        return min(98.0, max(2.0, b["mean_pct"] + b["amplitude_pct"] * math.cos(2 * math.pi * (self.month - peak) / 12.0)))

    def p_clear(self, mean_pct, cap_pct):
        """P(scene cloud cover <= cap) for a Beta distribution with the given mean and concentration."""
        key = (round(mean_pct, 1), cap_pct)
        if key not in self._pc:
            mu = min(0.98, max(0.02, mean_pct / 100.0)); self._pc[key] = float(betainc(mu * self.kappa, (1 - mu) * self.kappa, cap_pct / 100.0))
        return self._pc[key]

    def eo_factor(self, lat, aoi, cap_pct):
        """Multiplier of the EO success probability: clear-scene chance here vs at the reference global cloudiness."""
        if not self.cl_on: return 1.0
        r = self.p_clear(self.cloud_pct(lat, aoi), cap_pct) / self.p_clear(self.ref, cap_pct)
        return min(self.fmax, max(self.fmin, r ** self.gamma))

    # ---- sun
    def sun_elevation(self, lat, lst_h):
        la, de, h = math.radians(lat), math.radians(self.decl), math.radians(15.0 * (lst_h - 12.0))
        return math.degrees(math.asin(max(-1.0, min(1.0, math.sin(la) * math.sin(de) + math.cos(la) * math.cos(de) * math.cos(h)))))
