"""Create an offline handoff kit without touching the user's input workbook."""
import csv
import json
import openpyxl
from lab.store import templates
from lab.engine.basis_engine import day,dt


def kit(folder):
    folder.mkdir(parents=True,exist_ok=False)
    templates(folder)
    from lab.sources import MINUTE, RELEASE, write_csv
    write_csv(folder/"futures_1m.csv",MINUTE,[])
    write_csv(folder/"availability.csv",RELEASE,[])
    (folder/"kis.example.json").write_text(json.dumps(dict(ktb_verified=False,
        product="3F",market="",code="",date="YYYY-MM-DD",hour="HHMMSS",custtype=""),indent=2))
    fields = ["date","code_3F","code_10F","known_at","session","open","close","session_known_at","version"]
    (folder/"calendar.csv").write_text(",".join(fields)+"\n","utf-8-sig")
    (folder/"calendar.example.json").write_text(json.dumps([
        dict(date="2025-01-02",codes=["SYNTHETIC_3","SYNTHETIC_10"],known_at="2024-12-30T08:00+09:00",
             sessions=[dict(name="DAY",open="2025-01-02T09:00+09:00",close="2025-01-02T15:00+09:00",
                            known_at="2024-12-30T08:00+09:00",version="SYNTHETIC")])],indent=2))
    (folder/"mapping.example.json").write_text(json.dumps(dict(zip(
        ["거래일","만기년수","금리","종류","출처","공표시각","시점정책","버전"],
        ["trade_date","tenor_years","yield_pct","quote_kind","source","published_at","asof_policy","vintage_id"])),
        ensure_ascii=False,indent=2),"utf-8")
    config = dict(mode="OBSERVE",live_order=False,kill=True,verified=False)
    for key in ("fee","depth","loss_limit","gross","net","lots","margin","available","unhedged",
                "reserve","latency_ms","slippage_ticks","loss_today","edge","session_open","valid_until","codes"):
        config[key] = None
    (folder/"limits.example.json").write_text(json.dumps(config,indent=2))
    (folder/"rtd_registry.csv").write_text("field,sheet,cell,vendor_alias,unit,source_time,firm,verified\n"+
        "".join(k+",,,,,,,false\n" for k in ("actual_contract_3F","actual_contract_10F","book_3F","book_10F",
                "yield_2Y","cash_isin","cash_bid_ask","repo","borrow","exchange_status")),"utf-8-sig")
    wb = openpyxl.load_workbook(folder/"daily.xlsx")
    sheets = list(wb.sheetnames)
    for name in sheets:
        wb[name].auto_filter.ref=wb[name].dimensions
    wb.save(folder/"daily.xlsx")
    wb.close()


def calendar_csv(path):
    dates = {}
    with path.open(encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream):
            d = day(row["date"]).isoformat()
            obj = dict(date=d)
            if any(row.get(k) for k in ("code_3F","code_10F","known_at")):
                codes = [row["code_3F"],row["code_10F"]]
                if not all(codes) or len(set(codes))!=2:
                    raise ValueError("codes")
                obj.update(codes=codes,known_at=dt(row["known_at"]).isoformat())
            prior = dates.setdefault(d,dict(obj,sessions=[]))
            if {k:v for k,v in prior.items() if k!="sessions"}!=obj:
                raise ValueError("inconsistent day")
            if row.get("session"):
                a,b = dt(row["open"]),dt(row["close"])
                if a>=b or not row["version"]:
                    raise ValueError("session")
                prior["sessions"].append(dict(name=row["session"],open=a.isoformat(),close=b.isoformat(),
                    known_at=dt(row["session_known_at"]).isoformat(),version=row["version"]))
    if not dates:
        raise ValueError("empty calendar")
    intervals = sorted((s["open"],s["close"]) for d in dates.values() for s in d["sessions"])
    if any(a[1]>b[0] for a,b in zip(intervals,intervals[1:])):
        raise ValueError("overlapping sessions")
    return [dates[d] for d in sorted(dates)]
