import json
import tempfile
import unittest
from pathlib import Path
from lab.demo import fixture
from lab.store import database,ingest
from lab.quality import session_at,audit,resolve_roll


class Acceptance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.db = database(self.path)
        self.addCleanup(self.db.close)

    def load(self,count=316):
        cal = fixture(self.path,count)

        for k in ("futures_master","yields_daily","futures_daily"):
            ingest(self.db,self.path/(k+".csv"))
        return cal

    def test_full_split(self):
        from lab.evaluate import evaluate
        cal = self.load(380)
        result = evaluate(self.db,cal,500,cal[320]["date"],self.path)
        for book in result["strategies"].values():
            self.assertEqual(book["holdout"]["days"],60)
            self.assertEqual(book["validation"]["days"],66)
            self.assertTrue((self.path/(book["artifact"]+".json")).exists())

    def test_calendar(self):
        s = dict(open="2025-01-02T19:00+09:00",close="2025-01-03T02:00+09:00",
                 known_at="2024-01-01T00:00Z",version="v1",name="NIGHT")
        cal = [dict(date="2025-01-03",sessions=[s])]
        self.assertEqual(session_at(cal,"2025-01-02T12:00Z")[0],"2025-01-03")
        with self.assertRaises(ValueError):
            session_at(cal,s["close"])
        with self.assertRaises(ValueError):
            session_at(cal*2,s["open"])

    def test_quality(self):
        cal = self.load()
        self.assertEqual(audit(self.db,cal)["longest_complete_run"],316)
        self.assertEqual(resolve_roll(self.db,cal)[-1]["codes"],["S3","S10"])
        self.db.execute("DELETE FROM facts WHERE kind='yields_daily' AND line=2")
        self.assertEqual(audit(self.db,cal)["missing_tenors"][cal[0]["date"]],[2])

    def test_coupon_ledger(self):
        from lab.portfolio import holding
        p = [dict(date="2025-01-01",id="a",per_100=2),dict(date="2025-07-01",id="b",per_100=2)]
        args = ["2025-01-01","2025-07-01",100000000,100,98,p,0,.2,0,0,0,500]
        self.assertEqual(holding(*args)["net"],-500)
        args[2] *= -1
        args[-2] = 1
        self.assertLess(holding(*args)["net"],-500)
        p.append(p[-1])
        with self.assertRaises(ValueError):
            holding(*args)

    def test_portfolio(self):
        from lab.portfolio import exposure
        p = [dict(filled=1,pending=1,target=3,nodes=[1,2],margin=50)]
        limits = dict(gross=10,net=10,lots=3,margin=150,stress5=50)
        self.assertEqual(exposure(p,limits)["changes"],[1])
        limits["margin"] = 149
        self.assertEqual(exposure(p,limits)["breaches"],["margin"])

    def test_evaluation(self):
        from lab.evaluate import evaluate,score
        cal = self.load()
        with self.assertRaisesRegex(ValueError,"INSUFFICIENT"):
            evaluate(self.db,cal,500,cal[-20]["date"],self.path)
        rows = [dict(date=str(i),vm=100,delta=1,fee=1) for i in range(60)]
        self.assertEqual(score(rows)["block5_interval"],[5940,5940])

    def test_limits_and_replay(self):
        from lab.demo import demo,books
        from lab.paper import plan,simulate
        folder = self.path/"demo"
        demo(folder)
        c = json.loads((folder/"synthetic_policy.json").read_text())
        m = json.loads((folder/"report.json").read_text())["model"]
        t = c["session_open"]
        t1 = t.replace("09:00:00","09:00:01")
        for k in ("unhedged","edge","available","loss_limit"):
            with self.assertRaises(ValueError):
                plan(m,books(t),t,dict(c,**{k:0}))
        a = plan(m,books(t),t,c)
        b = plan(m,books(t1),t1,c)
        with self.assertRaises(ValueError):
            simulate(self.db,a,plan(m,books(t),t1,c))
        self.assertEqual(simulate(self.db,a,b),simulate(self.db,a,b))
        changed = books(t)
        changed[0]["asks"][0][1] += 1
        with self.assertRaises(ValueError):
            simulate(self.db,plan(m,changed,t,c),b)

    def test_d1(self):
        from lab.research import relative_value
        self.load()
        d = "2025-01-01"
        k = d+"T17:00+09:00"
        import datetime as dt
        term = (dt.date(2026,6,1)-dt.date.fromisoformat(d)).days
        rows = {"basket_history":f"S3,FAKE,1,fixture,2024-01-01,2026-06-01,{k},SYNTHETIC",
                "cash_master":f"FAKE,b,2023-01-01,2030-01-01,3,2,proxy,x,2024-01-01,2026-06-01,{k},SYNTHETIC",
                "cash_daily":f"{d},FAKE,{d},100,100,0,3,reference,{k},SYNTHETIC,v1",
                "funding_daily":f"{d},repo,FAKE,{term},borrow_cash,3,0.1,reference,false,{k},SYNTHETIC,v1"}
        for name,line in rows.items():
            f = self.path/(name+".csv")
            with f.open("a") as stream:
                stream.write(line+"\n")
            self.assertEqual(ingest(self.db,f)["inserted"],1)
        result = relative_value(self.db,d,"S3","fixture",3,3)
        self.assertFalse(result["official_settlement"])
        self.db.execute("DELETE FROM facts WHERE kind='funding_daily'")
        with self.assertRaises(ValueError):
            relative_value(self.db,d,"S3","fixture",3,3)

    def test_intraday_split(self):
        from lab.research import intraday_report
        from datetime import datetime,timedelta,timezone
        rows = []
        for i in range(60):
            for j in range(6):
                t = (datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(days=i,seconds=j)).isoformat()
                rows.append(dict(observed=t,source_event_at=t,session="SYNTHETIC",
                                 code="fixture",firm=True,bid=100,ask=101))
        r = intraday_report(rows)
        self.assertEqual(r[5]["holdout_stats"]["days"],20)
        self.assertFalse(set(r[5]["train"])&set(r[5]["holdout"]))
        self.assertEqual(r[30]["status"],"INSUFFICIENT")

    def test_bridge(self):
        from lab.daily import walk
        from lab.journal import HEADER,sync
        from lab.bridge import observe
        cal = self.load()
        d = cal[-1]["date"]
        t = d+"T09:01:00+09:00"
        cal[-1]["sessions"] = [dict(name="DAY",version="test",known_at="2023-01-01T00:00Z",
                                    open=d+"T09:00+09:00",close=d+"T15:00+09:00")]
        report = walk(self.db,cal)
        path = self.path/"obs.csv"
        path.write_text(HEADER+f"\n1,{t},{t},id,s,SYNTHETIC,S3,A,B,VALID,,100,100,0,100,0,100,0,,,,,,\n")
        sync(self.db,path)
        result = observe(self.db,cal,report,t)
        self.assertEqual(result["market_pt"],100)
        self.assertEqual(result["execution"],"BLOCKED")
        self.assertEqual(observe(self.db,cal,report,t.replace("09:01","09:02"))["reason"],"STALE_OR_INVALID")

    def test_calendar_kit(self):
        from lab.intake import kit,calendar_csv
        p = self.path/"inputs"
        kit(p)
        with (p/"calendar.csv").open("a") as f:
            f.write("2025-01-02\n")
        self.assertEqual(calendar_csv(p/"calendar.csv"),[dict(date="2025-01-02",sessions=[])])

    def test_unhedged_recovery(self):
        from lab.bridge import reconcile
        from lab.paper import event
        t = "2025-01-01T00:00Z"
        legs = [dict(code="a",qty=2,fee=10),dict(code="b",qty=-1,fee=5)]
        ticket = dict(version="test",live_order=False,mode="SYNTHETIC_PAPER",decision=t,
                      model_id="m",legs=legs)
        for leg in legs:
            order = dict(ticket,qty=leg["qty"],version="test"+leg["code"])
            for action in ("NEW","ACK"):
                event(self.db,order,action+leg["code"],action,t)
        event(self.db,order,"fill","FILL","2025-01-01T00:00:01Z",1,100)
        state = reconcile(self.db,ticket,dict(model_id="m",dv01=[1,2]),"2025-01-01T00:00:05Z",3,3)
        self.assertEqual(state["status"],"HALT")
        self.assertEqual(state["unhedged_seconds"],4)

    def test_prior_volume(self):
        cal = self.load()
        f = self.path/"futures_master.csv"
        with f.open("a") as s:
            s.write("3F,S-next,2023-01-01,2026-09-01,2026-09-01,2026-09-02,100000000,.01,10000,fixture,2023-01-01,2026-09-02,2023-01-01T00:00Z,SYNTHETIC\n")
        ingest(self.db,f)
        f = self.path/"futures_daily.csv"
        with f.open("a") as s:
            for i,row in enumerate(cal[:3]):
                d = row["date"]
                s.write(f"{d},DAY,3F,S-next,100,101,99,100,100,{10 if i==0 else 70},10,{d}T17:00+09:00,SYNTHETIC,v1\n")
        ingest(self.db,f)
        rolled = resolve_roll(self.db,cal[:4],"volume",0)
        self.assertEqual([r["codes"][0] for r in rolled[1:]],["S3","S-next","S-next"])

    def test_partial_depth(self):
        from lab.demo import demo,books
        from lab.daily import digest
        from lab.partial import allocate
        folder = self.path/"depth"
        demo(folder)
        report = json.loads((folder/"report.json").read_text())
        policy = json.loads((folder/"synthetic_policy.json").read_text())
        ticket = report["ticket"]
        t = ticket["decision"]
        t1,t2 = [t.replace("09:00:00",f"09:00:0{i}") for i in (1,2)]
        b = books(t1)
        for x in b[0]["bids"]:
            x[1] = 2
        args = self.db,ticket,digest(ticket),report["model"]
        with self.assertRaises(ValueError):
            allocate(self.db,ticket,"bad",report["model"],b,t1,policy)
        r = allocate(*args,b,t1,policy)
        self.assertEqual(r["status"],"PARTIAL")
        self.assertEqual(r["legs"][0]["remaining"],-1)
        self.assertEqual(allocate(*args,b,t1,policy),r)
        r = allocate(*args,books(t2),t2,policy)
        self.assertEqual(r["status"],"FILLED")
        self.assertEqual([x["delta"] for x in r["legs"]],[-1,0])
