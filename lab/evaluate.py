"""Fixed configurations, chronological reporting and reproducible uncertainty scenarios."""
from collections import defaultdict
import json
import numpy as np
from lab.daily import walk,metrics,digest
from lab.quality import audit


def score(rows):
    stats = metrics(rows)
    if not stats:
        raise ValueError("empty split")
    by_date = defaultdict(float)
    for e in rows:
        by_date[e["date"]] += e["vm"]-e["fee"]
    pnl = np.array(list(by_date.values()))
    rng = np.random.default_rng(1)
    starts = rng.integers(0,len(pnl),size=(500,(len(pnl)+4)//5))
    indices = (starts[:,:,None]+np.arange(5))%len(pnl)
    sims = pnl[indices.reshape(500,-1)[:,:len(pnl)]].sum(axis=1)
    return dict(stats,block5_interval=np.quantile(sims,[.025,.975]).tolist(),
                tail5_mean=float(np.sort(pnl)[:max(1,int(np.ceil(len(pnl)*.05)))].mean()),
                from_date=min(by_date),through=max(by_date))


def evaluate(db,calendar,fee,holdout,folder,participant=None):
    if fee is None:
        raise ValueError("missing costs")
    dates = [x["date"] for x in calendar]
    split = dates.index(holdout)
    if split<315 or len(dates)-split<60:
        raise ValueError("INSUFFICIENT: 60 validation + purge + 60 holdout")
    quality = audit(db,calendar)
    if quality["daily"]!="PROXY_ONLY" or quality["missing_contract_days"] or len(quality["sources"])!=1 and "SYNTHETIC" in quality["sources"]:
        raise ValueError("review input audit")
    summary = dict(holdout=holdout,purged=dates[split-1],audit=quality,
                   evidence="NOT_BACKTESTED",live_order=False,strategies={})
    variants = ["target","minimum_variance","kalman","regime"]
    if participant:
        variants += ["flow","flow_filter","combined"]
    summary.update(participant=participant,blocked={},flow_status="NOT_REQUESTED")
    for strategy in variants:
        result = walk(db,calendar,fee,strategy=strategy,participant=participant)
        rows = result["ledger"]
        if strategy in ("flow","flow_filter","combined"):
            usable = [m["flow_input"]["status"]=="AVAILABLE" for m in result["models"]]
            summary["flow_days"] = dict(available=sum(usable),total=len(usable))
            if not any(usable[:split-254]) or not any(usable[split-253:]):
                summary["blocked"][strategy] = "INSUFFICIENT_FLOW"
                summary["flow_status"] = "BLOCKED"
                continue
            summary["flow_status"] = "AVAILABLE" if all(usable) else "PARTIAL_COVERAGE"
        key = digest(result)
        folder.mkdir(parents=True,exist_ok=True)
        artifact = folder/(key+".json")
        if not artifact.exists():
            temp = artifact.with_suffix(".tmp")
            temp.write_text(json.dumps(result,allow_nan=False))
            temp.replace(artifact)
        if digest(json.loads(artifact.read_text()))!=key:
            raise ValueError("registry mismatch")
        book = dict(artifact=key,by_regime={})
        for name,part in (("validation",[e for e in rows if e["date"]<dates[split-1]]),
                          ("holdout",[e for e in rows if e["date"]>=holdout])):
            book[name] = score(part)
            book["by_regime"][name] = {label:metrics([e for e in part if e["regime"]==label])
                                       for label in ("low","normal","high")}
            book[name]["vs_target"] = book[name]["net"]-summary["strategies"].get("target",book)[name]["net"]
        summary["strategies"][strategy] = book
    return summary


def comparison(summary,path):
    from lab.desk import workbook
    tables = {}
    for split in ("validation","holdout"):
        tables[split] = [dict(strategy=name,**book[split]) for name,book in summary["strategies"].items()]
        tables[split+"_regimes"] = [dict(strategy=name,regime=label,**(stats or {"days":0}))
            for name,book in summary["strategies"].items() for label,stats in book["by_regime"][split].items()]
    tables["coverage"] = [dict(sources=summary["audit"]["sources"],participant=summary["participant"],status=summary["flow_status"],
                               blocked=summary["blocked"],**summary.get("flow_days",{}))]
    workbook(tables,path,"SYNTHETIC" if "SYNTHETIC" in summary["audit"]["sources"] else "OBSERVE")
