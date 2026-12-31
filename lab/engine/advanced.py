# Adapted for KTB Lab from KOJH-archive/ktb_rtd_monitor-Extended- (2490ca2).
# Apache-2.0. Selected routines and local imports; see README.md.
"""Past-only dynamic and dual-futures hedge estimators; yield units bp."""
from __future__ import annotations
import numpy as np

def kalman_beta(history, xkey="f3y", ykey="f10y", process_var=.0001):
    """Random-walk beta on yield changes, no intercept. Estimate observation
    noise from initial half sample only; filtering includes only available history.
    The prior and process variance are research parameters, not calibrated forecasts."""
    y=np.asarray([[h[xkey],h[ykey]] for h in history],float)
    if len(y)<30 or not np.isfinite(y).all():return None
    d=np.diff(y,axis=0)*100
    init=d[:len(d)//2];x,z=init.T
    if x@x<1e-9:return None
    beta=float(x@z/(x@x)); noise=max(float(np.mean((z-beta*x)**2)),.0001)
    variance=1.
    for a,b in d[len(init):]:
        variance+=process_var
        k=variance*a/(a*a*variance+noise)
        beta+=k*(b-a*beta)
        variance=(1-k*a)**2*variance+k*k*noise
    if not .25<=beta<=4:return None
    return dict(beta=beta,standard_error=float(np.sqrt(variance)),observation_variance=noise)
