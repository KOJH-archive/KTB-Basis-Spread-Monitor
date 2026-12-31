"""Incremental import of already persisted C# v1 journal lines. No Excel access."""
import csv
import hashlib
import io
import json
from collections import Counter
from datetime import timedelta
from lab.engine.basis_engine import dt, KST
from lab.bars import bars

HEADER = ("schema_version,observed_at_utc,observed_at_kst,observation_id,session_id,source_id,"
          "contract,selected_model,alert_model,quality,reason,market_price,selected_fair,"
          "selected_basis_ticks,spot_equivalent,carry_ticks,rp_fair,residual_ticks,total_basis_ticks,"
          "repo_pct,contracts,direction,selected_pnl_won,residual_pnl_won")


def sync(db,path):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS cycles(id PRIMARY KEY, kst_day, observed, raw);
    CREATE INDEX IF NOT EXISTS cycle_day ON cycles(kst_day,observed);
    CREATE TABLE IF NOT EXISTS cursor_state(file PRIMARY KEY, offset, last_start, last_hash);
    """)
    key = hashlib.sha256(str(path.resolve()).encode()).hexdigest()
    added = 0
    with path.open("rb") as f, db:
        db.execute("BEGIN IMMEDIATE")
        if f.readline().decode("utf-8-sig").rstrip()!=HEADER:
            raise ValueError("unknown journal mapping")
        previous = db.execute("SELECT offset,last_start,last_hash FROM cursor_state WHERE file=?",(key,)).fetchone()
        if previous:
            offset,start,checksum = previous
            f.seek(start)
            if hashlib.sha256(f.read(offset-start)).hexdigest()!=checksum:
                raise ValueError("journal replaced or truncated")
        while True:
            start = f.tell()
            line = f.readline()
            if not line.endswith(b"\n"):
                break
            row = next(csv.DictReader([HEADER,line.decode("utf-8")],strict=True))
            t = dt(row["observed_at_utc"])
            if (None in row or None in row.values() or row["schema_version"]!="1"
                    or not row["observation_id"] or dt(row["observed_at_kst"])!=t):
                raise ValueError("invalid cycle")
            cycle = row["observation_id"]
            old = db.execute("SELECT raw FROM cycles WHERE id=?",(cycle,)).fetchone()
            if old and old[0]!=line:
                raise ValueError("cycle conflict")
            if not old:
                db.execute("INSERT INTO cycles VALUES(?,?,?,?)",
                           (cycle,t.astimezone(KST).date().isoformat(),t.isoformat(),line))
                added += 1
            db.execute("INSERT OR REPLACE INTO cursor_state VALUES(?,?,?,?)",
                       (key,f.tell(),start,hashlib.sha256(line).hexdigest()))
    return added


def summarize(db,date,cutoff):
    raw = [x[0] for x in db.execute("SELECT raw FROM cycles WHERE kst_day=? AND observed<=? ORDER BY observed,id",
                                    (date,dt(cutoff).isoformat()))]
    content = HEADER+"\n"+b"".join(raw).decode("utf-8")
    minutes = list(bars(io.StringIO(content),cutoff))
    health = Counter(r["quality"] for r in csv.DictReader(io.StringIO(content)))
    return dict(status="LIVE_UNVERIFIED",date=date,cycles=len(raw),quality=dict(health),
                sha256=hashlib.sha256(content.encode()).hexdigest(),source_age=None,
                missing_minutes=sum(m["gap_minutes"] or 0 for m in minutes),
                complete=sum(m["complete"] for m in minutes),minutes=minutes)
