# Adapted for KTB Lab from KOJH-archive/ktb_rtd_monitor-Extended- (2490ca2).
# Apache-2.0. Selected routines and local imports; see README.md.
"""Cash-flow key rate repricing; funding-model basket-delta mapped future risk."""
from __future__ import annotations
import numpy as np

def cash_krd(flows,price,face,pillars,discounts):
    """Fit constant z spread to observed dirty price; central +/-1bp zero-node bumps.
    Log-discount interpolation at original curve, linear key-rate hat bumps.
    Flat bump extrapolation outside pillar grid. No rates inferred beyond observed grid."""
    t=np.array([x[0] for x in flows]);amount=np.array([x[1] for x in flows])
    p=np.asarray(pillars);ld=np.asarray(np.log(discounts))
    if np.any(t<=0) or price<=0 or face<=0:raise ValueError("invalid cashflow")
    # Flat zero extrapolation above last, first segment flat forward.
    log=np.interp(t,np.r_[0.,p],np.r_[0.,ld])
    log=np.where(t>p[-1],ld[-1]*t/p[-1],log)
    lo,hi=-1.,1.
    def pv(z):return float(amount@np.exp(log-z*t))
    if not pv(hi)<=price<=pv(lo):raise ValueError("price cannot calibrate z spread")
    for _ in range(45):
        mid=(lo+hi)/2
        if pv(mid)>price:lo=mid
        else:hi=mid
    pv0=amount*np.exp(log-(lo+hi)/2*t)
    hats=np.array([np.interp(t,p,w) for w in np.eye(len(p))])
    v=(np.sinh(.0001*hats*t)@pv0)*face/100
    return v
