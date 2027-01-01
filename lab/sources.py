"""Read-only data acquisition. Never infer historical publication times."""
import csv
import hashlib
import io
import json
import os
import re
import time
from datetime import datetime, timezone, timedelta
from http.client import HTTPException
from urllib import request, parse, error

from lab.engine.basis_engine import day, dt, n
from lab.store import SCHEMA, validate

ECOS = {"1Y":"010190000","2Y":"010195000","3Y":"010200000","5Y":"010200001",
        "10Y":"010210000","20Y":"010220000","30Y":"010230000","50Y":"010240000",
        "KOFR":"010901000","CD91":"010502000","CALL":"010101000",
        "USDKRW":"0000001","BASE":"0101000"}
CORE = ("2Y","3Y","5Y","10Y")
INDEX = {"KOSPI":"0001000","KOSDAQ":"0089000"}
MINUTE = "trade_date session product contract_code bar_start bar_end open_pt high_pt low_pt close_pt volume_contracts price_kind source available_at".split()
RELEASE = "trade_date series published_at vintage_id evidence".split()
KEY_NAMES = ("ECOS_API_KEY","FSC_API_KEY","FRED_API_KEY","KRX_AUTH_KEY",
             "KIS_ACCESS_TOKEN","KIS_APP_KEY","KIS_APP_SECRET")


def load_keys(path,allowed=KEY_NAMES):
    # Only market-data credentials. No shell evaluation, no unrelated variables.
    lines = path.read_text("utf-8-sig").splitlines()
    for line in lines:
        k,sep,v = line.partition("=")
        if sep and k.strip() in allowed:
            value = re.split(r"\s+#",v,maxsplit=1)[0].strip().strip("'\"")
            if value:
                os.environ.setdefault(k.strip(),value)
    for label,k,length in (("ECOS","ECOS_API_KEY",20),("FRED","FRED_API_KEY",32)):
        if k not in allowed:
            continue
        for header,value in zip(lines,lines[1:]):
            if header.lstrip().startswith("#") and label in header.upper() and value.lstrip().startswith("#"):
                tokens = re.findall(r"(?<![A-Za-z0-9])[A-Za-z0-9]{"+str(length)+r"}(?![A-Za-z0-9])",value)
                if len(tokens)==1:
                    os.environ.setdefault(k,tokens[0])


def write_csv(path,fields,rows):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        w = csv.DictWriter(f,fields)
        w.writeheader()
        w.writerows(rows)


def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def download(url,headers=None):
    # Never log the request URL. ECOS places authentication in the path.
    try:
        with request.build_opener(NoRedirect()).open(request.Request(url,headers=headers or {}),timeout=30) as r:
            body = r.read(16_000_001)
    except error.HTTPError as e:
        raise ValueError(f"HTTP {e.code}: check access and date") from None
    except (OSError,ValueError,HTTPException) as e:
        raise ValueError("network failure: "+type(e).__name__) from None
    if not body or len(body)>16_000_000:
        raise ValueError("empty or oversized response")
    for name in KEY_NAMES:
        value = os.environ.get(name,"")
        if len(value)>=10 and any(v.encode() in body for v in (value,parse.unquote(value),parse.quote(value,safe=""))):
            raise ValueError("credential reflected in response")
    return body


def secret(name):
    v = os.environ.get(name,"").strip()
    if not v:
        raise ValueError("missing environment variable "+name)
    return v


class Batch:
    def __init__(self,folder,source):
        folder.mkdir(parents=True,exist_ok=False)
        self.folder = folder
        self.meta = dict(source=source,status="INCOMPLETE",files=[],live_order=False)
        self.save()

    def save(self,**values):
        self.meta.update(values)
        temp = self.folder/"manifest.tmp"
        temp.write_text(json.dumps(self.meta,ensure_ascii=False,indent=2),"utf8")
        temp.replace(self.folder/"manifest.json")

    def raw(self,name,body):
        (self.folder/name).write_bytes(body)
        self.meta["files"].append(dict(name=name,sha256=hashlib.sha256(body).hexdigest(),
                                         received_at=datetime.now(timezone.utc).isoformat()))
        self.save()


def bounds(start,end):
    a,b = day(start),day(end)
    if a>b:
        raise ValueError("invalid dates")
    return a,b


def curve(batch,panel,fields):
    if not panel:
        raise ValueError("no observations")
    dates = sorted(panel)
    rows = [dict(date=d,**panel[d]) for d in dates]
    write_csv(batch.folder/"rates.csv",["date",*fields],rows)
    release_template(batch.folder)
    common = [dict(date=d,**{k:panel[d][k] for k in CORE}) for d in dates if all(k in panel[d] for k in CORE)]
    if common:
        write_csv(batch.folder/"history.csv",["date",*CORE],common)
    batch.save(status="REFERENCE_ONLY",first=dates[0],last=dates[-1],observations=len(rows),
               common_days=len(common),missing={k:sum(k not in panel[d] for d in dates) for k in fields},
               publication="UNKNOWN")


def release_template(folder):
    write_csv(folder/"availability-template.csv",RELEASE,
              (dict(trade_date=row["date"],series=k) for row in read_csv(folder/"rates.csv")
               for k,v in row.items() if k!="date" and v))


def ecos(batch,start,end,sample,indices=False):
    a,b = bounds(start,end)
    key = "sample" if sample else secret("ECOS_API_KEY")
    size = 10 if sample else 1000
    panel = {}
    fields = INDEX if indices else ECOS
    for series,code in fields.items():
        offset = 1
        total = None
        stat = {"USDKRW":"731Y001","BASE":"722Y001"}.get(series,"817Y002")
        if indices:
            stat = "802Y001"
        while True:
            last = min(offset+size-1,total) if total else size
            url = (f"https://ecos.bok.or.kr/api/StatisticSearch/{parse.quote(key,safe='')}/json/kr/"
                   f"{offset}/{last}/{stat}/D/{a:%Y%m%d}/{b:%Y%m%d}/{code}")
            for attempt in range(3):
                raw = download(url)
                data = json.loads(raw)
                if "StatisticSearch" in data or offset==1:
                    break
                time.sleep(1+attempt)
            if "StatisticSearch" not in data:
                if offset==1 and data.get("RESULT",{}).get("CODE")=="INFO-200":
                    break
                raise ValueError("ECOS request rejected: "+series)
            table = data["StatisticSearch"]
            if total is not None and int(table["list_total_count"])!=total:
                raise ValueError("ECOS vintage changed")
            total = int(table["list_total_count"])
            rows = table["row"]
            if not rows:
                raise ValueError("empty page")
            if sample and int(table["list_total_count"])>size:
                raise ValueError("sample exceeds ten rows; use ECOS_API_KEY")
            batch.raw(f"{series}-{offset}.json",raw)
            for row in rows:
                d = day(row["TIME"])
                units = ("원",) if series=="USDKRW" else ("연%","연리%","%")
                if indices:
                    units = ({"KOSPI":"1980.01.04=100","KOSDAQ":"1996.07.01=1000"}[series],)
                if (not a<=d<=b or row["STAT_CODE"]!=stat or row["ITEM_CODE1"]!=code
                        or row["UNIT_NAME"].strip() not in units):
                    raise ValueError("ECOS series mismatch")
                bucket = panel.setdefault(d.isoformat(),{})
                if series in bucket:
                    raise ValueError("duplicate ECOS date")
                if row["DATA_VALUE"] not in ("",None,"-"):
                    bucket[series] = n(row["DATA_VALUE"])
            offset += len(rows)
            time.sleep(.25)
            if offset>total:
                if offset!=total+1:
                    raise ValueError("unexpected row count")
                break
    curve(batch,panel,fields)


def treasury(batch,start,end):
    a,b = bounds(start,end)
    panel = {}
    for year in range(a.year,b.year+1):
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
               f"daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv")
        raw = download(url)
        batch.raw(f"UST-{year}.csv",raw)
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            d = datetime.strptime(row["Date"],"%m/%d/%Y").date()
            if a<=d<=b:
                panel[d.isoformat()] = {f"US{t}Y":n(row[f"{t} Yr"]) for t in (2,5,10,30)
                                         if row.get(f"{t} Yr") not in (None,"","N/A")}
    curve(batch,panel,["US2Y","US5Y","US10Y","US30Y"])


def krx(batch,calendar):
    key = secret("KRX_AUTH_KEY")
    data = json.loads(calendar.read_text("utf-8-sig"))
    dates = [day(x["date"]) for x in data]
    if not dates or dates!=sorted(set(dates)):
        raise ValueError("calendar")
    out = []
    for d,x in zip(dates,data):
        url = f"https://data-dbg.krx.co.kr/svc/apis/drv/fut_bydd_trd?basDd={d:%Y%m%d}"
        body = download(url,{"AUTH_KEY":key})
        rows = json.loads(body)["OutBlock_1"]
        batch.raw(f"KRX-{d}.json",body)
        if len(set(x["codes"]))!=2 or len(x["codes"])!=2:
            raise ValueError("two distinct actual codes required")
        for product,code in zip(("3F","10F"),x["codes"]):
            # Include held contracts on a switch date via extra_codes.
            codes = [code]+x.get("extra_codes",{}).get(product,[])
            for contract in codes:
                hits = [r for r in rows if r["ISU_CD"]==contract and r["MKT_NM"] in ("정규","정규시장")]
                if len(hits)!=1 or day(hits[0]["BAS_DD"])!=d:
                    raise ValueError(f"KRX code/session mismatch {d} {contract}")
                r = hits[0]
                vals = [n(str(r[k]).replace(",","")) for k in
                        ("TDD_OPNPRC","TDD_HGPRC","TDD_LWPRC","TDD_CLSPRC","SETL_PRC","ACC_TRDVOL","ACC_OPNINT_QTY")]
                rec = dict(zip(SCHEMA["futures_daily"],[str(d),"DAY",product,contract,*vals,"","KRX",""],strict=True))
                out.append(rec)
        time.sleep(.5)
    write_csv(batch.folder/"pending_futures.csv",SCHEMA["futures_daily"],out)
    write_csv(batch.folder/"availability-template.csv",RELEASE,
              (dict(trade_date=x["trade_date"],series=x["contract_code"]) for x in out))
    batch.save(status="REVIEW_CONTRACT_AND_RELEASE",rows=len(out))


def kis(batch,config):
    c = json.loads(config.read_text("utf-8-sig"))
    if c["ktb_verified"] is not True or c["product"] not in ("3F","10F"):
        raise ValueError("confirm KTB eligibility with provider first")
    fields = dict(FID_COND_MRKT_DIV_CODE=c["market"],FID_INPUT_ISCD=c["code"],
                  FID_HOUR_CLS_CODE="60",FID_PW_DATA_INCU_YN="Y",FID_FAKE_TICK_INCU_YN="N",
                  FID_INPUT_DATE_1=day(c["date"]).strftime("%Y%m%d"),FID_INPUT_HOUR_1=c["hour"])
    headers = dict(authorization="Bearer "+secret("KIS_ACCESS_TOKEN"),appkey=secret("KIS_APP_KEY"),
                   appsecret=secret("KIS_APP_SECRET"),tr_id="FHKIF03020200",custtype=c["custtype"])
    url = "https://openapi.koreainvestment.com:9443/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice?"
    body = download(url+parse.urlencode(fields),headers)
    data = json.loads(body)
    if data["rt_cd"]!="0" or data["output1"]["futs_shrn_iscd"]!=c["code"] or not data["output2"]:
        raise ValueError("KIS permission or contract mismatch")
    batch.raw("KIS.json",body)
    rows = []
    for x in data["output2"]:
        vals = [n(x[k]) for k in ("futs_oprc","futs_hgpr","futs_lwpr","futs_prpr","cntg_vol")]
        rows.append(dict(zip(MINUTE,[str(day(x["stck_bsop_date"])),"",c["product"],c["code"],"","",
                                     *vals,"trade","KIS",""],strict=True),vendor_time=x["stck_cntg_hour"]))
    write_csv(batch.folder/"pending_minutes.csv",MINUTE+["vendor_time"],rows)
    batch.save(status="REVIEW_SESSION_TIMESTAMP_AND_VOLUME",rows=len(rows))


def wide(batch,path):
    raw = path.read_bytes()
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not set(("date",*CORE))<=set(rows.fieldnames or []):
        raise ValueError("expected date,2Y,3Y,5Y,10Y in percent")
    batch.raw("input.csv",raw)
    panel = {}
    for row in rows:
        d = day(row["date"]).isoformat()
        if d in panel:
            raise ValueError("duplicate date")
        panel[d] = {k:(n(v,0) if k=="USDKRW" else n(v,-50,100)) for k,v in row.items() if k in ECOS and v not in ("",None,"-")}
    curve(batch,panel,[k for k in ECOS if k in rows.fieldnames])


def release(batch,path,availability,source):
    """Join by exact date and series. Unknown releases cannot become historical signals."""
    if not source or not re.fullmatch(r"[\w.-]+",source):
        raise ValueError("source identifier required")
    if path.parent.joinpath("manifest.json").is_file():
        manifest = json.loads((path.parent/"manifest.json").read_text("utf8"))
        if manifest.get("source")=="sample":
            raise ValueError("sample for diagnostics only")
    batch.raw("input.csv",path.read_bytes())
    batch.raw("availability.csv",availability.read_bytes())
    times = {}
    for x in read_csv(availability):
        k = (day(x["trade_date"]).isoformat(),x["series"])
        if not any(x[field].strip() for field in RELEASE[2:]):
            continue
        if k in times or not x["evidence"].strip() or not x["vintage_id"].strip():
            raise ValueError("duplicate or undocumented release")
        times[k] = dt(x["published_at"]).isoformat(),x["vintage_id"]
    exports = {}
    missing = []
    seen = set()

    def emit(kind,r):
        key,_ = validate(kind,r)
        if (kind,key) in seen:
            raise ValueError("duplicate fact")
        seen.add((kind,key))
        exports.setdefault(kind,[]).append(r)

    matched = set()
    for row in read_csv(path):
        if "contract_code" in row:
            key = row["trade_date"],row["contract_code"]
            if key not in times:
                missing.append(key)
                continue
            row["published_at"],row["vintage_id"] = times[key]
            matched.add(key)
            if row["source"]!=source or set(row)!=set(SCHEMA["futures_daily"]):
                raise ValueError("unexpected futures source or schema")
            emit("futures_daily",row)
            continue
        date = day(row["date"]).isoformat()
        for series,value in row.items():
            if series=="date" or not value:
                continue
            key = date,series
            if key not in times:
                missing.append(key)
                continue
            pub,vintage = times[key]
            matched.add(key)
            if series in ECOS and series.endswith("Y"):
                emit("yields_daily",dict(trade_date=date,tenor_years=series[:-1],yield_pct=value,
                     quote_kind="reference",source=source,published_at=pub,asof_policy="explicit",vintage_id=vintage))
            elif series in (*INDEX,"US2Y","US5Y","US10Y","US30Y","KOFR","CD91","CALL","USDKRW","BASE","SOFR","DEXKOUS","DFF"):
                unit = "KRW/USD" if series in ("USDKRW","DEXKOUS") else "pct"
                if series in INDEX:
                    unit = "index"
                emit("macro_daily",dict(series_id=series,observation_date=date,value=value,unit=unit,
                                        published_at=pub,vintage_id=vintage,source=source))
            else:
                raise ValueError("unknown series")
    if matched!=set(times):
        raise ValueError("unmatched release metadata")
    for kind,rows in exports.items():
        write_csv(batch.folder/(kind+".csv"),SCHEMA[kind],rows)
    write_csv(batch.folder/"unreleased.csv",RELEASE,[dict(trade_date=d,series=s) for d,s in missing])
    batch.save(status="PARTIAL" if missing else "REVIEW",missing=len(missing),
               rows={k:len(v) for k,v in exports.items()})


def fetch(kind,folder,start=None,end=None,config=None,availability=None,source=None):
    if kind in ("ecos","indices","sample","treasury","fred",*FSC):
        if not start or not end:
            raise ValueError("dates required")
        bounds(start,end)
    elif not config:
        raise ValueError("--config required")
    b = Batch(folder,kind)
    if kind=="fred":
        fred(b,start,end)
    elif kind in FSC:
        fsc(b,kind,start,end)
    elif kind=="treasury":
        treasury(b,start,end)
    elif kind in ("sample","ecos","indices"):
        ecos(b,start,end,kind=="sample",kind=="indices")
    elif kind=="krx":
        krx(b,config)
    elif kind=="kis":
        kis(b,config)
    elif kind=="wide":
        wide(b,config)
    elif kind=="release" and availability:
        release(b,config,availability,source)
    else:
        raise ValueError("choose sample/ecos/indices/treasury/fred/fsc-issue/fsc-pay/fsc-loan/krx/kis/wide/release and required inputs")
    return b.meta

FSC = {
    "fsc-issue": ("GetBondTradInfoService_V2/getIssuIssuItemStat_V2","basDt","isinCdNm"),
    "fsc-pay": ("GetBondTradInfoService_V2/getBondPrinAndInte_V2","piamPayDt","isinCdNm"),
    "fsc-loan": ("service/GetCMBondLnbInfoService/getBondLnbDetail","basDt","bondItmsNm"),
}


def fred(batch,start,end):
    a,b = bounds(start,end)
    panel = {}
    series = ("DEXKOUS","SOFR","DFF")
    for code in series:
        params = dict(series_id=code,api_key=secret("FRED_API_KEY"),file_type="json",
                      observation_start=str(a),observation_end=str(b))
        raw = download("https://api.stlouisfed.org/fred/series/observations?"+parse.urlencode(params))
        data = json.loads(raw)
        if len(data["observations"])!=int(data["count"]):
            raise ValueError("incomplete FRED series")
        batch.raw(code+".json",raw)
        for r in data["observations"]:
            d = day(r["date"])
            if not a<=d<=b or code in panel.get(str(d),{}):
                raise ValueError("bad FRED date")
            if r["value"]!=".":
                panel.setdefault(str(d),{})[code] = n(r["value"])
    curve(batch,panel,series)


def fsc(batch,kind,start,end):
    d,b = bounds(start,end)
    resource,field,name = FSC[kind]
    rows = []
    counts = {}
    while d<=b:
        total = None
        received = 0
        page = 1
        while total is None or received<total:
            params = dict(serviceKey=parse.unquote(secret("FSC_API_KEY")),numOfRows=500,
                          pageNo=page,resultType="json",**{field:d.strftime("%Y%m%d")})
            raw = download("https://apis.data.go.kr/1160100/"+resource+"?"+parse.urlencode(params))
            data = json.loads(raw)["response"]
            if str(data["header"]["resultCode"]) not in ("00","0","0000"):
                raise ValueError("FSC request rejected")
            body = data["body"]
            if (total is not None and total!=int(body["totalCount"])) or int(body["pageNo"])!=page:
                raise ValueError("FSC pagination mismatch")
            total = int(body["totalCount"])
            items = (body.get("items") or {}).get("item",[])
            if isinstance(items,dict):
                items = [items]
            if (not items and total) or received+len(items)>total:
                raise ValueError("FSC incomplete page")
            for r in items:
                if day(r[field])!=d or name not in r:
                    raise ValueError("unexpected FSC record")
            batch.raw(f"{kind}-{d}-{page}.json",raw)
            rows.extend(items)
            received += len(items)
            if received<total and (page==1 or page%10==0):
                print(f"  {kind} {d} {received}/{total}",flush=True)
            page += 1
            time.sleep(.35)
        counts[str(d)] = received
        d += timedelta(days=1)
    matches = [r for r in rows if re.search("국고|국채",str(r[name]))]
    if rows:
        fields = list(dict.fromkeys(k for r in rows for k in r))
        write_csv(batch.folder/"all.csv",fields,rows)
        write_csv(batch.folder/"candidates.csv",fields,matches)
    batch.save(status="REVIEW_IDENTIFIERS" if rows else "NO_DATA",rows=len(rows),
               candidates=len(matches),daily_counts=counts,publication="UNKNOWN")
