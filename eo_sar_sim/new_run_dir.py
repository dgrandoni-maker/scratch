#!/usr/bin/env python3
"""Create and print the folder of a new run (see config/output.yaml)."""
import os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from simulator.config import load_config
from simulator.output import next_run_dir
from simulator.paths import data_dir
print(next_run_dir(load_config(os.path.join(HERE, "config")), data_dir()))
