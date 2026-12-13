"""Where things live. Program files (code, config, help, brand, examples) are in the program folder (eo_sar_sim/); the user's
data (runs, scenarios, AOI sets, window-profile sets) are in a separate data folder, so that updating or rolling back the program
never touches them. Data folder: $EO_SAR_DATA if set, else ../dati next to the program folder if it exists (Windows package),
else the program folder itself (development checkout, as before)."""
import os

PROG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_KINDS = ("output", "scenarios", "aoi_sets", "profile_sets")


def data_dir():
    e = os.environ.get("EO_SAR_DATA")
    if e: return os.path.abspath(e)
    d = os.path.abspath(os.path.join(PROG, "..", "dati"))
    return d if os.path.isdir(d) else PROG


def data(*p): return os.path.join(data_dir(), *p)


def resolve(rel):
    """A file named in a configuration (e.g. a window-profile set): user data first, then program files."""
    if os.path.isabs(rel): return rel
    for base in (data_dir(), PROG):
        p = os.path.normpath(os.path.join(base, rel))
        if os.path.exists(p): return p
    return os.path.normpath(os.path.join(PROG, rel))


def version():
    try: return open(os.path.join(PROG, "VERSION"), encoding="utf-8").read().strip()
    except OSError: return "dev"
