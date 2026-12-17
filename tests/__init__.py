"""Support both unittest discovery at the root and the public run.py entry point."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"core"))
