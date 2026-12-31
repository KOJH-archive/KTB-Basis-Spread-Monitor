"""Offline research. The independent legacy checkout supplies shared calculations."""
from pathlib import Path
import sys

REFERENCE = Path(__file__).resolve().parents[2] / "curve-reference"
if (REFERENCE / "curve_lab/models.py").is_file():
    sys.path.append(str(REFERENCE))
