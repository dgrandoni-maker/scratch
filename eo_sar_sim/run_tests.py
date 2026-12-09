#!/usr/bin/env python3
"""Run all automatic tests: python3 -I run_tests.py [-v]. Exit code 0 = all passed (skipped tests are reported)."""
import os, sys, unittest
sys.dont_write_bytecode = True
root = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, root)
s = unittest.defaultTestLoader.discover(os.path.join(root, "tests"), top_level_dir=os.path.join(root, "tests"))
r = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1).run(s)
sys.exit(0 if r.wasSuccessful() else 1)
