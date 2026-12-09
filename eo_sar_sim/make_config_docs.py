#!/usr/bin/env python3
"""Generate docs/CONFIG.md from the YAML files in config/: the comments above each key are the documentation.

Usage: python3 -I make_config_docs.py [config_dir] [output_md]
"""
import os, sys
import yaml

CFG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "config")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "CONFIG.md")
FILES = ["calendar", "geometry", "sensors", "orbit", "season", "coverage", "tipcue", "events", "planning", "budget", "output"]


def cell(v, limit=None):
    s = str(v).replace("|", "\\|").replace("\n", " ")
    return s if not limit or len(s) <= limit else s[:limit - 3] + "..."


def get(d, path):
    for p in path:
        d = d[p] if isinstance(d, dict) and p in d else None
        if d is None: return None
    return d


def parse(path):
    """Returns (header, [(path, comment)]) reading '# comment' lines directly above 'key:' lines."""
    header, entries, buf, stack, seen_key = [], [], [], [], False
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n"); st = line.strip()
        if not st:
            if not seen_key and buf: header, buf = buf, []
            continue
        if st.startswith("#"): buf.append(st.lstrip("# ").strip()); continue
        if st.startswith("- "):
            buf = []; continue
        if ":" in st:
            seen_key = True
            indent = len(line) - len(line.lstrip(" ")); key = st.split(":", 1)[0].strip().strip('"')
            while stack and stack[-1][0] >= indent: stack.pop()
            stack.append((indent, key)); entries.append(([k for _, k in stack], " ".join(buf))); buf = []
    return header, entries


out = ["# Riferimento della configurazione", "",
       "Generato da `make_config_docs.py` a partire dai commenti dei file in `config/`. Non modificare a mano: "
       "per cambiare una descrizione, modifica il commento nel file YAML e rigenera.", ""]
for name in FILES:
    path = os.path.join(CFG, f"{name}.yaml"); data = yaml.safe_load(open(path, encoding="utf-8"))
    header, entries = parse(path)
    out += [f"## `{name}.yaml`", "", "  \n".join(header), "", "| Parametro | Valore | Descrizione |", "|---|---|---|"]
    inherited = {}
    for p, c in entries:
        if c and not c.startswith("ASSUNTO"): inherited.setdefault((len(p), p[0], p[-1]), c)   # first instance documents the others
    for p, c in entries:
        v = get(data, p)
        base = inherited.get((len(p), p[0], p[-1]), "")
        c = (base + " " + c).strip() if c.startswith("ASSUNTO") else (c or base)
        if isinstance(v, dict): shown = "(sezione)"
        elif isinstance(v, list) and v and isinstance(v[0], dict): shown = f"{len(v)} elementi (tabella sotto)"
        else: shown = cell(v, 60)
        out.append(f"| `{'.'.join(p)}` | {shown} | {cell(c)} |")
    out.append("")
    for p, c in entries:
        v = get(data, p)
        if isinstance(v, list) and v and isinstance(v[0], dict):
            if all("triggers" in r for r in v):
                out += [f"### `{'.'.join(p)}`", "", c, "", "| # | Condizione | Trigger (peso) |", "|---|---|---|"]
                for i, r in enumerate(v, 1):
                    cond = ", ".join(f"{k}=`{x}`" for k, x in r.items() if k != "triggers") or "(tutte le AOI della categoria)"
                    out.append(f"| {i} | {cell(cond)} | {cell(', '.join(f'{k} {w}' for k, w in r['triggers'].items()))} |")
            else:                                                   # generic list of objects (e.g. orbital planes)
                cols = list(v[0])
                out += [f"### `{'.'.join(p)}`", "", c, "", "| # | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
                for i, r in enumerate(v, 1): out.append(f"| {i} | " + " | ".join(cell(r.get(k, "")) for k in cols) + " |")
            out.append("")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w", encoding="utf-8").write("\n".join(out) + "\n")
print(f"written {OUT}")
