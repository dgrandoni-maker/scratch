"""Regenerate tests/golden.json after an INTENTIONAL change of the results: python3 -I tests/make_golden.py"""
import json, os, sys, tempfile
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy
from test_simulator import simulate, kpis
with tempfile.TemporaryDirectory() as t:
    s, _ = simulate(os.path.join(t, "g")); g = dict(numpy=numpy.__version__, kpis=kpis(s, os.path.join(t, "g")))
json.dump(g, open(os.path.join(HERE, "golden.json"), "w"), indent=1); print(json.dumps(g, indent=1))
