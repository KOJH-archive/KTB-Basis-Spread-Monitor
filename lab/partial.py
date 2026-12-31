"""Atomic aggressive paper slices. A snapshot is consumed only once."""
import json
import math
from types import SimpleNamespace
from lab.engine.basis_engine import dt,n,MULT
from lab.engine.execution import fill_price
from lab.daily import digest
from lab.paper import check
from lab.limits import reassess


def allocate(db,ticket,approval,model,books,now,policy,limits=None):
    check(approval==digest(ticket) and ticket["live_order"] is False)
    check(ticket["mode"]=="SYNTHETIC_PAPER" and policy["live_order"] is False and policy["kill"] is False)
    check(ticket["policy"]==digest(policy) and ticket["model_id"]==model["model_id"])
    check(model["model_id"]==digest({k:v for k,v in model.items() if k!="model_id"}))
    elapsed = (dt(now)-dt(ticket["decision"])).total_seconds()
    check(elapsed*1000>=ticket["latency_ms"] and dt(now)<=dt(ticket["valid_until"]))
    check(len(books)==len(ticket["legs"])==2)
    check(abs((dt(books[0]["event"])-dt(books[1]["event"])).total_seconds())<=1)
    db.execute("CREATE TABLE IF NOT EXISTS slices(id PRIMARY KEY,approval,stamp,payload)")
    db.execute("CREATE TABLE IF NOT EXISTS consumed(code,stamp,version,PRIMARY KEY(code,stamp))")
    batch = digest([approval,books])
    with db:
        db.execute("BEGIN IMMEDIATE")
        replay = db.execute("SELECT payload FROM slices WHERE id=?",(batch,)).fetchone()
        if replay:
            return json.loads(replay[0])
        prev = db.execute("SELECT payload FROM slices WHERE approval=? ORDER BY rowid DESC LIMIT 1",
                          (approval,)).fetchone()
        prior = json.loads(prev[0]) if prev else None
        if prior:
            check(prior["status"]=="PARTIAL" and dt(now)>dt(prior["stamp"]))
            if prior["first_fill"] and (dt(now)-dt(prior["first_fill"])).total_seconds()>policy["max_seconds"]:
                raise ValueError("HALT: unhedged timeout")
        legs = []
        first = prior and prior["first_fill"]
        for i,(b,leg) in enumerate(zip(books,ticket["legs"])):
            check(b["code"]==leg["code"] and b["source"]=="SYNTHETIC" and b["firm"] is True)
            stamp = dt(b["event"])
            check(stamp>dt(prior["stamp"] if prior else ticket["decision"]))
            check(0<=(dt(now)-stamp).total_seconds()<=3)
            for key,sign in (("asks",1),("bids",-1)):
                levels = b[key]
                check(len(levels)==5)
                for j,(px,size) in enumerate(levels):
                    check(n(px,.01)>0 and abs(px*100-round(px*100))<1e-7)
                    check(type(size)==int and size>0 and (not j or sign*(px-levels[j-1][0])>0))
            check(b["bids"][0][0]<b["asks"][0][0])
            used = db.execute("SELECT 1 FROM consumed WHERE code=? AND stamp=?",(b["code"],stamp.isoformat())).fetchone()
            check(not used)
            db.execute("INSERT INTO consumed VALUES(?,?,?)",(b["code"],stamp.isoformat(),batch))
            filled = prior["legs"][i]["filled"] if prior else 0
            left = leg["qty"]-filled
            direction = 1 if left>0 else -1
            levels = b["asks" if left>0 else "bids"]
            cap = sum(math.floor(q*policy["depth"]) for px,q in levels
                      if direction*(px-leg["vwap"])<=ticket["slippage_ticks"]*.01+1e-9)
            take = direction*min(abs(left),cap)
            px = fill_price(SimpleNamespace(**b),take,policy["depth"]) if take else None
            if take and not first:
                first = now
            fees = abs(take)*policy["fee"]
            legs.append(dict(code=leg["code"],delta=take,filled=filled+take,remaining=left-take,
                             price=px,fees=fees,shortfall=fees+((px-leg["mid"])*take*MULT if take else 0)))
        net = sum(x["filled"]*d for x,d in zip(legs,model["dv01"],strict=True))
        check(abs(net)<=policy["unhedged"])
        status = "PARTIAL" if any(x["remaining"] for x in legs) else "FILLED"
        if status=="FILLED":
            check(abs(net)<=policy["net"])
        risk = reassess(db,approval,model,policy,books,legs,now,limits)
        result = dict(stamp=now,first_fill=first,status=status,legs=legs,net=net,live_order=False,risk=risk)
        db.execute("INSERT INTO slices VALUES(?,?,?,?)",(batch,approval,dt(now).isoformat(),json.dumps(result)))
        return result
