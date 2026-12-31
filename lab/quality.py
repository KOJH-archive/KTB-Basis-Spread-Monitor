"""Calendar and data availability checks. No inferred business dates."""
from lab.engine.basis_engine import dt,day
from lab.store import SCHEMA,asof
from lab.daily import panels


def session_at(calendar,stamp):
    t = dt(stamp)
    matches = []
    for row in calendar:
        day(row["date"])
        for s in row.get("sessions",[]):
            if dt(s["open"])<=t<dt(s["close"]) and dt(s["known_at"])<=t:
                matches.append((row["date"],s["name"],s["version"]))
    if len(matches)!=1:
        raise ValueError("CLOSED_OR_AMBIGUOUS")
    return matches[0]


def audit(db,calendar):
    dates = [r["date"] for r in calendar]
    if not dates or dates!=sorted(set(dates)) or any(day(d).isoformat()!=d for d in dates):
        raise ValueError("calendar")
    counts = dict(db.execute("SELECT kind,count(*) FROM facts GROUP BY kind"))
    sources = [x[0] for x in db.execute("SELECT DISTINCT json_extract(payload,'$.source') FROM facts")]
    quarantine = dict(db.execute("SELECT reason,count(*) FROM quarantine GROUP BY reason"))
    gaps = {}
    longest = run = 0
    missing_contracts = []
    for d,panel,row in zip(dates,panels(db,dates),calendar):
        if d not in panel:
            available = {r["tenor_years"] for r in asof(db,"yields_daily",d+"T18:00+09:00",d)}
            gaps[d] = sorted({2,3,5,10}-available)
            run = 0
        else:
            run += 1
            longest = max(run,longest)
        products = {(r["product"],r["contract_code"]) for r in
                    asof(db,"futures_daily",d+"T18:00+09:00",d) if r["session"]=="DAY"}
        codes = row.get("codes",[])
        if len(codes)!=2 or not set(zip(("3F","10F"),codes))<=products:
            missing_contracts.append(d)
    return dict(dates=[dates[0],dates[-1]],sessions=len(dates),sources=sorted(sources),
                rows=counts,quarantine=quarantine,missing_tables=sorted(set(SCHEMA)-counts.keys()),
                missing_tenors=gaps,missing_contract_days=missing_contracts,
                longest_complete_run=longest,complete_days=len(dates)-len(gaps),
                daily="REVIEW" if gaps or quarantine else "INSUFFICIENT" if longest<313 else "PROXY_ONLY",
                evidence="NOT_BACKTESTED",live="LIVE_UNVERIFIED")


def resolve_roll(db,calendar,rule="expiry",lead=3):
    """Select the next day pair using the preceding EOD vintage only."""
    if rule not in ("expiry","volume","oi") or type(lead)!=int or lead<0:
        raise ValueError("roll rule")
    dates = [r["date"] for r in calendar]
    if len(dates)<lead+2 or sorted(set(dates))!=dates:
        raise ValueError("calendar")
    out = [calendar[0].copy()]
    held = {}
    for i,d in enumerate(dates[1:len(dates)-lead],1):
        prior = dates[i-1]
        cutoff = prior+"T18:00+09:00"
        refs = asof(db,"futures_master",cutoff)
        quotes = {r["contract_code"]:r for r in asof(db,"futures_daily",cutoff,prior)
                  if r["session"]=="DAY"}
        codes = []
        for product in ("3F","10F"):
            valid = sorted((r["last_trade_date"],r["contract_code"]) for r in refs
                       if r["product"]==product and r["effective_from"]<=d<=r["effective_to"]
                       and r["first_trade_date"]<=d<=r["last_trade_date"]
                       and r["last_trade_date"]>=held.get(product,""))
            if not valid or len({x[0] for x in valid})!=len(valid):
                raise ValueError("ambiguous or missing master")
            expiry,code = valid[0]
            roll = expiry<=dates[i+lead]
            if rule!="expiry" and len(valid)>1 and not roll:
                field = rule+"_contracts"
                nxt = valid[1][1]
                if code not in quotes or nxt not in quotes:
                    raise ValueError("missing previous liquidity")
                roll = quotes[nxt][field]>quotes[code][field]
            if roll:
                if len(valid)<2:
                    raise ValueError("missing next contract")
                expiry,code = valid[1]
            held[product] = expiry
            codes.append(code)
        out.append(dict(calendar[i],codes=codes,known_at=cutoff,rule=rule))
    return out
