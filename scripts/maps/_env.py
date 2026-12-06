"""Path setup for scripts run with `python3 -I` (which drops user site-packages).

Inputs and outputs live in the repo's assets/ folder; the raw Overpass
responses and the Inter font go in assets/raw/, which is not committed.
"""
import os, site, sys
sys.path.append(site.getusersitepackages())
SCRIPTS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(SCRIPTS))
ROOT = os.path.join(REPO, "assets")
RAW = os.path.join(ROOT, "raw", "osm")
