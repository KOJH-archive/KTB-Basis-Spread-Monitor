"""Non-trading diagnostics. Never label reference observations as fills."""
import numpy as np
from lab.engine.basis_engine import dt, n, KST
from lab.engine.models import butterfly_weights, nelson_siegel
from lab.engine.advanced import kalman_beta


def overlays(train,current):
    weights = butterfly_weights(3,5,10)
    history = [dict(f3y=x[1],f10y=x[3]) for x in train]
    vol = np.diff(train[:,3]-train[:,1])*100
    return dict(fly_bp=float(current[1:]@weights)*100,
                kalman=kalman_beta(history),ns=nelson_siegel([2,3,5,10],current),
                spread_vol_20_bp=float(vol[-20:].std(ddof=1)),
                cash_futures="BLOCKED_D1",flow="UNAVAILABLE")


def markouts(rows,horizon=5):
    """Exact 1s observations only, no interpolation; group by KST day/session/contract."""
    if horizon not in (5,30,60):
        raise ValueError("horizon")
    groups = {}
    for r in rows:
        t = dt(r["observed"])
        key = t.astimezone(KST).date().isoformat(),r["session"],r["code"]
        group = groups.setdefault(key,{})
        if t in group:
            raise ValueError("duplicate")
        group[t] = None
        if not r.get("source_event_at") or r.get("firm") is not True:
            continue
        if not 0<=(t-dt(r["source_event_at"])).total_seconds()<=3:
            continue
        bid,ask = n(r["bid"],.01),n(r["ask"],.01)
        if bid<ask:
            group[t] = (bid+ask)/2
    by_day = {}
    for (d,_,_),group in groups.items():
        series = sorted(group.items())
        start = 0
        for i,(t,mid) in enumerate(series):
            if mid is None:
                start = i+1
            elif i>0 and (t-series[i-1][0]).total_seconds()!=1:
                start = i
            elif i-start==horizon:
                by_day.setdefault(d,[]).append(mid-series[start][1])
                start = i+1
    dates = sorted(by_day)
    return dict(status="INSUFFICIENT" if len(dates)<60 else "EXPLORATORY",
                train=dates[:-21],purge=dates[-21:-20],holdout=dates[-20:] if len(dates)>=60 else [],
                changes_pt=by_day,fill_model="BLOCKED_NO_ACTUAL_FILLS")


def relative_value(db,date,contract,version,capital,reinvest):
    """Research proxy only. Explicit per-bond funding and point-in-time composition."""
    from lab.store import asof,master
    from lab.risk import carry
    from lab.engine.basis_engine import day,yield_from_dirty,standard_price
    when = date+"T18:00+09:00"

    def one(values):
        if len(values)!=1:
            raise ValueError("BLOCKED_D1")
        return values[0]

    ref = master(db,"futures_master",when,date,contract_code=contract)
    if not ref["first_trade_date"]<=date<ref["fixing_date"] or ref["rule_version"]!=version:
        raise ValueError("invalid fixing or version")
    basket = [r for r in asof(db,"basket_history",when) if r["contract_code"]==contract
              and r["effective_from"]<=date<=r["effective_to"]]
    if (any(r["rule_version"]!=version or r["weight"]<=0 for r in basket)
            or len(set(r["isin"] for r in basket))!=len(basket)
            or abs(sum(r["weight"] for r in basket)-1)>1e-8):
        raise ValueError("basket unavailable")
    futures = one([r for r in asof(db,"futures_daily",when,date)
                   if r["contract_code"]==contract and r["product"]==ref["product"] and r["session"]=="DAY"])
    flows = [r for r in asof(db,"investor_daily",when,date)
             if r["contract_code"]==contract and r["product"]==ref["product"]
             and r["session"]=="DAY" and r["scope"]=="contract"]
    legs = []
    for r in basket:
        isin = r["isin"]
        bond = master(db,"cash_master",when,date,isin=isin)
        cash = one([x for x in asof(db,"cash_daily",when,date) if x["isin"]==isin])
        a,b = day(cash["settlement_date"]),day(ref["fixing_date"])
        if (bond["frequency"]!=2 or not day(bond["issue_date"])<=a<b<day(bond["maturity"])
                or a<day(date)):
            raise ValueError("unsupported schedule")
        funding = one([x for x in asof(db,"funding_daily",when,date)
                       if x["collateral_id"]==isin and x["side"]=="borrow_cash"
                       and x["funding_kind"]=="repo" and x["tenor_days"]==(b-a).days])
        cost = carry(bond,a,b,cash["dirty_price_per_100"],100000000,
                     funding["rate_pct"],funding["haircut_fraction"],capital,reinvest,None)
        legs.append(dict(isin=isin,weight=r["weight"],forward_yield_pct=yield_from_dirty(
            bond,b,cost["forward"]),carry_krw=cost["carry_krw"],quote_kind=cash["quote_kind"]))
    y = sum(x["weight"]*x["forward_yield_pct"] for x in legs)
    price = standard_price({"3F":"3y","10F":"10y"}[ref["product"]],y)
    return dict(status="PROXY_ONLY",legs=legs,flow=flows or None,asof=when,contract=contract,
                fair_pt=price,market_minus_proxy_ticks=(futures["close_pt"]-price)/.01,
                official_settlement=False,live_order=False)


def intraday_report(rows):
    out = {}
    for h in (5,30,60):
        result = markouts(rows,h)
        if result["holdout"]:
            for part in ("train","holdout"):
                means = [np.mean(result["changes_pt"][d]) for d in result[part]]
                result[part+"_stats"] = dict(days=len(means),mean_change_pt=float(np.mean(means)),
                                             rms_pt=float(np.sqrt(np.mean(np.square(means)))))
        out[h] = result
    return out
