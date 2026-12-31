# Adapted for KTB Lab from KOJH-archive/ktb_rtd_monitor-Extended- (2490ca2).
# Apache-2.0. Selected routines and local imports; see README.md.
import math
from .basis_engine import FACE, n

BP = 0.01

def bpv(price_at_yield, y, face=FACE):
    """Symmetric +/-1bp repricing, KRW per bp (positive for long bonds)."""
    y = n(y, -49.9, 99.9)
    result = (price_at_yield(y - BP) - price_at_yield(y + BP)) / 2 * n(face, 0) / 100
    if not math.isfinite(result) or result <= 0:
        raise ValueError("invalid BPV")
    return result
