import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from lab import sources as s
from lab.minutes import import_minutes
from lab.store import database, ingest, asof


class Acquisition(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root/"out"
        self.d = "2025-01-02"
        self.db = database(self.root)
        self.addCleanup(self.db.close)
        self.enterContext(patch.dict(os.environ,dict(FSC_API_KEY="test",ECOS_API_KEY="test",
                          FRED_API_KEY="test",KRX_AUTH_KEY="test"),clear=True))
        self.enterContext(patch("lab.sources.time.sleep"))

    def test_env(self):
        path = self.root/"keys"
        path.write_text("UNKNOWN_EXAMPLE=oops\nFSC_API_KEY=ignored\n# FRED\n# "+"a"*32)
        del os.environ["FRED_API_KEY"]
        s.load_keys(path)
        self.assertEqual(os.environ["FRED_API_KEY"],"a"*32)
        self.assertEqual(os.environ["FSC_API_KEY"],"test")
        self.assertNotIn("UNKNOWN_EXAMPLE",os.environ)
        with patch("lab.sources.request.build_opener") as op:
            op.return_value.open.return_value.__enter__.return_value.read.return_value = b"a"*32
            with self.assertRaisesRegex(ValueError,"reflected"):
                s.download("https://example.org")

    def test_release(self):
        f = self.root/"in.csv"
        f.write_text("date,2Y,3Y,5Y,10Y,USDKRW\n20250102,3,3,3,3,1300\n20250103,,3,3,3,\n")
        self.assertEqual(s.fetch("wide",self.out,config=f)["common_days"],1)
        times = s.read_csv(self.out/"availability-template.csv")
        for r in times[:5]:
            r.update(published_at=self.d+"T18:01+09:00",vintage_id="v1",evidence="test")
        stamp = self.root/"time.csv"
        s.write_csv(stamp,s.RELEASE,times)
        dest = self.root/"review"
        result = s.fetch("release",dest,config=self.out/"rates.csv",availability=stamp,source="test")
        self.assertEqual(result["missing"],3)
        self.assertEqual(ingest(self.db,dest/"yields_daily.csv")["inserted"],4)
        self.assertEqual(ingest(self.db,dest/"macro_daily.csv")["inserted"],1)
        self.assertFalse(asof(self.db,"yields_daily",self.d+"T18:00+09:00"))
        with self.assertRaises(FileExistsError):
            s.fetch("wide",self.out,config=f)

    @patch("lab.sources.download")
    def test_ecos_paging(self,get):
        row = dict(TIME="20250102",STAT_CODE="817Y002",ITEM_CODE1=s.ECOS["1Y"],UNIT_NAME="연%",DATA_VALUE="3")
        get.side_effect = [json.dumps(dict(StatisticSearch=dict(list_total_count=2,row=[row]))).encode()]+[b'{"RESULT":{"CODE":"INFO-200"}}']*3
        with self.assertRaisesRegex(ValueError,"1Y"):
            s.fetch("ecos",self.out,self.d,self.d)
        self.assertEqual(json.loads((self.out/"manifest.json").read_text())["status"],"INCOMPLETE")

    @patch("lab.sources.download")
    def test_fsc(self,get):
        get.side_effect = [json.dumps(dict(response=dict(header=dict(resultCode="00"),
            body=dict(totalCount=2,pageNo=i,items=dict(item=[dict(basDt="20250102",bondItmsNm=name)]))))).encode()
            for i,name in enumerate(["국고채","회사채"],1)]
        m = s.fetch("fsc-loan",self.out,self.d,self.d)
        self.assertEqual((m["rows"],m["candidates"]),(2,1))

    @patch("lab.sources.download")
    def test_fred(self,get):
        get.return_value = json.dumps(dict(count=2,observations=[dict(date=self.d,value="."),dict(date="2025-01-03",value="0")])).encode()
        m = s.fetch("fred",self.out,self.d,"2025-01-03")
        self.assertEqual(m["observations"],1)
        self.assertEqual(s.read_csv(self.out/"rates.csv")[0]["SOFR"],"0.0")

    @patch("lab.sources.download")
    def test_krx(self,get):
        cfg = self.root/"calendar.json"
        cfg.write_text(json.dumps([dict(date=self.d,codes=["A","B"],extra_codes={"3F":["C"]})]))
        get.return_value = json.dumps(dict(OutBlock_1=[dict(ISU_CD=c,MKT_NM="정규",BAS_DD=self.d,
            TDD_OPNPRC=100,TDD_HGPRC=101,TDD_LWPRC=99,TDD_CLSPRC=100,SETL_PRC=101,
            ACC_TRDVOL="1,000",ACC_OPNINT_QTY=1) for c in "ABC"])).encode()
        self.assertEqual(s.fetch("krx",self.out,config=cfg)["rows"],3)
        self.assertEqual(s.read_csv(self.out/"pending_futures.csv")[0]["published_at"],"")

    def test_minutes(self):
        f = self.root/"futures_master.csv"
        f.write_text(",".join(s.SCHEMA["futures_master"])+"\n3F,C,2024-12-01,2025-03-01,2025-03-01,2025-03-02,100000000,0.01,10000,v,2024-12-01,2025-03-02,2024-11-01T00:00Z,test\n")
        self.assertEqual(ingest(self.db,f)["inserted"],1)
        cal = [dict(date=self.d,sessions=[dict(name="NIGHT",version="v",known_at="2024-12-01T00:00Z",
                open="2025-01-01T23:59+09:00",close="2025-01-02T00:02+09:00")])]
        def run(*rows):
            f.write_text(",".join(s.MINUTE)+"\n"+"\n".join(rows))
            return import_minutes(self.db,f,cal,"2025-01-02T00:02+09:00")
        row = "2025-01-02,NIGHT,3F,C,2025-01-01T23:59+09:00,2025-01-02T00:00+09:00,101,102,100,101,1,trade,test,2025-01-02T00:02+09:00"
        self.assertEqual(run(row)["groups"][0]["unobserved"],2)
        self.assertEqual(run(row)["duplicate"],1)
        new = row.replace("T00:00","T00:01").replace("01-01T23:59","01-02T00:00")
        for bad in [row.replace(",1,trade",",2,trade"),row.replace("101","101.001"),row.replace("00:02","00:03")]:
            with self.assertRaises(ValueError):
                run(new,bad)
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM minute_bars").fetchone()[0],1)


    @patch("lab.sources.download")
    def test_indices(self,get):
        get.side_effect = [json.dumps(dict(StatisticSearch=dict(list_total_count=1,row=[dict(
            STAT_CODE="802Y001",ITEM_CODE1=code,TIME="20250102",DATA_VALUE="100",UNIT_NAME=unit)]))).encode()
            for code,unit in zip(s.INDEX.values(),["1980.01.04=100 ","1996.07.01=1000"])]
        self.assertEqual(s.fetch("indices",self.out,self.d,self.d)["missing"],{"KOSPI":0,"KOSDAQ":0})

    @patch("lab.sources.download")
    def test_kis_pending(self,get):
        cfg = self.root/"kis.json"
        cfg.write_text('{"ktb_verified":false}')
        with self.assertRaises(ValueError):
            s.fetch("kis",self.out,config=cfg)
        get.assert_not_called()
        os.environ.update(KIS_ACCESS_TOKEN="test",KIS_APP_KEY="test",KIS_APP_SECRET="test")
        cfg.write_text(json.dumps(dict(ktb_verified=True,product="10F",market="test",code="A",
                                       date=self.d,hour="120000",custtype="P")))
        get.return_value = json.dumps(dict(rt_cd="0",output1=dict(futs_shrn_iscd="A"),output2=[
            dict(stck_bsop_date=self.d,stck_cntg_hour="115900",futs_oprc=100,futs_hgpr=101,
                 futs_lwpr=99,futs_prpr=100,cntg_vol=3)])).encode()
        s.fetch("kis",self.root/"kis",config=cfg)
        row = s.read_csv(self.root/"kis"/"pending_minutes.csv")[0]
        self.assertEqual((row["available_at"],row["vendor_time"]),("","115900"))
