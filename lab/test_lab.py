import io
import tempfile
import unittest
from pathlib import Path
from lab.store import database, ingest, templates, asof, master
from lab.bars import bars


class Data(unittest.TestCase):
    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            templates(p)
            db = database(p)
            try:
                self.assertEqual(ingest(db,p/"daily.xlsx")["inserted"],0)
                f = p/"yields_daily.csv"
                header = f.read_text("utf-8-sig")
                row = "2025-01-02,3,3.1,reference,SYNTHETIC,2025-01-02T16:00+09:00,explicit,v1\n"
                f.write_text(header+row+row+row.replace("3.1","3.2")+row.replace("16:00+09:00",""))
                report = ingest(db,f)
                self.assertEqual([report[k] for k in ("inserted","duplicate","rejected")],[1,1,2])
                self.assertEqual(ingest(db,f)["inserted"],0)
                self.assertFalse(asof(db,"yields_daily","2025-01-02T06:59Z"))
                self.assertEqual(len(asof(db,"yields_daily","2025-01-02T07:00Z")),1)
                with self.assertRaises(ValueError):
                    master(db,"futures_master","2025-01-02T07:00Z","2025-01-02",contract_code="alias")
            finally:
                db.close()

    def test_journal(self):
        h = "schema_version,observation_id,observed_at_utc,source_id,session_id,contract,quality,market_price\n"
        rows = [f"1,{i},2025-01-02T00:00:{i:02}Z,SYNTHETIC,s,C,VALID,100\n" for i in range(60)]
        def read(lines):
            return list(bars(io.StringIO(h+"".join(lines)),"2025-01-02T00:04Z"))
        self.assertTrue(read(rows+rows)[0]["complete"])
        self.assertFalse(read(rows[:-1])[0]["complete"])
        self.assertFalse(read(rows[:-1]+[rows[-1].replace(",s,",",s2,")])[0]["complete"])
        self.assertEqual(read(rows+[rows[0].replace(",0,",",70,").replace("00:00:","00:03:")])[1]["gap_minutes"],2)
        with self.assertRaises(ValueError):
            read([rows[0].replace("1,","2,",1)])

from datetime import date
from lab.risk import hedge, cash_nodes, carry, proxy_dv01, MULT


class Risk(unittest.TestCase):
    def test_units(self):
        self.assertEqual(.01*MULT,10000)
        self.assertGreater(proxy_dv01("10y",3),proxy_dv01("3y",3))
        for amount in (1,50):
            self.assertEqual(hedge([amount,0],[[1,0],[0,1]],[50,1],[0,0],0,0)[1],(-amount,0))
        self.assertIsNone(hedge([1],[[2],[2]],[1,1],[0,0],0,0))

    def test_coupon(self):
        start = date(2025,1,1)
        bonds = [(dict(maturity=f"{y}-01-01",coupon_pct=4),start,100) for y in (2027,2028,2030)]
        self.assertTrue(all(v.sum()>0 for v in cash_nodes(bonds,10**8)))
        args = bonds[0][0],start,date(2025,7,1),100
        self.assertEqual(carry(*args,10**8,0,0,0,0,None)["carry_krw"],2e6)
        self.assertLess(carry(*args,-10**8,0,0,0,0,1)["carry_krw"],-2e6)

import numpy as np
from lab.daily import fit,settle


class Daily(unittest.TestCase):
    def test_no_future(self):
        y = np.random.default_rng(4).normal(3,.1,(254,4))
        panel = dict(enumerate(y))
        a = fit(panel)
        y[-1,3] += 1
        b = fit(panel)
        self.assertEqual(a["covariance"],b["covariance"])
        self.assertNotEqual(a["z"],b["z"])
        with self.assertRaises(ValueError):
            fit(dict(enumerate(y[:187])))
        with self.assertRaises(ValueError):
            fit(dict(enumerate(np.ones_like(y))))

    def test_roll(self):
        pos,events = settle({"A":(2,100)},{"B":2},{"A":(101,102),"B":(110,109)},10)
        self.assertEqual(sum(e["vm"] for e in events),0)
        self.assertEqual(sum(e["fee"] for e in events),40)
        self.assertEqual(pos,{"B":(2,109)})

import sqlite3
from lab.paper import event,plan


class Paper(unittest.TestCase):
    def test_cancel(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        t = "2025-01-01T00:00Z"
        order = dict(version="test",qty=-3,decision=t,live_order=False,mode="SYNTHETIC_PAPER")
        for action in ("NEW","ACK","CANCEL_REQUEST"):
            event(db,order,action,action,t)
        with self.assertRaises(ValueError):
            event(db,order,"early","FILL",t,1,100)
        for _ in range(2):
            event(db,order,"one","FILL","2025-01-01T00:01Z",2,100)
        with self.assertRaises(ValueError):
            event(db,order,"two","FILL","2025-01-01T00:02Z",2,100)
        event(db,order,"cancel","CANCELLED","2025-01-01T00:03Z")
        with self.assertRaises(ValueError):
            event(db,order,"late","FILL","2025-01-01T00:04Z",1,100)

    def test_kill(self):
        for c in (dict(live_order=True),dict(live_order=False,kill=True),{}):
            with self.assertRaises(ValueError):
                plan({},[],None,c)

import json
from lab.research import markouts
from lab.demo import demo,books


class Workflow(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            self.assertEqual(demo(p/"a"),demo(p/"b"))
            r = json.loads((p/"a/report.json").read_text())
            self.assertEqual(len(r["fills"]),2)
            self.assertEqual(sum(x["shortfall_krw"] for x in r["fills"]),32000)
            t = r["ticket"]["decision"]
            c = dict(live_order=False,kill=False,mode="SYNTHETIC_PAPER",verified=True,
                     valid_until=t,codes=["S3","S10"],fee=500,gross=500000,net=50000,lots=10,depth=.5)
            for key,value in (("firm",False),("code","wrong"),("event","2020-01-01T00:00Z"),
                              ("asks",[[99,2]]*5),("bids",[[100-i*.01,1] for i in range(5)])):
                b = books(t)
                b[0][key] = value
                with self.assertRaises(ValueError):
                    plan(r["model"],b,t,c)
            self.assertEqual(r["model"]["diagnostics"]["cash_futures"],"BLOCKED_D1")

    def test_markout(self):
        rows = []
        for i in range(6):
            t = f"2025-01-01T00:00:0{i}Z"
            rows.append(dict(observed=t,source_event_at=t,session="SYNTHETIC",code="A",
                             bid=100+i,ask=101+i,firm=True))
        self.assertEqual(markouts(rows)["changes_pt"],{"2025-01-01":[5.]})
        self.assertFalse(markouts(rows[:2]+rows[3:])["changes_pt"])
        rows[1]["source_event_at"] = None
        self.assertFalse(markouts(rows)["changes_pt"])

from lab.daily import walk,metrics
from lab.demo import fixture
from lab.store import validate
import openpyxl


class Integration(unittest.TestCase):
    def test_xlsx_and_roll_guard(self):
        with tempfile.TemporaryDirectory() as work:
            p = Path(work)
            calendar = fixture(p)
            db = database(p)
            try:
                wb = openpyxl.load_workbook(p/"daily.xlsx")
                wb["yields_daily"].append(["2025-09-01",3,3.2,"ref","SYNTHETIC",
                                            "2025-09-01T18:00+09:00","explicit","v1"])
                wb.save(p/"source.xlsx")
                self.assertEqual(ingest(db,p/"source.xlsx")["inserted"],1)
                for name in ("futures_daily","yields_daily","futures_master"):
                    self.assertEqual(ingest(db,p/(name+".csv"))["rejected"],0)
                self.assertIsNone(walk(db,calendar)["metrics"])
                calendar[253]["known_at"]="2030-01-01T00:00Z"
                with self.assertRaisesRegex(ValueError,"roll unknown"):
                    walk(db,calendar,100)
                calendar[253]["known_at"]="2023-12-01T00:00Z"
                calendar[253]["codes"].reverse()
                with self.assertRaisesRegex(ValueError,"contract mismatch"):
                    walk(db,calendar,100)
            finally:
                db.close()

    def test_costs(self):
        r = metrics([dict(date="a",delta=2,vm=-100,fee=20),dict(date="b",delta=-2,vm=80,fee=20)])
        self.assertEqual((r["drawdown_krw"],r["net"],r["slippage_stress_krw"][0]),(120,-60,-40060))

    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            order = dict(version="test",qty=2,decision="2025-01-01T00:00Z",live_order=False,mode="SYNTHETIC_PAPER")
            for i in range(2):
                db = database(Path(d))
                try:
                    for state in ("NEW","ACK"):
                        event(db,order,state,state,order["decision"])
                    event(db,order,"fill","FILL","2025-01-01T00:01Z",1,100)
                    self.assertEqual(db.execute("SELECT SUM(lots) FROM events").fetchone()[0],1)
                finally:
                    db.close()

from lab.journal import sync,summarize,HEADER


class Journal(unittest.TestCase):
    def test_partial(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"day.csv"
            db = database(Path(d))
            try:
                row = "1,2025-01-01T15:01Z,2025-01-02T00:01+09:00,id,s,SYNTHETIC,C,A,B,VALID,,100"+","*12
                p.write_text(HEADER+"\n"+row)
                self.assertEqual(sync(db,p),0)
                with p.open("a") as f:
                    f.write("\n")
                self.assertEqual(sync(db,p),1)
                self.assertEqual(sync(db,p),0)
                r = summarize(db,"2025-01-02","2025-01-02T01:00Z")
                self.assertEqual(r["quality"],{"VALID":1})
                self.assertEqual(r["complete"],0)
                with p.open("a") as f:
                    f.write(row.replace("100","101")+"\n")
                with self.assertRaisesRegex(ValueError,"conflict"):
                    sync(db,p)
            finally:
                db.close()
