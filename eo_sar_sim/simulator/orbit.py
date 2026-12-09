"""Sun-synchronous orbit geometry: local solar time of the passes over a point, and scene time selection inside an acquisition window.

Not an orbit propagator: it uses the analytic geometry of a circular sun-synchronous orbit, so the local solar time of the pass over latitude
phi is fixed (it depends only on the plane and on phi) and its UTC time is that local time minus longitude/15."""
import math
from datetime import timedelta

MU, RE, J2 = 398600.4418, 6378.137, 1.08263e-3          # km3/s2, km, -
OMEGA_SUN = 2 * math.pi / (365.2422 * 86400)             # nodal precession needed to follow the mean Sun (rad/s)


def sso_inclination_deg(alt_km):
    """Inclination (deg) of the circular sun-synchronous orbit at the given altitude."""
    a = RE + alt_km; n = math.sqrt(MU / a ** 3)
    return math.degrees(math.acos(-OMEGA_SUN / (1.5 * J2 * (RE / a) ** 2 * n)))


def lst_at_latitude(ltan_h, lat_deg, inc_deg, ascending):
    """Local mean solar time (hours) of the sub-satellite point at latitude lat_deg on an ascending or descending pass.
    ltan_h is the local time of the ascending node at the equator. The angle between the node and the point, seen from the Earth's axis, is
    atan2(cos(i) sin(u), cos(u)) with u the argument of latitude: the plane is fixed with respect to the Sun, so this is also the local time shift."""
    s = max(-1.0, min(1.0, math.sin(math.radians(lat_deg)) / math.sin(math.radians(inc_deg))))     # beyond the highest latitude: clamp
    u = math.asin(s)
    if not ascending: u = math.pi - u
    d = math.degrees(math.atan2(math.cos(math.radians(inc_deg)) * math.sin(u), math.cos(u))) / 15.0
    return (ltan_h + d) % 24.0


def plane_ltan(plane):
    """LTAN (h) of a plane from its reference node: the descending node is 12 h after the ascending one."""
    return (plane["local_time_h"] - (12.0 if plane["node"] == "descending" else 0.0)) % 24.0


def solar_time_h(t, lon_deg):
    """Local mean solar time (hours) at longitude lon_deg of the UTC datetime t."""
    return (t.hour + t.minute / 60 + t.second / 3600 + lon_deg / 15.0) % 24.0


class Orbit:
    def __init__(self, cfg_orbit):
        self.enabled = cfg_orbit["enabled"]; self.inc = sso_inclination_deg(cfg_orbit["altitude_km"]); self.jit = cfg_orbit["access_jitter_h"]
        self.planes = {"EO": cfg_orbit["eo_planes"], "SAR": cfg_orbit["sar_planes"]}; self._c = {}

    def passes(self, sensor, lat):
        """[(plane index, local solar time of the pass in hours)] for every pass type used by the planes of the sensor, at latitude lat."""
        key = (sensor, round(lat, 1)); r = self._c.get(key)
        if r is None:
            r = []
            for i, pl in enumerate(self.planes[sensor]):
                for asc in ((True, False) if pl["passes"] == "both" else (pl["passes"] == "ascending",)):
                    r.append((i, lst_at_latitude(plane_ltan(pl), lat, self.inc, asc)))
            self._c[key] = r
        return r

    def pick_time(self, sensor, lat, lon, t0, t1, rng, near=None):
        """Time of an acquisition of a point inside [t0, t1]: a pass opportunity (plane chosen with the weights among the planes that have one) plus the
        access jitter, clipped to the interval. With `near` (a datetime) the opportunity closest to it is taken instead of a random one.
        None if no plane passes over the point within the interval (+/- the jitter)."""
        span = (t1 - t0).total_seconds() / 3600.0
        if span <= 0: return None
        h0 = t0.hour + t0.minute / 60 + t0.second / 3600
        cand = {}
        for i, lst in self.passes(sensor, lat):
            u = (lst - lon / 15.0 - h0) % 24.0                       # hours after t0 of the first pass at or after t0 (mod 24)
            x = u - 24.0 if u - 24.0 >= -self.jit else u
            while x <= span + self.jit:
                if x >= -self.jit: cand.setdefault(i, []).append(x)
                x += 24.0
        if not cand: return None
        if near is not None:
            xn = (near - t0).total_seconds() / 3600.0
            x = min((v for c in cand.values() for v in c), key=lambda v: abs(v - xn)) + float(rng.uniform(-self.jit, self.jit))
            return t0 + timedelta(hours=min(max(x, 0.0), span))
        idx = list(cand); w = [self.planes[sensor][i]["weight"] for i in idx]
        i = idx[int(rng.choice(len(idx), p=[v / sum(w) for v in w]))]
        x = cand[i][int(rng.integers(len(cand[i])))] + float(rng.uniform(-self.jit, self.jit))
        return t0 + timedelta(hours=min(max(x, 0.0), span))
