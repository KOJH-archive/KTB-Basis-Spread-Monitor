"""One synthetic portfolio per database, trading day and contract pair."""
import json
from lab.engine.basis_engine import dt, n, MULT, KST


def require(ok, label):
    if not ok:
        raise ValueError("HALT: "+label)


def reassess(db, approval, model, policy, books, legs, now, override=None):
    limits = dict(policy)
    if override is not None:
        allowed = {"loss_today","loss_limit","available","gross","net","lots","unhedged","kill","max_seconds"}
        require(isinstance(override,dict) and set(override)<=allowed,"unknown limits")
        require(override.get("kill",False) is False,"kill")
        for k,v in override.items():
            if k!="kill":
                limits[k]=(max if k=="loss_today" else min)(n(policy[k],0),n(v,0))
    codes = [x["code"] for x in legs]
    require(codes==policy["codes"],"contract mismatch")
    date = dt(now).astimezone(KST).date().isoformat()
    qty = [0,0]
    cash = fees = shortfall = 0.
    active = {}
    for token,payload in db.execute("SELECT approval,payload FROM slices ORDER BY rowid"):
        record = json.loads(payload)
        require(dt(record["stamp"])<=dt(now),"out of order")
        require(dt(record["stamp"]).astimezone(KST).date().isoformat()==date,"new session requires reconciled store")
        require([x["code"] for x in record["legs"]]==codes,"unmapped exposure")
        active[token] = record
        for i,x in enumerate(record["legs"]):
            qty[i] += x["delta"]
            cash -= (x["price"] or 0)*x["delta"]*MULT
            fees += x["fees"]
            shortfall += x["shortfall"]
    for token,r in active.items():
        if r["status"]=="PARTIAL":
            require(token==approval,"working order")
            if r["first_fill"]:
                require((dt(now)-dt(r["first_fill"])).total_seconds()<=limits["max_seconds"],"unhedged time")
    dv = model["dv01"]
    mids = [(b["bids"][0][0]+b["asks"][0][0])/2 for b in books]

    def check_position(position, net_limit):
        gross = sum(abs(x*d) for x,d in zip(position,dv,strict=True))
        net = sum(x*d for x,d in zip(position,dv,strict=True))
        margin = sum(abs(x)*m for x,m in zip(position,policy["margin"],strict=True))
        require(sum(map(abs,position))<=limits["lots"],"lots")
        require(gross<=limits["gross"],"gross DV01")
        require(abs(net)<=limits[net_limit],net_limit+" DV01")
        require(margin<=limits["available"],"margin")
        return dict(qty=position,gross=gross,net=net,margin=margin)

    def loss(position):
        pnl = cash+sum(q*p*MULT for q,p in zip(position,mids))-fees
        used = limits["loss_today"]+max(0,-pnl)
        require(used<limits["loss_limit"],"daily loss")
        return round(pnl,6),round(used,6)

    before = check_position(qty,"unhedged")
    loss(qty)
    after = [q+x["delta"] for q,x in zip(qty,legs)]
    reserved = [q+x["remaining"] for q,x in zip(after,legs)]
    for x in legs:
        cash -= (x["price"] or 0)*x["delta"]*MULT
        fees += x["fees"]
        shortfall += x["shortfall"]
    pnl,used = loss(after)
    current = check_position(after,"unhedged")
    target = check_position(reserved,"net")
    return dict(before=before,current=current,including_remaining=target,
                cumulative_fees=fees,cumulative_shortfall=round(shortfall,6),
                marked_pnl=pnl,loss_used=used,loss_remaining=limits["loss_limit"]-used,
                margin_remaining=limits["available"]-target["margin"])
