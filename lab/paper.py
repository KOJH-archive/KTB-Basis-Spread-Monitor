"""Paper-only fixture broker. Legacy reference observations cannot become firm quotes."""
import json
import math
from types import SimpleNamespace
from lab.engine.basis_engine import dt, n, MULT
from lab.engine.execution import fill_price
from lab.daily import digest


def check(ok):
    if not ok:
        raise ValueError("BLOCKED")


def plan(model, books, now, config):
    try:
        return _plan(model, books, now, config)
    except (KeyError,TypeError,IndexError,OverflowError) as exc:
        raise ValueError("BLOCKED: missing or invalid inputs") from exc


def _plan(model, books, now, config):
    check(config.get("live_order") is False and config.get("kill") is False)
    check(config["mode"]=="SYNTHETIC_PAPER" and config["verified"] is True)
    check(model["model_id"]==digest({k:v for k,v in model.items() if k!="model_id"}))
    check(dt(model["asof"]+"T18:00+09:00")<dt(now)<=dt(config["valid_until"]))
    check(len(books)==len(config["codes"])==2 and len(set(config["codes"]))==2)
    check(abs((dt(books[0]["event"])-dt(books[1]["event"])).total_seconds())<=1)
    fee = n(config["fee"],0)
    risk = [q*d for q,d in zip(model["target"],model["dv01"],strict=True)]
    check(sum(map(abs,risk))<=n(config["gross"],0) and abs(sum(risk))<=n(config["net"],0))
    check(sum(map(abs,model["target"]))<=n(config["lots"],1))
    result = []
    for code,q,b in zip(config["codes"],model["target"],books,strict=True):
        check(type(q)==int and q and b["code"]==code and b["firm"] is True and b["source"]=="SYNTHETIC")
        check(0<=(dt(now)-dt(b["event"])).total_seconds()<=3)
        for side,sign in (("asks",1),("bids",-1)):
            levels = b[side]
            check(len(levels)==5)
            for i,(p,size) in enumerate(levels):
                check(type(size)==int and size>0 and abs(n(p,.01)*100-round(p*100))<1e-7)
                check(i==0 or sign*(p-levels[i-1][0])>0)
        bid,ask = b["bids"][0][0],b["asks"][0][0]
        check(bid<ask)
        price = fill_price(SimpleNamespace(**b),q,n(config["depth"],.01,1))
        check(price is not None)
        result.append(dict(code=code,qty=q,vwap=price,mid=(bid+ask)/2,fee=fee*abs(q)))
    check(dt(config["session_open"])<=dt(now) and n(config["loss_today"],0)<n(config["loss_limit"],0))
    margin = sum(abs(q)*n(m,0) for q,m in zip(model["target"],config["margin"],strict=True))
    check(margin<=n(config["available"],0))
    check(max(map(abs,risk))<=n(config["unhedged"],0))
    cost = sum(x["fee"]+abs(x["vwap"]-x["mid"])*abs(x["qty"])*MULT for x in result)
    check(n(config["edge"],0)>cost*2+n(config["reserve"],0))
    return dict(legs=result,live_order=False,decision=now,version=digest([model,books,now,config]),
                events=[b["event"] for b in books],model_id=model["model_id"],policy=digest(config),
                valid_until=config["valid_until"],margin=margin,estimated_cost=cost,
                latency_ms=n(config["latency_ms"],1),slippage_ticks=n(config["slippage_ticks"],0),
                gross=sum(map(abs,risk)),net=sum(risk),mode="SYNTHETIC_PAPER")


def event(db, order, eid, action, at, lots=0, price=None):
    db.execute("""CREATE TABLE IF NOT EXISTS events(
        id PRIMARY KEY, oid, action, stamp, lots, price)""")
    stamp = dt(at).isoformat()
    oid = order["version"]
    record = (eid,oid,action,stamp,lots,price)
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM events WHERE id=?",(eid,)).fetchone()
        if old:
            check(old==record)
            return
        history = db.execute("SELECT action,stamp,lots FROM events WHERE oid=? ORDER BY rowid",(oid,)).fetchall()
        state = history[-1][0] if history else None
        filled = sum(x[2] for x in history)
        check(order["live_order"] is False and order["mode"]=="SYNTHETIC_PAPER")
        check(not history or history[-1][1]<=stamp)
        check(type(lots)==int and filled<abs(order["qty"]))
        if action=="FILL":
            check(state in ("ACK","FILL","CANCEL_REQUEST") and dt(at)>dt(order["decision"]))
            check(0<lots<=abs(order["qty"])-filled and n(price,.01)>0)
        else:
            allowed = {"NEW":(None,), "ACK":("NEW",), "CANCEL_REQUEST":("ACK","FILL"),
                       "CANCELLED":("CANCEL_REQUEST","FILL")}
            check(state in allowed.get(action,()) and lots==0 and price is None)
            if action=="CANCELLED":
                check(any(x[0]=="CANCEL_REQUEST" for x in history))
        db.execute("INSERT INTO events VALUES(?,?,?,?,?,?)",record)


def simulate(db, ticket, refreshed):
    check(ticket["policy"]==refreshed["policy"] and ticket["model_id"]==refreshed["model_id"])
    check(dt(refreshed["decision"])<=dt(ticket["valid_until"]))
    check((dt(refreshed["decision"])-dt(ticket["decision"])).total_seconds()*1000>=ticket["latency_ms"])
    check(all(dt(t)>dt(ticket["decision"]) for t in refreshed["events"]))
    for a,b in zip(ticket["legs"],refreshed["legs"],strict=True):
        check((a["code"],a["qty"])==(b["code"],b["qty"]))
        check((b["vwap"]-a["vwap"])*math.copysign(1,a["qty"])<=ticket["slippage_ticks"]*.01+1e-9)
    db.execute("CREATE TABLE IF NOT EXISTS consumed(code, stamp, version, PRIMARY KEY(code,stamp))")
    with db:
        db.execute("BEGIN IMMEDIATE")
        for leg,t in zip(refreshed["legs"],refreshed["events"],strict=True):
            key = (leg["code"],dt(t).isoformat())
            old = db.execute("SELECT version FROM consumed WHERE code=? AND stamp=?",key).fetchone()
            version = digest([ticket,refreshed])
            check(not old or old[0]==version)
            db.execute("INSERT OR IGNORE INTO consumed VALUES(?,?,?)",(*key,version))
    out = []
    for leg,after in zip(ticket["legs"],refreshed["legs"],strict=True):
        check((leg["code"],leg["qty"])==(after["code"],after["qty"]))
        oid = ticket["version"]+leg["code"]
        order = dict(ticket,version=oid,qty=leg["qty"])
        for action in ("NEW","ACK"):
            event(db,order,oid+action,action,ticket["decision"])
        event(db,order,oid+"F","FILL",refreshed["decision"],abs(leg["qty"]),after["vwap"])
        out.append(dict(after,shortfall_krw=round((after["vwap"]-leg["mid"])*leg["qty"]*MULT+after["fee"],4)))
    return out
