"""Attach persisted monitor observations to a frozen daily model. Observation only."""
import csv
from lab.engine.basis_engine import dt,n
from lab.daily import digest
from lab.quality import session_at
from lab.journal import HEADER


def observe(db,calendar,report,now):
    if report["calendar_hash"]!=digest(calendar) or report["live_order"] is not False:
        raise ValueError("calendar or mode mismatch")
    date,session,version = session_at(calendar,now)
    idx = [r["date"] for r in calendar].index(date)
    if not idx:
        raise ValueError("no previous decision")
    d = calendar[idx-1]["date"]
    models = [m for m in report["models"] if m["asof"]==d]
    if len(models)!=1 or dt(d+"T18:00+09:00")>=dt(now):
        raise ValueError("missing or expired model")
    m = models[0]
    if m["model_id"]!=digest({k:v for k,v in m.items() if k!="model_id"}):
        raise ValueError("model integrity")
    row = db.execute("SELECT raw FROM cycles WHERE observed<=? ORDER BY observed DESC,id DESC LIMIT 1",
                     (dt(now).isoformat(),)).fetchone()
    out = dict(date=date,session=session,mapping_version=version,model=m["model_id"],
               intent=m["direction"],trained=m["trained_through"],mode="OBSERVE",live_order=False,
               execution="BLOCKED",reason="NO_OBSERVATION")
    if not row:
        return out
    r = next(csv.DictReader([HEADER,row[0].decode("utf-8")]))
    age = (dt(now)-dt(r["observed_at_utc"])).total_seconds()
    out.update(cycle=r["observation_id"],observed_age=age)
    if age>3 or r["quality"]!="VALID" or session_at(calendar,r["observed_at_utc"])!=(date,session,version):
        return dict(out,reason="STALE_OR_INVALID")
    mapping = calendar[idx]
    if (not mapping.get("codes") or r["contract"]!=mapping["codes"][0] or
            dt(mapping["known_at"])>dt(now)):
        return dict(out,reason="MISMATCH")
    return dict(out,reason="SOURCE_TIME_AND_FIRM_BOOK_UNAVAILABLE",
                market_pt=n(r["market_price"],.01),rp_fair_pt=n(r["rp_fair"],.01),
                residual_ticks=n(r["residual_ticks"]),source_event_at=None)


def reconcile(db,ticket,model,now,max_seconds,max_dv01):
    """Replay persisted leg events, including cancel races and interrupted simulations."""
    if ticket["model_id"]!=model["model_id"] or ticket["live_order"] is not False:
        raise ValueError("ticket mismatch")
    net = 0
    legs = []
    first = None
    for leg,d in zip(ticket["legs"],model["dv01"],strict=True):
        oid = ticket["version"]+leg["code"]
        rows = db.execute("SELECT action,stamp,lots,price FROM events WHERE oid=? AND stamp<=? ORDER BY rowid",
                          (oid,dt(now).isoformat())).fetchall()
        qty = sum(x[2] for x in rows)
        if qty>abs(leg["qty"]) or any(r[0] not in ("NEW","ACK","FILL","CANCEL_REQUEST","CANCELLED") for r in rows):
            raise ValueError("invalid ledger")
        for action,t,_,_ in rows:
            if action=="FILL":
                first = min(first or dt(t),dt(t))
        sign = 1 if leg["qty"]>0 else -1
        net += d*sign*qty
        state = rows[-1][0] if rows else "UNKNOWN"
        if qty==abs(leg["qty"]):
            state = "FILLED"
        elif state=="FILL":
            state = "PARTIAL"
        legs.append(dict(code=leg["code"],state=state,filled=sign*qty,
                         remaining=leg["qty"]-sign*qty,fees=leg["fee"]*qty/abs(leg["qty"])))
    complete = all(x["state"]=="FILLED" for x in legs)
    seconds = (dt(now)-first).total_seconds() if first and not complete else 0
    halt = (any(x["state"]=="UNKNOWN" for x in legs) or abs(net)>n(max_dv01,0)
            or seconds>n(max_seconds,0))
    return dict(status="HALT" if halt else "FILLED" if complete else "REVIEW",
                net_dv01=net,unhedged_seconds=seconds,legs=legs,live_order=False)
