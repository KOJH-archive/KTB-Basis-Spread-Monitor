"""Trade bars from approved sources only. No book, queue, or tick reconstruction."""
import csv
import hashlib
import io
import json
from collections import defaultdict
from bisect import bisect_right
from datetime import timedelta

from lab.engine.basis_engine import day,dt,n
from lab.sources import MINUTE
from lab.store import master


def import_minutes(db,path,calendar,cutoff):
    sessions = {}
    for row in calendar:
        for s in row["sessions"]:
            key = day(row["date"]).isoformat(),s["name"]
            a,b = dt(s["open"]),dt(s["close"])
            if key in sessions or not s["version"] or a>=b or a.second or b.second or a.microsecond or b.microsecond:
                raise ValueError("invalid or duplicate session")
            sessions[key] = a,b,dt(s["known_at"])
    starts = sorted((a,b) for a,b,_ in sessions.values())
    if any(x[1]>y[0] for x,y in zip(starts,starts[1:])):
        raise ValueError("overlapping sessions")
    now = dt(cutoff)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS minute_files(hash PRIMARY KEY,raw BLOB);
    CREATE TABLE IF NOT EXISTS minute_bars(source,code,start,payload,hash,line,
        PRIMARY KEY(source,code,start));
    """)
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")),strict=True)
    if reader.fieldnames!=MINUTE:
        raise ValueError("use futures_1m.csv header")
    grouped = defaultdict(set)
    revisions = [dt(x[0]) for x in db.execute(
        "SELECT DISTINCT known FROM facts WHERE kind='futures_master' ORDER BY known")]
    refs = {}
    inserted = duplicate = 0
    with db:
        db.execute("INSERT OR IGNORE INTO minute_files VALUES(?,?)",(sha,raw))
        for line,r in enumerate(reader,2):
            if None in r or not all(v and v.strip() for v in r.values()):
                raise ValueError(f"line {line}: incomplete row")
            d,s,p,c = (r[k] for k in ("trade_date","session","product","contract_code"))
            start,end,known = (dt(r[k]) for k in ("bar_start","bar_end","available_at"))
            if ((d,s) not in sessions or p not in ("3F","10F") or r["price_kind"]!="trade"
                or start.second or start.microsecond or end-start!=timedelta(minutes=1)
                or not end<=known<=now):
                raise ValueError(f"line {line}: missing session or incomplete minute")
            a,b,calendar_known = sessions[d,s]
            if not a<=start<end<=b or calendar_known>start:
                raise ValueError(f"line {line}: outside known session")
            # Resolve the master at the bar start, including any intraday revisions.
            version = (d,p,c,bisect_right(revisions,start))
            if version not in refs:
                refs[version] = master(db,"futures_master",start,d,product=p,contract_code=c)
            ref = refs[version]
            if not ref["first_trade_date"]<=d<=ref["last_trade_date"]:
                raise ValueError(f"line {line}: inactive contract")
            tick = ref["tick_size_pt"]
            for k in ("open_pt","high_pt","low_pt","close_pt"):
                r[k] = n(r[k],.00001)
                if abs(r[k]/tick-round(r[k]/tick))>1e-6:
                    raise ValueError(f"line {line}: wrong tick")
            if not all(r["low_pt"]<=r[k]<=r["high_pt"] for k in ("open_pt","close_pt")):
                raise ValueError(f"line {line}: invalid OHLC")
            volume = n(r["volume_contracts"],1)
            if not volume.is_integer():
                raise ValueError(f"line {line}: invalid volume")
            r.update(volume_contracts=int(volume),bar_start=start.isoformat(),bar_end=end.isoformat(),
                     available_at=known.isoformat())
            k = r["source"],c,start.isoformat()
            payload = json.dumps(r,sort_keys=True)
            old = db.execute("SELECT payload FROM minute_bars WHERE source=? AND code=? AND start=?",k).fetchone()
            if old and old[0]!=payload:
                raise ValueError(f"line {line}: conflicting minute")
            if old:
                duplicate += 1
            else:
                db.execute("INSERT INTO minute_bars VALUES(?,?,?,?,?,?)",(*k,payload,sha,line))
                inserted += 1
            grouped[d,s,p,c,r["source"]].add(start)
        if not grouped:
            raise ValueError("empty minute file")
    stats = []
    for (d,s,p,c,source),stamps in sorted(grouped.items()):
        a,b,_ = sessions[d,s]
        expected = int((min(b,now)-a).total_seconds()//60)
        stats.append(dict(date=d,session=s,product=p,code=c,source=source,observed=len(stamps),
                          unobserved=expected-len(stamps),session_closed=b<=now))
    return dict(status="OBSERVE",sha256=sha,inserted=inserted,duplicate=duplicate,groups=stats,
                execution="BLOCKED_NO_BOOK",scope="input_file")
