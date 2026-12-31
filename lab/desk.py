"""Standalone review workbook, never writes into the RTD source."""
import json
import openpyxl
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from lab.daily import digest


def workbook(tables,path,source="OBSERVE"):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name,rows in tables.items():
        s = wb.create_sheet(name)
        s.append([source,"LIVE_UNVERIFIED","NOT_BACKTESTED"])
        cols = list(dict.fromkeys(k for row in rows for k in row))
        s.append(cols)
        for row in rows:
            values = []
            for k in cols:
                v = row.get(k)
                if isinstance(v,(dict,list)):
                    v = json.dumps(v,ensure_ascii=False)
                if isinstance(v,str) and v.lstrip().startswith(("=","@","+","-")):
                    v = "'"+v
                values.append(v)
            s.append(values)
        for i in (1,2):
            for cell in s[i]:
                cell.fill = PatternFill("solid",fgColor="173453" if i==1 else "087769")
                cell.font = Font(color="FFFFFF",bold=True)
        for col in range(1,s.max_column+1):
            s.column_dimensions[get_column_letter(col)].width = 26
        s.freeze_panes = "B3"
        s.auto_filter.ref = f"A2:{get_column_letter(len(cols))}{s.max_row}"
    temp = path.with_suffix(".tmp.xlsx")
    wb.save(temp)
    temp.replace(path)


def review(report,quality,path):
    models = report["models"]
    daily,risk = [],[]
    for m in models:
        if m["model_id"]!=digest({k:v for k,v in m.items() if k!="model_id"}):
            raise ValueError("invalid model")
        q = m[report["strategy"]]
        signed = [x*y for x,y in zip(q,m["dv01"],strict=True)]
        daily.append(dict(date=m["asof"],trained=m["trained_through"],spread_bp=m["spread_bp"],
                          z=m["z"],forecast_bp=m["forecast_bp"],half_life=m["half_life_days"],
                          direction=m["direction"],model=m["model_id"]))
        risk.append(dict(date=m["asof"],method="PROXY_ONLY",scenario_3F=q[0],scenario_10F=q[1],
                         gross=sum(map(abs,signed)),net=sum(signed),sigma_bp=m["spread_risk_bp"]))
    workbook({"Health":[dict(field=k,value=v) for k,v in quality.items()],
              "Daily":daily,"Risk":risk,
              "Paper":[dict(status="BLOCKED",reason="No validated live books or limits",live_order=False)],
              "Research":[dict(strategy=report["strategy"],**(report["metrics"] or {"status":"NO_COSTS"}))]
              +report["ledger"]},path)
