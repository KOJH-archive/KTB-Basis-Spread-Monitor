"""Standalone observer. Poll only the journal; never open Excel or fit a model."""
from datetime import datetime, timezone
from html import escape
import json
import csv
import sqlite3
import time
from lab.engine.basis_engine import KST
from lab.bridge import observe
from lab.journal import sync


def snapshot(db, journal, calendar, report, now):
    source = journal / (now.astimezone(KST).strftime("%Y%m%d")+".csv") if journal.is_dir() else journal
    added = sync(db,source)
    state = observe(db,calendar,report,now)
    m = next(x for x in report["models"] if x["model_id"]==state["model"])
    state.update(added=added,z=m["z"],spread=m["spread_bp"],asof=m["asof"],
                 dv01=m["dv01"],strategy=report["strategy"])
    return state


def page(state, now, interval, replay=False):
    history = state.get("history",False)
    reasons = {"SOURCE_TIME_AND_FIRM_BOOK_UNAVAILABLE":"시세 발생 시각과 거래 가능 호가 미확인",
               "NO_OBSERVATION":"관측 데이터 없음","STALE_OR_INVALID":"시세 지연 또는 오류",
               "MISMATCH":"계약 월물 불일치","HISTORY":"과거 일별 자료 · 공표 시각 미확인 · 실시간 시세 없음"}
    def val(k):
        x = state.get(k)
        if k=="reason":
            x = reasons.get(x,x)
        if k=="dv01" and x:
            x = " / ".join(f"{v:,.0f}" for v in x)
        if k=="model" and x:
            return f'<abbr title="{escape(x)}">{escape(x[:12])}…</abbr>'
        if k=="intent":
            x = {1:"평탄화",0:"중립",-1:"가팔라짐"}.get(x)
        if k=="strategy":
            x = {"target":"DV01 중립","minimum_variance":"최소분산","kalman":"칼만"}.get(x,x)
        return escape("—" if x is None else f"{x:,.4f}" if isinstance(x,float) else str(x))
    groups = [
        ("관측 상태", [("세션","session"),("신규 행","added"),("관측 경과 초","observed_age"),("관측 ID","cycle")]),
        ("시장 관측", [("시장가 pt","market_pt"),("RP 이론가 pt","rp_fair_pt"),("잔여 괴리 tick","residual_ticks"),("원천 시각","source_event_at")]),
        ("일별 판단", [("평가일","asof"),("10−3 bp","spread"),("Z 점수","z"),("방향","intent")]),
        ("모델 · 위험", [("전략","strategy"),("학습 종료일","trained"),("3F · 10F DV01","dv01"),("모델 ID","model")])]
    if history:
        groups = [
            ("자료 기준",[("기준일","asof"),("직전 관측일","trained"),("표본 수","count"),("출처","source")]),
            ("국고채 금리 · %",[(f"{i}년",f"{i}Y") for i in (2,3,5,10)]),
            ("10년 − 3년",[("스프레드 bp","spread"),("전일 대비 bp","change"),("Z 점수","z"),("20일 변동성 bp","vol")]),
            ("위험 · 참고값",[("3F DV01 원/bp","risk3"),("10F DV01 원/bp","risk10"),("변동성 국면","regime"),("주문","execution")])]
    cards = "".join("<article><h2>"+title+"</h2>"+"".join(
        f"<div><span>{label}</span><b>{val(key)}</b></div>" for label,key in fields)+"</article>"
        for title,fields in groups)
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>KTB · 관측 데스크</title>
<style>
body{{background:#eef3f7;color:#132e43;font:14px/1.45 'Malgun Gothic',sans-serif;margin:16px auto;width:min(95%,1180px)}}
header,article{{border-radius:12px;padding:15px 18px}}header{{background:#12364b;color:white}}
h1,h2{{margin:0 0 7px}}h1{{font-size:22px}}h2{{font-size:16px;color:#006953}}main{{display:grid;gap:12px;grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:660px){{main{{grid-template-columns:1fr}}}}
article{{background:white}}div{{display:flex;justify-content:space-between;gap:8px;padding:8px 0;border-top:1px solid #edf1f3}}
footer{{margin-top:10px;font-size:12px;color:#425c70}}
b{{max-width:65%;overflow-wrap:anywhere;text-align:right;font-variant-numeric:tabular-nums}}
p{{background:#fff2d7;color:#813c00;padding:14px;border-radius:10px;overflow-wrap:anywhere}}
</style><header><h1>KTB · 관측 데스크</h1>
{'일별 자료 재생' if history else '합성 시연 · SYNTHETIC' if replay else '관찰 전용 · LIVE_UNVERIFIED'} · {now.astimezone(KST):%Y-%m-%d %H:%M:%S} KST · {interval}초 갱신</header>
<p id="status">주문 차단 · {val("reason")}</p><main>{cards}</main>
<footer>표준채 기준 DV01 근사치 · 원/bp　|　NOT_BACKTESTED</footer>
<script>
if(Date.now()-{int(time.time()*1000)}>{interval*3000+2000}){{
document.querySelector('main').hidden=true;
document.querySelector('main').style.display='none';
document.querySelector('#status').textContent='갱신 중단 · 관측값 숨김 · 주문 차단';
}}
setTimeout(()=>location.reload(),{interval*1000});
</script></html>"""


def watch(db,journal,calendar_path,report_path,output,interval=3,cycles=None,clock=None,on_ready=None):
    if not 1<=interval<=60 or (cycles is not None and cycles<1):
        raise ValueError("interval 1..60; cycles >= 1")
    cached = None
    while True:
        now = clock() if clock else datetime.now(timezone.utc)
        try:
            signature = [(p.stat().st_mtime_ns,p.stat().st_size) for p in (calendar_path,report_path)]
            if not cached or signature!=cached[0]:
                cached = (signature,json.loads(calendar_path.read_text("utf-8-sig")),
                          json.loads(report_path.read_text("utf-8-sig")))
            state = snapshot(db,journal,*cached[1:],now)
        except (OSError,ValueError,KeyError,TypeError,IndexError,sqlite3.Error,csv.Error,StopIteration) as exc:
            reason = "파일 대기 · 관측 CSV와 달력, 모델 경로 확인" if isinstance(exc,FileNotFoundError) else "입력 자료 또는 거래 세션 확인 필요"
            state = dict(reason=reason)
        tmp = output.with_suffix(".html.tmp")
        tmp.write_text(page(state,now,interval,clock is not None),"utf-8")
        tmp.replace(output)
        if on_ready is not None:
            on_ready(output)
            on_ready = None
        if cycles is not None:
            cycles -= 1
            if not cycles:
                return state
        time.sleep(interval)


def preview(folder,interval=3,cycles=None,on_ready=None):
    """Display alternating fixture states in an isolated local directory."""
    from contextlib import closing
    from datetime import timedelta
    from lab.demo import demo
    from lab.daily import digest
    from lab.store import database
    from lab.journal import HEADER
    demo(folder)
    report = json.loads((folder/"daily.json").read_text())
    c = folder/"calendar.json"
    cal = json.loads(c.read_text())
    d = cal[-1]["date"]
    cal[-1]["sessions"] = [dict(name="SYNTHETIC",version="fixture",known_at="2023-01-01T00:00Z",
                                 open=d+"T09:00+09:00",close=d+"T15:00+09:00")]
    c = folder/"preview-calendar.json"
    c.write_text(json.dumps(cal))
    report["calendar_hash"] = digest(cal)
    r = folder/"preview-model.json"
    r.write_text(json.dumps(report))
    t = datetime.fromisoformat(d+"T09:01:00+09:00")
    j = folder/"preview.csv"
    j.write_text(HEADER+"\n")
    def clock():
        nonlocal t
        t += timedelta(seconds=1)
        if t.hour>=15:
            raise KeyboardInterrupt
        stamp = t.isoformat()
        price = 100+.01*(t.second%2)
        with j.open("a") as f:
            f.write(f"1,{stamp},{stamp},fixture-{stamp},s,SYNTHETIC,S3,A,B,VALID,,{price},100,0,100,0,100,{t.second%2},,,,,,\n")
        return t
    with closing(database(folder)) as db:
        state = watch(db,j,c,r,folder/"monitor.html",interval,cycles,clock,on_ready)
        static = page(state,t,interval,True).split("<script>")[0]+"</html>"
        static = static.replace(f"{interval}초 갱신","정적 예시")
        (folder/"snapshot.html").write_text(static,"utf-8")
        return state


def history(folder,path,interval=3,cycles=1):
    """Display daily observations only. Never create journal events or submit tickets."""
    from lab.daily import fit
    from lab.engine.basis_engine import day,n
    if not 1<=interval<=60 or cycles<1:
        raise ValueError("invalid interval or cycles")
    with path.open(encoding="utf-8-sig",newline="") as stream:
        rows = list(csv.DictReader(stream))
    dates = [day(x["date"]).isoformat() for x in rows]
    if dates!=sorted(set(dates)) or len(rows)<252+cycles:
        raise ValueError("need 252 prior common observations and ordered unique dates")
    panel = {d:[n(x[k]) for k in ("2Y","3Y","5Y","10Y")] for d,x in zip(dates,rows)}
    folder.mkdir(parents=True,exist_ok=True)
    for i in range(len(rows)-cycles,len(rows)):
        d = dates[i]
        m = fit({k:panel[k] for k in dates[i-252:i+1]})
        prev = panel[dates[i-1]]
        vol = m["volatility"]
        state = dict(history=True,reason="HISTORY",asof=d,trained=dates[i-1],count="252 + 1",
                     source=path.name,spread=m["spread_bp"],change=m["spread_bp"]-100*(prev[3]-prev[1]),
                     z=m["z"],vol=vol["vol20_bp"],risk3=f'{m["dv01"][0]:,.0f}',risk10=f'{m["dv01"][1]:,.0f}',
                     regime={"low":"낮음","normal":"보통","high":"높음"}[vol["label"]],execution="차단")
        state.update(zip(("2Y","3Y","5Y","10Y"),panel[d]))
        html = page(state,datetime.now(timezone.utc),interval)
        temp = folder/"monitor.html.tmp"
        temp.write_text(html,"utf-8")
        temp.replace(folder/"monitor.html")
        if i+1<len(rows):
            time.sleep(interval)
    static = html.split("<script>")[0].replace(f"{interval}초 갱신","정적 조회")+"</html>"
    (folder/"snapshot.html").write_text(static,"utf-8")
    return state
