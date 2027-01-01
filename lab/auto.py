"""Windows one-click daily research. No synthetic observations in a configured run."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta
import hashlib
from html import escape
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from lab.engine.basis_engine import KST
from lab.monitor import history
from lab.sources import FSC, fetch, load_keys

KEYS = ("ECOS_API_KEY", "FRED_API_KEY", "FSC_API_KEY")
LABELS = {"ecos":"국고채 · 금리 · 환율", "indices":"KOSPI · KOSDAQ", "treasury":"미국 국채",
          "fred":"미국 금리 · 환율", "fsc-loan":"채권 대차", "fsc-issue":"채권 발행", "fsc-pay":"원리금 지급"}


def discover(root):
    return next((folder/name for folder in (root, root.parent) for name in (".env", ".env.txt")
                 if (folder/name).is_file()), None)


@contextmanager
def credentials(path):
    previous = {k:os.environ.get(k) for k in KEYS}
    try:
        if path:
            load_keys(path, KEYS)
        yield
    finally:
        # File credentials must not be inherited by a browser or demo subprocess.
        for k, v in previous.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def checksums(folder):
    return {f.name:hashlib.sha256(f.read_bytes()).hexdigest()
            for f in folder.iterdir() if f.is_file() and f.name != "complete.json"}


def collect(base, kind, start, end, refresh):
    # Only reuse intact, complete batches with exactly the requested range.
    prefix = f"{kind}-{start}-{end}-"
    if not refresh:
        for folder in sorted(base.glob(prefix+"*"), reverse=True):
            try:
                expected = json.loads((folder/"complete.json").read_text("utf8"))
                if not expected or checksums(folder) != expected:
                    continue
                info = json.loads((folder/"manifest.json").read_text("utf8"))
                if info["source"] == kind and info["status"] != "INCOMPLETE":
                    return folder, info, "cached"
            except (OSError, ValueError, KeyError, TypeError):
                continue
    folder = base/(prefix+datetime.now(KST).strftime("%H%M%S%f-")+uuid4().hex[:6])
    info = fetch(kind, folder, start, end)
    if kind == "ecos" and info["common_days"] < 253:
        raise ValueError("insufficient ECOS coverage")
    (folder/"complete.json").write_text(json.dumps(checksums(folder)), "utf8")
    return folder, info, "downloaded"


def failure(exc):
    # Never forward provider responses, URLs or arbitrary exception text.
    if isinstance(exc, OSError):
        return "local file error"
    if str(exc).startswith("HTTP ") and str(exc)[5:8].isdigit():
        return "HTTP "+str(exc)[5:8]
    if str(exc).startswith("network failure:"):
        return "network unavailable"
    return "check API access and response format"


def run(root, end, refresh=False):
    base = root/"data"/"auto"
    batches = base/"batches"
    runs = base/("run-"+datetime.now(KST).strftime("%Y%m%d-%H%M%S-")+uuid4().hex[:6])
    runs.mkdir(parents=True)
    report = dict(request_end=str(end), sources={}, live_order=False)
    jobs = [("ecos","2012-01-01",KEYS[0]), ("indices","2012-01-01",KEYS[0]),
            ("treasury","2017-01-01",None), ("fred","2012-01-01",KEYS[1])]
    jobs.extend((k,str(end-timedelta(days=6)),KEYS[2]) for k in FSC)
    for kind, start, key in jobs:
        item = report["sources"][kind] = {"start":start}
        print(f"[{kind}] {start} .. {end}", flush=True)
        if key and not os.environ.get(key,"").strip():
            item.update(status="skipped", detail="missing "+key)
        else:
            try:
                folder, info, status = collect(batches, kind, start, str(end), refresh)
                item.update(status=status, batch=folder.name, rows=info.get("observations", info.get("rows")),
                            last=info.get("last"), review=info["status"])
                if kind == "ecos":
                    state = history(runs, folder/"history.csv")
                    report.update(asof=state["asof"], common_days=info["common_days"])
            except (ValueError, OSError, KeyError, TypeError, IndexError, ArithmeticError) as exc:
                item.update(status="failed", detail=failure(exc))
        print("  "+item["status"]+" "+item.get("detail",""), flush=True)
        (runs/"report.json").write_text(json.dumps(report,indent=2),"utf8")
        if kind == "ecos" and "asof" not in report:
            print("ECOS daily history required. Check ECOS_API_KEY, network and coverage.",file=sys.stderr)
            return None

    page = runs/"snapshot.html"
    labels = {"cached":"저장본", "downloaded":"수집 완료", "skipped":"키 없음", "failed":"조회 실패"}
    lines = []
    for kind,item in report["sources"].items():
        detail = item.get("detail")
        if not detail:
            detail = f'{item["rows"]:,}건' + (" · "+item["last"] if item["last"] else "")
        lines.append(f'<div><span>{LABELS[kind]}</span><b>{labels[item["status"]]} · {escape(detail)}</b></div>')
    section = (f'<article><h2>자료 수집 · {end}까지 요청 · 국고채 4개 만기 공통 {report["common_days"]:,}일</h2>'
               + "".join(lines) + '</article>')
    html = page.read_text("utf8").replace("일별 자료 재생","ECOS 일별 분석").replace(
        "history.csv","한국은행 ECOS").replace("</main>","</main>"+section)
    page.write_text(html,"utf8")
    return page


def main(argv=None, root=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file",type=Path)
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--refresh",action="store_true")
    parser.add_argument("--require-data",action="store_true")
    args = parser.parse_args(argv)
    root = root or Path.cwd()
    path = args.env_file or discover(root)
    if not path and not args.require_data and not os.environ.get(KEYS[0]):
        from lab.launch import main as demo
        print("No local .env or .env.txt. Starting synthetic preview.")
        demo()
        return 0
    try:
        with credentials(path):
            page = run(root,datetime.now(KST).date()-timedelta(days=1),args.refresh)
    except (OSError, UnicodeError, ValueError):
        print("Check the UTF-8 env file and local folder permissions.",file=sys.stderr)
        return 1
    if not page:
        return 1
    print("Daily reference only. Open "+str(page),flush=True)
    if not args.no_browser:
        try:
            os.startfile(str(page))
        except OSError:
            print("Could not open the default browser. Open snapshot.html manually.",file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
