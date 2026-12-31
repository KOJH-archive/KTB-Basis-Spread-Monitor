import csv
import hashlib
import io
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import openpyxl
from lab.engine.basis_engine import day, dt, n

SCHEMA = json.loads(Path(__file__).with_name("schema.json").read_text("utf-8-sig"))
KEYS = dict(zip(SCHEMA, ("trade_date tenor_years", "trade_date session product contract_code",
    "product contract_code effective_from", "isin effective_from", "trade_date isin",
    "tenor_years effective_from", "trade_date session product contract_code scope participant",
    "trade_date funding_kind collateral_id tenor_days side", "contract_code isin effective_from",
    "series_id observation_date"), strict=True))


def templates(folder):
    folder.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, columns in SCHEMA.items():
        sheet = wb.create_sheet(name)
        sheet.append(columns)
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            sheet.column_dimensions[cell.column_letter].width = max(19, len(cell.value)+3)
        (folder / (name+".csv")).write_text(",".join(columns)+"\n", "utf-8-sig")
    wb.save(folder / "daily.xlsx")


def validate(name, r):
    if not all(r.values()):
        raise ValueError("missing_field")
    known = dt(r.get("known_at") or r["published_at"]).isoformat()
    for k, v in r.items():
        if k.endswith("_date") or k in ("effective_from","effective_to","maturity"):
            day(v)
        elif k.endswith(("_pct","_pt","_contracts","_krw","_per_100")) or k in (
                "tenor_years","frequency","tenor_days","value","haircut_fraction","weight"):
            x = n(v)
            if k.endswith("_contracts") and (not x.is_integer() or (k!="net_contracts" and x<0)):
                raise ValueError("contracts")
            if (k.endswith(("_pt","_krw")) or k in ("tenor_years","frequency","tenor_days")) and x<=0:
                raise ValueError("nonpositive")
            if k in ("haircut_fraction","weight") and not 0<=x<=1:
                raise ValueError("fraction")
            r[k] = x
    if "effective_from" in r and r["effective_from"]>r["effective_to"]:
        raise ValueError("interval")
    if name=="futures_daily":
        if not all(r["low_pt"]<=r[k]<=r["high_pt"] for k in ("open_pt","close_pt")):
            raise ValueError("OHLC")
    if name=="cash_daily" and abs(r["clean_price_per_100"]+r["ai_per_100"]-r["dirty_price_per_100"])>1e-6:
        raise ValueError("dirty")
    if name=="cash_master" and r["issue_date"]>=r["maturity"]:
        raise ValueError("maturity")
    if name=="futures_master" and not r["first_trade_date"]<=r["last_trade_date"]<=r["settlement_date"]:
        raise ValueError("expiry")
    if name=="investor_daily" and r["buy_contracts"]-r["sell_contracts"]!=r["net_contracts"]:
        raise ValueError("net")
    key = [r[k] for k in KEYS[name].split()]+[r["source"],r.get("vintage_id",known)]
    return json.dumps(key), known


def database(folder):
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder/"lab.sqlite")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS raw(hash PRIMARY KEY, bytes BLOB);
    CREATE TABLE IF NOT EXISTS facts(kind,k,known,payload,hash,line,PRIMARY KEY(kind,k));
    CREATE INDEX IF NOT EXISTS facts_day ON facts(kind,json_extract(payload,'$.trade_date'),known);
    CREATE TABLE IF NOT EXISTS quarantine(hash,kind,line,reason,PRIMARY KEY(hash,kind,line));
    """)
    return db


def ingest(db, path, kind=None, mapping=None):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    wb = None
    if path.suffix.lower()==".xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(raw),read_only=True)
        tables = [(s.title,s.values) for s in wb]
    else:
        tables = [(kind or path.stem,csv.reader(io.StringIO(raw.decode("utf-8-sig"))))]
    report = dict(sha256=digest, inserted=0, duplicate=0, rejected=0, errors=[])
    with db:
        db.execute("INSERT OR IGNORE INTO raw VALUES(?,?)",(digest,raw))
        for name, rows in tables:
            headers = [(mapping or {}).get(x,x) for x in next(rows,())]
            if name not in SCHEMA or sorted(headers)!=sorted(SCHEMA[name]):
                raise ValueError("schema: "+name)
            for line, values in enumerate(rows,2):
                if all(x is None for x in values):
                    continue
                try:
                    r = dict(zip(headers, (x.date().isoformat() if isinstance(x,datetime)
                        else "" if x is None else str(x).strip() for x in values),strict=True))
                    key, known = validate(name,r)
                    body = json.dumps(r,sort_keys=True)
                    old = db.execute("SELECT payload FROM facts WHERE kind=? AND k=?",(name,key)).fetchone()
                    if old and old[0]!=body:
                        raise ValueError("conflict")
                    db.execute("INSERT OR IGNORE INTO facts VALUES(?,?,?,?,?,?)",
                               (name,key,known,body,digest,line))
                    report["duplicate" if old else "inserted"] += 1
                except (TypeError,ValueError,OverflowError) as exc:
                    reason = str(exc).split(":")[0][:48]
                    db.execute("INSERT OR IGNORE INTO quarantine VALUES(?,?,?,?)",(digest,name,line,reason))
                    report["rejected"] += 1
                    if len(report["errors"])<30:
                        report["errors"].append([name,line,reason])
    if wb:
        wb.close()
    return report


def asof(db, kind, when, trade_date=None):
    found = {}
    sql = "SELECT payload,known FROM facts WHERE kind=? AND known<=?"
    params = [kind,dt(when).isoformat()]
    if trade_date:
        sql += " AND json_extract(payload,'$.trade_date')=?"
        params.append(trade_date)
    for body, known in db.execute(sql+" ORDER BY known",params):
        r = json.loads(body)
        key = tuple(r[k] for k in KEYS[kind].split())
        if key in found and found[key][0]==known:
            raise ValueError("ambiguous vintage/source")
        found[key] = known,r
    return [r for _,r in found.values()]


def master(db, kind, when, trading_date, **ids):
    matches = [r for r in asof(db,kind,when) if r["effective_from"]<=trading_date<=r["effective_to"]
               and all(r[k]==v for k,v in ids.items())]
    if len(matches)!=1:
        raise ValueError("BLOCKED: reference")
    return matches[0]
