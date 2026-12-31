import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timedelta
from lab.demo import demo
from lab.store import database
from lab.daily import digest
from lab.journal import HEADER
from lab.monitor import watch


class Operations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = database(self.root)
        self.addCleanup(self.db.close)

    def test_refresh(self):
        cal = [dict(date="2025-01-01"),dict(date="2025-01-02",codes=["S3","S10"],
               known_at="2024-01-01T00:00Z",sessions=[dict(name="DAY",version="v",
               known_at="2024-01-01T00:00Z",open="2025-01-02T00:00Z",close="2025-01-02T06:00Z")])]
        m = dict(asof=cal[0]["date"],direction=1,trained_through="2024-12-31",z=1.5,spread_bp=20,dv01=[1,2])
        m["model_id"]=digest(m)
        report = dict(calendar_hash=digest(cal),live_order=False,models=[m],strategy="target")
        c,r,j,o = [self.root/x for x in ("c.json","r.json","j.csv","out.html")]
        c.write_text(json.dumps(cal))
        r.write_text(json.dumps(report))
        t = datetime.fromisoformat("2025-01-02T01:00Z")
        def row(i):
            stamp = (t+timedelta(seconds=i)).isoformat()
            return f"1,{stamp},{stamp},id{i},s,SYNTHETIC,S3,A,B,VALID,,{100+i},100,0,100,0,100,0,,,,,,\n"
        j.write_text(HEADER+"\n"+row(0))
        def update(_):
            self.assertIn("100.0000",o.read_text("utf8"))
            with j.open("a") as f:
                f.write(row(1))
        times = iter([t,t+timedelta(seconds=1)])
        with patch("lab.monitor.time.sleep",update):
            state = watch(self.db,j,c,r,o,1,2,times.__next__)
        self.assertEqual(state["market_pt"],101)
        self.assertIn("location.reload()",o.read_text("utf8"))
        self.assertEqual(watch(self.db,j,c,r,o,1,1,lambda:t+timedelta(seconds=6))["reason"],"STALE_OR_INVALID")
        r.write_text("{")
        self.assertNotIn("market_pt",watch(self.db,j,c,r,o,1,1,lambda:t))


    def test_limits(self):
        from lab.partial import allocate
        folder = self.root/"demo"
        demo(folder)
        def read(name):
            return json.loads((folder/(name+".json")).read_text())
        report = read("report")
        ticket = report["ticket"]
        policy = read("synthetic_policy")
        def apply(i,limits=None):
            b = read("slice"+str(i))
            return allocate(self.db,ticket,digest(ticket),report["model"],b["books"],b["now"],policy,limits)
        a = apply(1)
        self.assertEqual(a["risk"]["current"]["qty"],[-2,1])
        self.assertEqual(a["risk"]["including_remaining"]["qty"],[-3,1])
        self.assertEqual(a["risk"]["cumulative_fees"],1500)
        self.db.close()
        self.db = database(self.root)
        self.addCleanup(self.db.close)
        for key,value in (("available",450000),("lots",3),("gross",120000),("net",1),
                          ("loss_today",480000),("kill",True),("max_seconds",0),("unhedged",1)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"HALT"):
                apply(2,{key:value})
        self.assertEqual(self.db.execute("SELECT count(*) FROM consumed").fetchone()[0],2)
        b = apply(2)
        self.assertEqual(b["risk"]["cumulative_fees"],2000)
        self.assertEqual(b["risk"]["before"],a["risk"]["current"])
        self.assertEqual(b,apply(2))

    def test_comparison(self):
        from lab.scenario import scenario
        from lab.overlays import flow
        import openpyxl
        folder = self.root/"trial"
        s = scenario(folder)
        self.assertEqual(len(s["strategies"]),7)
        self.assertEqual(s["flow_days"],dict(available=127,total=127))
        for book in s["strategies"].values():
            self.assertEqual(book["holdout"]["days"],60)
            self.assertEqual(sum(x["net"] for x in book["by_regime"]["holdout"].values() if x),book["holdout"]["net"])
            self.assertTrue((folder/"registry"/(book["artifact"]+".json")).exists())
        wb = openpyxl.load_workbook(folder/"comparison.xlsx",read_only=True)
        self.assertEqual(len(wb.sheetnames),5)
        wb.close()
        db = database(folder)
        self.addCleanup(db.close)
        cal = json.loads((folder/"calendar.json").read_text())
        i = 310
        a = flow(db,cal,i,"TEST")
        self.assertEqual(abs(a["spread"]),.2)
        self.assertEqual(flow(db,cal,i,"other")["status"],"MISSING_FLOW_OR_OI")
        db.execute("UPDATE facts SET known='2099-01-01T00:00:00+00:00' WHERE kind='investor_daily' AND json_extract(payload,'$.trade_date')>?",(cal[i]["date"],))
        self.assertEqual(flow(db,cal,i,"TEST"),a)
        self.assertEqual(flow(db,cal,i+1,"TEST")["status"],"MISSING_FLOW_OR_OI")
        cal[i+1]["codes"]=["NEW","S10"]
        self.assertEqual(flow(db,cal,i,"TEST")["status"],"ROLL_OR_MAPPING")

    def test_regime_threshold(self):
        import numpy as np
        from lab.overlays import regime
        y = np.random.default_rng(10).normal(3,.03,(253,4))
        old = regime(y)
        y[-1,3] += 2
        new = regime(y)
        self.assertEqual(old["q75"],new["q75"])
        self.assertEqual(new["label"],"high")

    def test_shared_margin_and_loss(self):
        from lab.partial import allocate
        from lab.demo import books
        from lab.paper import plan
        folder = self.root/"batch"
        demo(folder)
        policy = json.loads((folder/"synthetic_policy.json").read_text())
        model = json.loads((folder/"report.json").read_text())["model"]
        base = datetime.fromisoformat(policy["session_open"])
        def execute(second,limits=None):
            start = (base+timedelta(seconds=second)).isoformat()
            end = (base+timedelta(seconds=second+1)).isoformat()
            ticket = plan(model,books(start),start,policy)
            return allocate(self.db,ticket,digest(ticket),model,books(end),end,policy,limits)
        first = execute(0)
        with self.assertRaisesRegex(ValueError,"margin"):
            execute(2,{"available":750000})
        with self.assertRaisesRegex(ValueError,"daily loss"):
            execute(2,{"loss_limit":50000})
        second = execute(2)
        self.assertEqual(second["risk"]["current"]["qty"],[-6,2])
        self.assertEqual(second["risk"]["cumulative_fees"],first["risk"]["cumulative_fees"]*2)
        self.assertEqual(second["risk"]["margin_remaining"],0)
        with self.assertRaisesRegex(ValueError,"lots"):
            execute(4,{"lots":1000})

    def test_preview(self):
        from lab.monitor import preview
        p = self.root/"preview"
        state = preview(p,1,1)
        self.assertEqual(state["market_pt"],100.01)
        self.assertIn("location.reload",(p/"monitor.html").read_text("utf8"))
        self.assertNotIn("location.reload",(p/"snapshot.html").read_text("utf8"))

    def test_double_click_entry(self):
        from lab.launch import main
        from lab.monitor import preview
        def short_run(folder,on_ready):
            return preview(self.root/folder,1,2,on_ready=on_ready)
        def check_page(path):
            self.assertIn("location.reload",Path(path).read_text("utf8"))
        with patch("lab.launch.preview",short_run), patch("lab.monitor.time.sleep"), \
                patch("lab.launch.os.startfile",side_effect=check_page,create=True) as opened:
            main()
        opened.assert_called_once()

    def test_daily_history(self):
        import csv
        import numpy as np
        from lab.monitor import history
        f = self.root/"history.csv"
        rng = np.random.default_rng(1)
        with f.open("w",newline="") as out:
            w = csv.writer(out)
            w.writerow(["date","2Y","3Y","5Y","10Y"])
            for i in range(254):
                d = (datetime(2025,1,1)+timedelta(days=i)).date()
                w.writerow([d,*(rng.normal(3,.02,4) if i<253 else [3,3.2,3.4,3.6])])
        with patch("lab.monitor.time.sleep") as delay:
            state = history(self.root,f,2,2)
        delay.assert_called_once_with(2)
        self.assertAlmostEqual(state["spread"],40)
        self.assertEqual(state["reason"],"HISTORY")
        self.assertNotIn("intent",state)
        self.assertFalse((self.root/"snapshot.html").read_text("utf8").find("location.reload")>=0)
        with self.assertRaises(ValueError):
            history(self.root,f,1,3)
        with f.open("a") as out:
            out.write(f"{d},3,3,3,3\n")
        with self.assertRaises(ValueError):
            history(self.root,f)
