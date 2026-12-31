"""Frozen research rules. Only available contract-level DAY data are eligible."""
import numpy as np
from lab.engine.basis_engine import dt
from lab.store import asof

VARIANTS = ("flow","flow_filter","regime","combined")


def regime(y):
    spread = (y[:,3]-y[:,1])*100
    changes = np.diff(spread)
    windows = np.lib.stride_tricks.sliding_window_view(changes,20)
    vol = windows.std(axis=1,ddof=1)
    low,high = np.quantile(vol[:-1],[.25,.75])
    label = "high" if vol[-1]>high else "low" if vol[-1]<low else "normal"
    return dict(label=label,vol20_bp=float(vol[-1]),q25=float(low),q75=float(high))


def flow(db,calendar,i,participant):
    prior,current,execution = calendar[i-1:i+2]
    d = current["date"]
    cutoff = d+"T18:00+09:00"
    codes = current.get("codes")
    if not codes or len(codes)!=2 or codes!=prior.get("codes") or codes!=execution.get("codes"):
        return dict(status="ROLL_OR_MAPPING")
    if dt(current["known_at"])>dt(cutoff) or dt(execution["known_at"])>dt(cutoff):
        return dict(status="UNKNOWN_CONTRACT")
    records = asof(db,"investor_daily",cutoff,d)
    previous = asof(db,"futures_daily",prior["date"]+"T18:00+09:00",prior["date"])
    legs = []
    for product,code in zip(("3F","10F"),codes):
        def match(r):
            return r["session"]=="DAY" and r["product"]==product and r["contract_code"]==code
        rows = [r for r in records if match(r) and r["participant"]==participant and r["scope"]=="contract"]
        oi = [r["oi_contracts"] for r in previous if match(r)]
        if len(rows)!=1 or len(oi)!=1 or oi[0]<=0:
            return dict(status="MISSING_FLOW_OR_OI")
        r = rows[0]
        legs.append(dict(code=code,net=r["net_contracts"],prior_oi=oi[0],published=r["published_at"],
                         source=r["source"],vintage=r["vintage_id"],ratio=r["net_contracts"]/oi[0]))
    return dict(status="AVAILABLE",legs=legs,spread=legs[1]["ratio"]-legs[0]["ratio"])


def enrich(model,db,calendar,i,participant):
    f = flow(db,calendar,i,participant) if participant else dict(status="NOT_REQUESTED")
    model["flow_input"] = f
    model["participant"] = participant
    direction = int(np.sign(f["spread"])) if f["status"]=="AVAILABLE" else 0
    d3,d10 = model["dv01"]
    model["flow"] = [-round(d10/d3)*direction,direction]
    model["flow_filter"] = model["target"] if direction==model["direction"] else [0,0]
    allowed = model["volatility"]["label"]!="high"
    model["regime"] = model["target"] if allowed else [0,0]
    model["combined"] = model["flow_filter"] if allowed else [0,0]
