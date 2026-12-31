"""Point-in-time, close decision / next open replay. No intraday inference."""
from collections import defaultdict
import hashlib
import json

import numpy as np
from lab.engine.basis_engine import MULT, dt, n, day
from lab.engine.models import pca, ar1, empirical_beta
from lab.risk import proxy_dv01
from lab.store import asof, master
from lab.research import overlays
from lab.overlays import regime,enrich,VARIANTS


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()


def fit(panel, window=252, prior=None):
    if window<22 or len(panel)<=window:
        raise ValueError("INSUFFICIENT")
    dates = sorted(panel)[-window-1:]
    y = np.asarray([panel[d] for d in dates],float)
    train = y[:-1]
    model = pca(train)
    if np.linalg.matrix_rank(model["covariance"])<4:
        raise ValueError("singular")
    if prior:
        v = np.array(model["loadings"])
        v[:,(v*np.array(prior["loadings"])).sum(axis=0)<0] *= -1
        model["loadings"] = v.tolist()
    spread = (y[:,3]-y[:,1])*100
    h = spread[:-1]
    ou = ar1(h)
    z = float((spread[-1]-h.mean())/h.std(ddof=1))
    sign = int(np.sign(z)) if ou and abs(z)>=1 else 0
    d3,d10 = [proxy_dv01(t,r) for t,r in zip(("3y","10y"),y[-1,[1,3]])]
    beta = empirical_beta(train[:,1],train[:,3])
    if beta is None:
        raise ValueError("insufficient hedge variance")
    model.update(trained_through=dates[-2],asof=dates[-1],window=window,
                 data_hash=digest([dates,y.tolist()]),z=z,half_life_days=ou and ou["half_life_bars"],
                 direction=sign,dv01=[d3,d10],target=[-round(d10/d3)*sign,sign],
                 minimum_variance=[-round(beta*d10/d3)*sign,sign],
                 status="PROXY_ONLY",evidence="NOT_BACKTESTED")
    model["diagnostics"] = overlays(train,y[-1])
    model["volatility"] = regime(y)
    kalman = model["diagnostics"]["kalman"]
    model["kalman"] = ([-round(kalman["beta"]*d10/d3)*sign,sign] if kalman else [0,0])
    model["spread_bp"] = float(spread[-1])
    model["spread_risk_bp"] = float(np.std(np.diff(h),ddof=1))
    model["forecast_bp"] = float((1-ou["phi"])*(h.mean()-spread[-1])) if ou else None
    model["model_id"] = digest(model)
    return model


def panels(db, dates):
    """Consume revisions in release order, never backfill an earlier decision."""
    sql = """SELECT known,payload FROM facts WHERE kind='yields_daily' ORDER BY known,k"""
    rows = iter(db.execute(sql))
    pending = next(rows,None)
    data = defaultdict(dict)
    last = {}
    complete = {}
    for decision in dates:
        cutoff = dt(decision+"T18:00+09:00").isoformat()
        while pending and pending[0]<=cutoff:
            known,body = pending
            pending = next(rows,None)
            r = json.loads(body)
            d,t = r["trade_date"],r["tenor_years"]
            if t not in (2,3,5,10):
                continue
            if last.get((d,t))==known:
                raise ValueError("ambiguous vintage/source")
            last[d,t] = known
            data[d][t] = r["yield_pct"]
            if len(data[d])==4:
                complete[d] = [data[d][j] for j in (2,3,5,10)]
        yield complete


def settle(positions, target, quotes, fee):
    """Previous settlement to open on old lots, open to settlement on new lots."""
    ledger = []
    for code in sorted(set(positions)|set(target)):
        old,prev = positions.get(code,(0,0))
        qty = target.get(code,0)
        op,mark = quotes[code]
        overnight = old*(op-prev)*MULT
        intraday = qty*(mark-op)*MULT
        vm = overnight+intraday
        ledger.append(dict(code=code,delta=qty-old,position=qty,mark=mark,
                           opening=op,previous=prev,overnight=round(overnight,6),
                           open_to_mark=round(intraday,6),vm=round(vm,6),fee=abs(qty-old)*n(fee,0)))
    return {k:(v,quotes[k][1]) for k,v in target.items() if v},ledger


def metrics(ledger):
    if not ledger:
        return None
    daily = defaultdict(float)
    for e in ledger:
        daily[e["date"]] += e["vm"]-e["fee"]
    pnl = np.array(list(daily.values()))
    equity = np.r_[0,np.cumsum(pnl)]
    turnover = sum(abs(e["delta"]) for e in ledger)
    return dict(days=len(pnl),turnover=turnover,vm=sum(e["vm"] for e in ledger),
                fees=sum(e["fee"] for e in ledger),net=float(equity[-1]),
                no_trade=0,vol_krw=float(pnl.std(ddof=1)) if len(pnl)>1 else None,
                drawdown_krw=float((np.maximum.accumulate(equity)-equity).max()),
                slippage_stress_krw=[float(equity[-1]-turnover*i*10000) for i in (1,2)],
                evidence="INSUFFICIENT" if len(pnl)<60 else "SCENARIO_ONLY")


def walk(db, calendar, fee=None, window=252, strategy="target",participant=None):
    """Calendar entries are predeclared trade dates, actual contract pair and decision availability."""
    if len(calendar)<window+2:
        raise ValueError("INSUFFICIENT")
    if fee is not None:
        fee = n(fee,0)
    dates = [x["date"] for x in calendar]
    if sorted(set(dates))!=dates or any(day(d).isoformat()!=d for d in dates):
        raise ValueError("calendar")
    ledger,models,positions = [],[],{}
    for i,panel in enumerate(panels(db,dates[window:-1]),window):
        d,next_day = dates[i:i+2]
        selected = {k:panel[k] for k in dates[i-window:i+1] if k in panel}
        model = fit(selected,window,models[-1] if models else None)
        if strategy in VARIANTS:
            enrich(model,db,calendar,i,participant)
            del model["model_id"]
            model["model_id"] = digest(model)
        models.append(model)
        if fee is None:
            continue
        row = calendar[i+1]
        codes = row["codes"]
        if len(set(codes))!=2 or len(codes)!=2 or dt(row["known_at"])>dt(d+"T18:00+09:00"):
            raise ValueError("roll unknown")
        target = dict(zip(codes,model[strategy],strict=True))
        quotes = {}
        required = set(target)|set(positions)
        for r in asof(db,"futures_daily",next_day+"T18:00+09:00",next_day):
            code = r["contract_code"]
            if code not in required or r["trade_date"]!=next_day or r["session"]!="DAY":
                continue
            ref = master(db,"futures_master",d+"T18:00+09:00",next_day,contract_code=code)
            if (code in quotes or ref["product"]!=r["product"] or
                (code in codes and r["product"]!=("3F","10F")[codes.index(code)]) or
                not ref["first_trade_date"]<=next_day<=ref["last_trade_date"] or
                (ref["face_krw"],ref["tick_size_pt"],ref["tick_value_krw"])!=(100000000,.01,10000)):
                raise ValueError("contract mismatch")
            quotes[code] = r["open_pt"],r["settle_pt"]
        if quotes.keys()!=required:
            raise ValueError("unresolved marks")
        positions,entries = settle(positions,target,quotes,fee)
        ledger.extend(dict(e,decision=d,date=next_day,regime=model["volatility"]["label"]) for e in entries)
    vm = sum(e["vm"] for e in ledger)
    fees = sum(e["fee"] for e in ledger)
    return dict(models=models,ledger=ledger,open_positions=positions,metrics=metrics(ledger),
                calendar_hash=digest(calendar),strategy=strategy,fee_per_side=fee,
                scenario_net=[round(vm-m*fees,4) for m in (1,2,3)] if ledger else None,
                evidence="NOT_BACKTESTED",mode="OBSERVE",live_order=False)
