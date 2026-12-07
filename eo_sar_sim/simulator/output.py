"""Output folder naming (config/output.yaml) and KML/KMZ writing by size threshold."""
import datetime as dt, os, re, zipfile
from zoneinfo import ZoneInfo
import yaml


def next_run_dir(cfg, base_dir):
    o = cfg["output"]; root = os.path.join(base_dir, o["output_root"]); os.makedirs(root, exist_ok=True)
    nums = [int(m.group(1)) for d in os.listdir(root) if (m := re.match(r"run(\d+)_", d))]
    now = dt.datetime.now(ZoneInfo(o["timezone"]))
    name = o["run_dir_pattern"].format(n=max(nums, default=0) + 1, date=now.strftime("%Y%m%d"), time=now.strftime("%H%M%S"))
    path = os.path.join(root, name); os.makedirs(path)
    return path


def kml_threshold_mb(out_dir):
    for p in (os.path.join(out_dir, "config_used", "output.yaml"), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "output.yaml")):
        if os.path.exists(p): return float(yaml.safe_load(open(p, encoding="utf-8"))["kml"]["max_kml_mb"])
    return 5.0


def write_geo(base, text, max_mb):
    """Write `base`.kml if the text is at most max_mb, else `base`.kmz. Returns the path."""
    data = text.encode("utf-8")
    for ext in (".kml", ".kmz"):
        if os.path.exists(base + ext): os.remove(base + ext)
    if len(data) <= max_mb*1024*1024:
        open(base + ".kml", "wb").write(data); return base + ".kml"
    with zipfile.ZipFile(base + ".kmz", "w", zipfile.ZIP_DEFLATED) as z: z.writestr("doc.kml", data)
    return base + ".kmz"


def read_geo(base):
    if os.path.exists(base + ".kml"): return open(base + ".kml", encoding="utf-8").read()
    return zipfile.ZipFile(base + ".kmz").read("doc.kml").decode("utf-8")
