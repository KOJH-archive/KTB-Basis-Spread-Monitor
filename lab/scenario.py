"""Reproducible synthetic daily comparison without historical intraday data."""
from contextlib import closing
import json
from lab.demo import fixture
from lab.evaluate import evaluate,comparison
from lab.store import database,ingest


def scenario(folder):
    folder.mkdir(parents=True,exist_ok=False)
    cal = fixture(folder,380)
    with (folder/"investor_daily.csv").open("a") as f:
        for i,row in enumerate(cal):
            d = row["date"]
            for t in (3,10):
                net = (1 if t==10 else -1)*(2 if (i//4)%2 else -2)
                f.write(f"{d},DAY,{t}F,S{t},contract,TEST,{5+net},5,{net},{d}T17:30+09:00,SYNTHETIC,v1\n")
    with closing(database(folder)) as db:
        for k in ("yields_daily","futures_daily","futures_master","investor_daily"):
            if ingest(db,folder/(k+".csv"))["rejected"]:
                raise ValueError("invalid fixture")
        summary = evaluate(db,cal,500,cal[320]["date"],folder/"registry","TEST")
    summary["source"] = "SYNTHETIC"
    comparison(summary,folder/"comparison.xlsx")
    (folder/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False))
    return summary
