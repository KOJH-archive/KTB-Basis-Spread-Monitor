"""Explicit dated cashflows; no synthetic coupon dates or official settlement claims."""
from lab.engine.basis_engine import day,n,dt
import numpy as np


def holding(start,end,face,opening_dirty,closing_dirty,payments,repo,haircut,capital,
            reinvest,borrow,fee):
    a,b = day(start),day(end)
    days = (b-a).days
    if days<=0 or not n(face) or not isinstance(payments,list):
        raise ValueError("interval or schedule")
    h = n(haircut,0,1)
    principal = n(opening_dirty,.0001)*face/100
    result = dict(mark=(n(closing_dirty,0)-opening_dirty)*face/100,
                  coupon=0.,reinvestment=0.,funding=-principal*(1-h)*n(repo)*days/36500,
                  haircut_cost=-principal*h*n(capital)*days/36500,
                  borrow=-abs(principal)*n(borrow,0)*days/36500 if face<0 else 0,
                  fees=-n(fee,0))
    seen = set()
    for p in payments:
        when = day(p["date"])
        if p["id"] in seen:
            raise ValueError("duplicate payment")
        seen.add(p["id"])
        if a<when<=b:
            amount = n(p["per_100"],0)*face/100
            result["coupon"] += amount
            result["reinvestment"] += amount*n(reinvest)*(b-when).days/36500
    return dict(result,net=sum(result.values()),status="PROXY_ONLY")


def exposure(positions,limits):
    """Worst-case gross across books. Pending lots counted before another ticket."""
    total = []
    gross = margin = lots = 0
    for p in positions:
        qty = p["filled"]+p["pending"]
        if any(type(p[k])!=int for k in ("filled","pending","target")):
            raise ValueError("integer lots")
        v = np.asarray(p["nodes"],float)
        if v.ndim!=1 or not len(v) or not np.isfinite(v).all():
            raise ValueError("nodes")
        total.append(qty*v)
        peak = max(abs(p["filled"]),abs(qty),abs(p["target"]))
        gross += peak*float(abs(v).sum())
        margin += peak*n(p["margin"],0)
        lots += peak
    nodes = np.stack(total).sum(axis=0)
    actual = dict(gross=gross,net=abs(float(nodes.sum())),lots=lots,margin=margin,
                  stress5=float(abs(nodes).sum())*5)
    target = np.stack([p["target"]*np.asarray(p["nodes"],float) for p in positions]).sum(axis=0)
    actual["net"] = max(actual["net"],abs(float(target.sum())))
    actual["stress5"] = max(actual["stress5"],float(abs(target).sum())*5)
    breaches = [k for k,v in actual.items() if v>n(limits[k],0)]
    return dict(actual=actual,nodes=nodes.tolist(),breaches=breaches,
                changes=[] if breaches else [p["target"]-p["filled"]-p["pending"] for p in positions])
