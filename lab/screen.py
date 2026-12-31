"""Local, read-only, self-refreshing report viewer. Approval is a local fixture token."""
from html import escape
import json
from lab.daily import digest


def render(report,output):
    if report.get("source")!="SYNTHETIC" or report["ticket"]["live_order"] is not False:
        raise ValueError("synthetic review only")
    ticket = report["ticket"]
    m = report["model"]
    if ticket["model_id"]!=m["model_id"]:
        raise ValueError("model mismatch")
    sections = [
        ("데이터",report["audit"]),
        ("일별 신호",[{k:m[k] for k in ("trained_through","asof","spread_bp","z","half_life_days","direction")}]),
        ("위험",[{k:ticket[k] for k in ("gross","net","margin","estimated_cost","valid_until")}]),
        ("모의 티켓",ticket["legs"]),
        ("전략 비교",report["comparison"])]
    html = ['''<!doctype html><html lang="ko"><meta charset="UTF-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>KTB Lab · 모의 검토</title><style>
    body{background:#f4f7fa;color:#183552;font:16px/1.55 "Malgun Gothic",sans-serif;margin:4%}
    nav{display:flex;gap:12px;flex-wrap:wrap}button{border:0;background:#143c59;color:white;
    padding:12px 18px;border-radius:6px;cursor:pointer}button:hover,button:focus{background:#087769}
    section{overflow:auto;padding:18px;background:white;margin:18px 0;border-radius:8px}
    td,th{text-align:right;padding:12px;border-bottom:1px solid #dce6ed;white-space:nowrap}
    th{color:#087769}code{overflow-wrap:anywhere}table{width:100%}</style>
    <h1>KTB Quant Trading Lab</h1><p>SYNTHETIC · NOT_BACKTESTED · LIVE_UNVERIFIED</p>
    <p>합성 시나리오 검토 전용 · 승인값은 화면에서만 표시되며 주문을 전송하지 않습니다.</p><nav>''']
    for i,(name,_) in enumerate(sections):
        html.append(f'<button onclick="show({i})">{name}</button>')
    html.append("</nav>")
    for i,(name,rows) in enumerate(sections):
        html.append(f'<section hidden><h2>{name}</h2><table><tr>')
        html.extend("<th>"+escape(k)+"</th>" for k in rows[0])
        html.append("</tr>")
        for row in rows:
            html.append("<tr>")
            for k in rows[0]:
                val = row[k]
                text = f"{val:,.4f}" if isinstance(val,float) else str(val)
                html.append("<td>"+escape(text)+"</td>")
            html.append("</tr>")
        html.append("</table>")
        if i==3:
            html.append("<p>결정 시각 "+escape(ticket["decision"])+"</p>")
            html.append("""<button onclick="document.querySelector('code').hidden=false">모의 검토 승인값 보기</button>
                        <p><code hidden>"""+digest(ticket)+"</code></p>")
        html.append("</section>")
    html.append("""<script>
    function show(i){document.querySelectorAll('section').forEach((x,j)=>x.hidden=j!==i);location.hash=i}
    show(Number(location.hash.slice(1))||0);
    </script></html>""")
    output.write_text("".join(html),encoding="utf-8")
