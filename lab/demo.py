"""Isolated deterministic fixtures. Books are two test events, never historical bars."""
import json
from datetime import date,timedelta
from contextlib import closing
import numpy as np
import openpyxl
from lab.store import templates, database, ingest
from lab.daily import walk, digest
from lab.paper import plan, simulate


def fixture(folder,count=316):
    templates(folder)
    rng = np.random.default_rng(22)
    days = []
    d = date(2024,1,1)
    while len(days)<count:
        if d.weekday()<5:
            days.append(d.isoformat())
        d += timedelta(days=1)
    spread = 0
    calendar = []
    with (folder/"futures_master.csv").open("a") as f:
        for t in (3,10):
            f.write(f"{t}F,S{t},2023-01-01,2026-06-01,2026-06-01,2026-06-02,100000000,.01,10000,fixture,2023-01-01,2026-06-02,2023-01-01T00:00Z,SYNTHETIC\n")
    with (folder/"yields_daily.csv").open("a") as y, (folder/"futures_daily.csv").open("a") as f:
        for i,d in enumerate(days):
            calendar.append(dict(date=d,codes=["S3","S10"],known_at="2023-12-01T00:00Z"))
            pub = d+"T17:00+09:00"
            spread = .8*spread+rng.normal(0,.02)
            rates = rng.normal(3,.03,4)
            rates[3] = rates[1]+.3+(1 if i==314 else spread)
            for tenor,rate in zip([2,3,5,10],rates):
                y.write(f"{d},{tenor},{rate},reference,SYNTHETIC,{pub},explicit,v1\n")
            for t in (3,10):
                price = 100+(i%10)*.01
                f.write(f"{d},DAY,{t}F,S{t},{price},101,99,100,100,50,20,{pub},SYNTHETIC,v1\n")
    (folder/"calendar.json").write_text(json.dumps(calendar))
    return calendar


def books(at):
    return [dict(code=c,firm=True,event=at,source="SYNTHETIC",
                 bids=[[100-i*.01,4] for i in range(5)],asks=[[100.01+i*.01,4] for i in range(5)])
            for c in ("S3","S10")]


def dashboard(report,path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title,data in (("Health",report["audit"]),("Daily",[report["model"]]),
                       ("Risk",[dict(gross=report["ticket"]["gross"],net=report["ticket"]["net"])]),
                       ("Paper",report["fills"]),("Research",report["comparison"])):
        sheet = wb.create_sheet(title)
        sheet.append(["SYNTHETIC","NOT_BACKTESTED","LIVE_UNVERIFIED"])
        sheet.append(list(data[0]))
        for row in data:
            sheet.append([json.dumps(v) if isinstance(v,(dict,list)) else v for v in row.values()])
        sheet.freeze_panes = "A3"
        for c in sheet[2]:
            sheet.column_dimensions[c.column_letter].width = 24
    wb.save(path)


def demo(folder):
    folder.mkdir(parents=True,exist_ok=False)
    calendar = fixture(folder)
    with closing(database(folder)) as db:
        audit = [ingest(db,folder/(name+".csv")) for name in ("yields_daily","futures_daily","futures_master")]
        result = walk(db,calendar,500)
        comparison = [dict(strategy=x["strategy"],**x["metrics"]) for x in
                      (result,walk(db,calendar,500,strategy="minimum_variance"))]
        (folder/"daily.json").write_text(json.dumps(result,allow_nan=False))
        model = json.loads((folder/"daily.json").read_text())["models"][-1]
        d = calendar[-1]["date"]
        config = dict(live_order=False,kill=False,mode="SYNTHETIC_PAPER",verified=True,
                      valid_until=d+"T15:00+09:00",codes=["S3","S10"],fee=500,
                      gross=500000,net=50000,lots=10,depth=.5,
                      session_open=d+"T09:00:00+09:00",loss_today=0,loss_limit=500000,
                      margin=[100000,200000],available=1000000,unhedged=150000,
                      edge=100000,reserve=10000,latency_ms=500,slippage_ticks=1,max_seconds=3)
        (folder/"synthetic_policy.json").write_text(json.dumps(config,indent=2))
        times = [d+f"T09:00:0{i}+09:00" for i in (0,1)]
        ticket,refresh = [plan(model,books(t),t,config) for t in times]
        fills = simulate(db,ticket,refresh)
        from lab.bridge import reconcile
        state = reconcile(db,ticket,model,times[1],2,config["net"])
        report = dict(source="SYNTHETIC",status="NOT_BACKTESTED",live="LIVE_UNVERIFIED",
                      dates=[calendar[0]["date"],d],audit=audit,model=model,ticket=ticket,
                      fills=fills,scenario_net=result["scenario_net"],daily_hash=digest(result),
                      comparison=comparison,reconciliation=state)
        (folder/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False))
        dashboard(report,folder/"review.xlsx")
        from lab.screen import render
        render(report,folder/"review.html")
        for second in (1,2):
            ts = d+f"T09:00:0{second}+09:00"
            levels = books(ts)
            if second==1:
                for level in levels[0]["bids"]:
                    level[1] = 2
            (folder/f"slice{second}.json").write_text(json.dumps(dict(now=ts,books=levels)))
        return digest(report)
