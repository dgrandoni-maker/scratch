"""Checks and loaders for the input files: AOI master (CSV + KML) and acquisition window profiles (CSV)."""
import hashlib, os
import pandas as pd

AOI_COLS = ["AOI_ID", "AOI_Name", "Category", "Subcategory", "Latitude_dd", "Longitude_dd", "Min_Lat_dd", "Max_Lat_dd", "Min_Lon_dd", "Max_Lon_dd",
            "AOI_Area_km2", "Priority_Tier", "Parent_AOI_ID", "UDM_Eligible", "Hazard_Context"]
PROFILE_COLS = ["Profile_ID", "Category", "Subcategory", "AR_Mode", "Window_Min_Hours", "Window_Nominal_Hours", "Window_Max_Hours", "Distribution"]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]


def _cols(df, need, where, out):
    miss = [c for c in need if c not in df.columns]
    if miss: out.append(("ERRORE", where, f"colonne mancanti: {', '.join(miss)}"))
    return not miss


def check_aoi(aoi_csv, aoi_kml, cfg):
    """Returns [(level, file, message)]."""
    out = []; name = os.path.basename(aoi_csv)
    aoi = pd.read_csv(aoi_csv)
    if not _cols(aoi, AOI_COLS, name, out): return out
    if aoi.AOI_ID.duplicated().any(): out.append(("ERRORE", name, f"AOI_ID duplicati: {aoi.AOI_ID[aoi.AOI_ID.duplicated()].tolist()[:5]}"))
    for c in ("AOI_ID", "AOI_Name", "Category"):
        if aoi[c].isna().any(): out.append(("ERRORE", name, f"{c} vuoto in {int(aoi[c].isna().sum())} righe (prime: {aoi.AOI_ID[aoi[c].isna()].tolist()[:5]})"))
    bad = aoi[~(aoi.Min_Lat_dd.between(-90, 90) & aoi.Max_Lat_dd.between(-90, 90) & aoi.Min_Lon_dd.between(-180, 180) & aoi.Max_Lon_dd.between(-180, 180))]
    big = bad[(bad[["Min_Lat_dd", "Max_Lat_dd"]].abs() > 90).any(axis=1) | (bad[["Min_Lon_dd", "Max_Lon_dd"]].abs() > 181).any(axis=1)]
    if len(big): out.append(("ERRORE", name, f"coordinate fuori intervallo: {big.AOI_ID.tolist()[:5]}"))
    soft = bad[~bad.AOI_ID.isin(big.AOI_ID)]
    if len(soft): out.append(("ATTENZIONE", name, f"bounding box che sconfina oltre +-180 gradi di longitudine (antimeridiano, entro 1 grado): {soft.AOI_ID.tolist()[:5]}"))
    bad = aoi[(aoi.Max_Lat_dd <= aoi.Min_Lat_dd) | (aoi.Max_Lon_dd <= aoi.Min_Lon_dd)]
    if len(bad): out.append(("ERRORE", name, f"bounding box vuoto o invertito (max <= min): {bad.AOI_ID.tolist()[:5]}"))
    if (aoi.AOI_Area_km2 <= 0).any() or aoi.AOI_Area_km2.isna().any(): out.append(("ERRORE", name, "AOI_Area_km2 mancante o non positiva"))
    par = aoi.Parent_AOI_ID.dropna(); miss = sorted(set(par) - set(aoi.AOI_ID))
    if miss: out.append(("ATTENZIONE", name, f"{len(miss)} Parent_AOI_ID non presenti nel file (AOI figlie ricevute senza padre): {miss[:5]}"))
    tiers = set(cfg["planning"]["tier_weights"]); unk = sorted(set(aoi.Priority_Tier.fillna("UNSET")) - tiers)
    if unk: out.append(("ERRORE", name, f"Priority_Tier non presenti in planning.tier_weights: {unk}"))
    unk = sorted(set(aoi.Priority_Tier.fillna("UNSET")) - set(cfg["coverage"]["passes_per_ca_per_month"]))
    if unk: out.append(("ERRORE", name, f"Priority_Tier non presenti in coverage.passes_per_ca_per_month: {unk}"))
    # every AOI must match an events.aoi_rules rule
    from .geo import aoi_trigger_profiles
    try:
        prof = aoi_trigger_profiles(aoi, cfg["events"]["aoi_rules"]); nomatch = sorted(set(aoi.AOI_ID) - set(prof))
    except Exception as e:
        nomatch = []; out.append(("ERRORE", name, f"regole events.aoi_rules non applicabili: {e}"))
    else:
        hosted = {t for p in prof.values() for t in p}
        lost = sorted(t for t, d in cfg["events"]["triggers"].items() if d["monthly_count"] > 0 and t not in hosted)
        if lost: out.append(("ERRORE", name, f"trigger senza AOI che possa ospitarli (aggiungi una regola in events.aoi_rules o metti monthly_count a 0): {lost}"))
    if nomatch: out.append(("ATTENZIONE", name, f"{len(nomatch)} AOI senza regola events.aoi_rules (non avranno trigger): {nomatch[:5]}"))
    if aoi_kml:
        from .geo import read_kml_polygons
        kml = read_kml_polygons(aoi_kml); k = os.path.basename(aoi_kml)
        if set(kml) != set(aoi.AOI_ID): out.append(("ERRORE", k, f"AOI diverse dal CSV: solo nel KML {sorted(set(kml) - set(aoi.AOI_ID))[:5]}, solo nel CSV {sorted(set(aoi.AOI_ID) - set(kml))[:5]}"))
    return out


def check_profiles(path, aoi_csv, cfg):
    out = []; name = os.path.basename(path)
    if not os.path.exists(path): return [("ERRORE", name, f"file non trovato: {path}")]
    w = pd.read_csv(path)
    if not _cols(w, PROFILE_COLS, name, out): return out
    if w.Profile_ID.duplicated().any(): out.append(("ERRORE", name, "Profile_ID duplicati"))
    dup = w[w.duplicated(["Category", "Subcategory", "AR_Mode"], keep=False)]
    if len(dup): out.append(("ERRORE", name, f"piu' profili per la stessa categoria/sottocategoria: {dup.Profile_ID.tolist()[:5]}"))
    for c in ("Window_Min_Hours", "Window_Nominal_Hours", "Window_Max_Hours"):
        if pd.to_numeric(w[c], errors="coerce").isna().any(): out.append(("ERRORE", name, f"{c} non numerico o vuoto"))
    if not out:
        bad = w[~((w.Window_Min_Hours > 0) & (w.Window_Min_Hours <= w.Window_Nominal_Hours) & (w.Window_Nominal_Hours <= w.Window_Max_Hours))]
        if len(bad): out.append(("ERRORE", name, f"serve 0 < min <= nominale <= max: {bad.Profile_ID.tolist()[:5]}"))
    if not w.Distribution.eq("Triangular").all(): out.append(("ERRORE", name, "Distribution: solo 'Triangular' e' supportata"))
    if not w.AR_Mode.eq("Planned").all(): out.append(("ERRORE", name, "AR_Mode: solo 'Planned'"))
    aoi = pd.read_csv(aoi_csv); aoi["Subcategory"] = aoi.Subcategory.fillna("")
    have = set(zip(w.Category, w.Subcategory.fillna(""))); need = set(zip(aoi.Category, aoi.Subcategory))
    miss = sorted(need - have)
    if miss:
        fb = cfg["planning"]["window_profiles"]["fallback"]
        out.append(("ATTENZIONE", name, f"{len(miss)} categorie/sottocategorie delle AOI senza profilo (si usa il ripiego '{fb}'): {miss[:4]}"))
    extra = sorted(have - need)
    if extra: out.append(("INFO", name, f"{len(extra)} profili non usati da nessuna AOI"))
    return out


def load_profiles(path):
    """{(category, subcategory): (min, nominal, max)} plus {(category, None): medians} used as category fallback."""
    w = pd.read_csv(path); w["Subcategory"] = w.Subcategory.fillna("")
    prof = {(r.Category, r.Subcategory): (float(r.Window_Min_Hours), float(r.Window_Nominal_Hours), float(r.Window_Max_Hours)) for r in w.itertuples()}
    for cat, g in w.groupby("Category"):
        prof[(cat, None)] = (float(g.Window_Min_Hours.median()), float(g.Window_Nominal_Hours.median()), float(g.Window_Max_Hours.median()))
    return prof
