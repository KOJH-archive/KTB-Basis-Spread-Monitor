import argparse
import json
from pathlib import Path
from contextlib import closing
from lab.bars import bars
from lab.store import database, ingest, templates
from lab.daily import walk
from lab.demo import demo

parser = argparse.ArgumentParser()
parser.add_argument("command",choices=["fetch","minutes","history","preview","scenario","watch","templates","import","daily","bars","demo","sync",
                                      "audit","roll","evaluate","markouts","holding","risk","basis","kit","calendar","observe","slice"])
parser.add_argument("path",type=Path)
parser.add_argument("--store",type=Path,default=Path("data/local"))
parser.add_argument("--kind")
parser.add_argument("--config",type=Path)
parser.add_argument("--env-file",type=Path)
parser.add_argument("--availability",type=Path)
parser.add_argument("--source")
parser.add_argument("--start")
parser.add_argument("--end")
parser.add_argument("--cutoff")
parser.add_argument("--date")
parser.add_argument("--mapping",type=Path)
parser.add_argument("--fee",type=float,help="Scenario KRW per contract per side")
parser.add_argument("--strategy",choices=["target","minimum_variance","kalman"],default="target")
parser.add_argument("--holdout")
parser.add_argument("--participant")
parser.add_argument("--report",type=Path)
parser.add_argument("--journal",type=Path)
parser.add_argument("--interval",type=int,default=3)
parser.add_argument("--cycles",type=int)
parser.add_argument("--approval")
parser.add_argument("--limits",type=Path)
parser.add_argument("--rule",choices=["volume","oi","expiry"],default="expiry")
parser.add_argument("--lead",type=int,default=3)
args = parser.parse_args()
p = args.path
if args.command=="fetch":
    from lab.sources import fetch,load_keys
    if args.env_file:
        load_keys(args.env_file)
    info = fetch(args.kind,p,args.start,args.end,args.config,args.availability,args.source)
    print(info["status"],p/"manifest.json")
elif args.command=="history":
    from lab.monitor import history
    history(args.store,p,args.interval,1 if args.cycles is None else args.cycles)
    print(args.store/"snapshot.html")
elif args.command=="preview":
    from lab.monitor import preview
    print((p/"monitor.html").resolve(),flush=True)
    try:
        preview(p,args.interval,args.cycles)
    except KeyboardInterrupt:
        pass
elif args.command=="scenario":
    from lab.scenario import scenario
    scenario(p)
    print("SYNTHETIC NOT_BACKTESTED",p/"comparison.xlsx")
elif args.command=="kit":
    from lab.intake import kit
    kit(p)
elif args.command=="calendar":
    from lab.intake import calendar_csv
    rows = calendar_csv(p)
    dest = p.with_suffix(".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(rows,f,indent=2)
    print(dest)
elif args.command=="templates":
    p.mkdir(parents=True,exist_ok=False)
    templates(p)
elif args.command=="demo":
    print("SYNTHETIC NOT_BACKTESTED LIVE_UNVERIFIED",demo(p))
elif args.command=="bars":
    if not args.cutoff:
        parser.error("--cutoff required")
    with p.open(encoding="utf-8-sig") as f:
        for bar in bars(f,args.cutoff):
            print(json.dumps(bar))
else:
    with closing(database(args.store)) as db:
        if args.command=="watch":
            from lab.monitor import watch
            if not args.report or not args.journal:
                parser.error("--report and --journal required")
            output = args.store/"monitor.html"
            print(output.resolve(),flush=True)
            try:
                watch(db,args.journal,p,args.report,output,args.interval,args.cycles)
            except KeyboardInterrupt:
                pass
            raise SystemExit(0)
        if args.command=="minutes":
            from lab.minutes import import_minutes
            from datetime import datetime, timezone
            if not args.config:
                parser.error("--config calendar.json required")
            result = import_minutes(db,p,json.loads(args.config.read_text("utf-8-sig")),
                                    args.cutoff or datetime.now(timezone.utc))
            dest = args.store/("minutes-"+result["sha256"]+".json")
        elif args.command=="sync":
            from lab.journal import sync,summarize
            from datetime import datetime,timezone,date
            if not args.date:
                parser.error("--date required (KST YYYY-MM-DD)")
            d = date.fromisoformat(args.date).isoformat()
            print("inserted",sync(db,p))
            result = summarize(db,d,args.cutoff or datetime.now(timezone.utc))
            dest = args.store/(d+"-"+result["sha256"][:16]+".bars.json")
        elif args.command=="import":
            mapping = json.loads(args.mapping.read_text("utf-8-sig")) if args.mapping else None
            result = ingest(db,p,args.kind,mapping)
            dest = args.store/(result["sha256"]+".audit.json")
            print(json.dumps(result))
        else:
            from lab.quality import audit,resolve_roll
            from lab.evaluate import evaluate
            from lab.portfolio import holding,exposure
            from lab.research import intraday_report,relative_value
            from lab.desk import review
            from lab.daily import digest
            data = json.loads(p.read_text("utf-8-sig"))
            if args.command=="slice":
                from lab.partial import allocate
                if not args.approval or not args.report:
                    parser.error("--approval and --report required")
                report = json.loads(args.report.read_text())
                policy = json.loads(args.report.with_name("synthetic_policy.json").read_text())
                if report.get("source")!="SYNTHETIC" or not policy.get("verified"):
                    raise ValueError("synthetic only")
                limits = json.loads(args.limits.read_text("utf-8-sig")) if args.limits else None
                result = allocate(db,report["ticket"],args.approval,report["model"],data["books"],data["now"],policy,limits)
            elif args.command=="observe":
                from lab.bridge import observe
                if not args.report or not args.cutoff:
                    parser.error("--report and --cutoff required")
                result = observe(db,data,json.loads(args.report.read_text()),args.cutoff)
                print(json.dumps(result))
            elif args.command=="audit":
                result = audit(db,data)
            elif args.command=="roll":
                result = resolve_roll(db,data,args.rule,args.lead)
            elif args.command=="evaluate":
                if not args.holdout:
                    parser.error("--holdout required")
                from lab.evaluate import comparison
                result = evaluate(db,data,args.fee,args.holdout,args.store/"registry",args.participant)
                comparison(result,args.store/("comparison-"+digest(result)+".xlsx"))
            elif args.command=="markouts":
                result = intraday_report(data)
            elif args.command=="basis":
                result = relative_value(db,**data)
            elif args.command=="risk":
                result = exposure(**data)
            elif args.command=="holding":
                result = holding(**data)
            else:
                quality = audit(db,data[:-1] if args.fee is None else data)
                if (quality["quarantine"] or quality["missing_tenors"] or
                    ("SYNTHETIC" in quality["sources"] and len(quality["sources"])>1)):
                    raise ValueError("review audit first")
                result = walk(db,data,args.fee,strategy=args.strategy)
                review(result,quality,args.store/(digest(result)+".xlsx"))
            dest = args.store/(args.command+"-"+digest(result)+".json")
        temp = dest.with_suffix(".tmp")
        temp.write_text(json.dumps(result,indent=2,allow_nan=False))
        temp.replace(dest)
        print(dest)
