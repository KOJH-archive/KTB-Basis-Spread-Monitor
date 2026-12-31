import csv
from datetime import timedelta
from itertools import groupby
from lab.engine.basis_engine import dt, n, KST


def bars(stream, cutoff):
    """Rebuild one journal partition. Never infer exchange time or firm liquidity."""
    reader = csv.DictReader(stream)
    required = set("observation_id source_id session_id observed_at_utc contract quality market_price schema_version".split())
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError("schema")
    seen = {}
    events = []
    for row in reader:
        if row["schema_version"]!="1" or None in row or None in row.values():
            raise ValueError("schema")
        t = dt(row["observed_at_utc"])
        if t>dt(cutoff):
            continue
        cycle = row["observation_id"]
        if not cycle or seen.setdefault(cycle,row)!=row:
            raise ValueError("cycle conflict")
        if seen[cycle] is row:
            events.append((t,cycle,row))
    previous = None
    for minute, rows in groupby(sorted(events),lambda x:x[0].replace(second=0,microsecond=0)):
        rows = list(rows)
        ids = {(r["source_id"],r["session_id"],r["contract"]) for _,_,r in rows}
        valid = [(t,n(r["market_price"],.00001)) for t,_,r in rows if r["quality"]=="VALID"]
        complete = (minute+timedelta(minutes=1)<=dt(cutoff) and len(ids)==1 and
                    all(next(iter(ids))) and len(valid)==len(rows) and len({t.second for t,_ in valid})==60)
        prices = [p for _,p in valid]
        stamps = [minute]+[t for t,_ in valid]+[minute+timedelta(minutes=1)]
        flags = sorted({r["quality"] for _,_,r in rows if r["quality"]!="VALID"})
        if len(ids)!=1 or not all(next(iter(ids))):
            flags.append("IDENTITY")
        if len({t.second for t,_ in valid})!=60:
            flags.append("GAP")
        if stamps[-1]>dt(cutoff):
            flags.append("OPEN")
        yield dict(kst=minute.astimezone(KST).isoformat(),complete=complete,
                   bar_end=stamps[-1].isoformat(),available_at=dt(cutoff).isoformat(),
                   valid_samples=len(valid),largest_gap_s=max((b-a).total_seconds() for a,b in zip(stamps,stamps[1:])),
                   price_kind="sampled_market_price",reasons=flags,
                   gap_minutes=int((minute-previous).total_seconds()/60)-1 if previous else None,
                   cycles=len(rows),first_cycle=rows[0][1],last_cycle=rows[-1][1],
                   ohlc=[prices[0],max(prices),min(prices),prices[-1]] if complete else None,
                   source_event_at=None, status="LIVE_UNVERIFIED")
        previous = minute
