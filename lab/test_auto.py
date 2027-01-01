import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lab import auto
from lab.sources import Batch, curve


class Auto(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"KTB Lab"
        self.root.mkdir()
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.console = io.StringIO()
        self.enterContext(redirect_stdout(self.console))
        self.enterContext(redirect_stderr(self.console))
        self.fetch = self.enterContext(patch("lab.auto.fetch",side_effect=self.provider))
        self.opened = self.enterContext(patch("lab.auto.os.startfile",create=True))
        self.env = self.root.parent/".env.txt"
        self.token = "z"*20
        self.env.write_text("# ECOS\n# "+self.token+"\nFRED_API_KEY=fixture\nKIS_APP_KEY=ignored\n")

    def provider(self,kind,folder,start,end):
        self.assertNotIn("KIS_APP_KEY",os.environ)
        if kind == "fred":
            raise ValueError("response "+self.token)
        b = Batch(folder,kind)
        if kind == "ecos":
            dates = [str(date(2023,1,1)+timedelta(days=i)) for i in range(254)]
            panel = {d:{k:3+((i*i+i*j)%p)/1000 for j,(k,p) in
                        enumerate(zip(("2Y","3Y","5Y","10Y"),(31,37,41,43)))} for i,d in enumerate(dates)}
            curve(b,panel,("2Y","3Y","5Y","10Y"))
        else:
            b.save(status="REFERENCE_ONLY",observations=1,last=end)
        return b.meta

    def test_parent_config_and_optional_failure(self):
        def check_browser(page):
            self.assertNotIn("ECOS_API_KEY",os.environ)
            self.assertTrue(Path(page).exists())
            html = Path(page).read_text("utf8")
            self.assertIn("ECOS 일별 분석",html)
            self.assertNotIn("SYNTHETIC",html)
            self.assertIn("조회 실패",html)
            report = json.loads(Path(page).with_name("report.json").read_text())
            self.assertEqual(report["common_days"],254)
            self.assertEqual(report["sources"]["fred"]["status"],"failed")
            self.assertEqual(report["sources"]["fsc-pay"]["status"],"skipped")
        self.opened.side_effect = check_browser
        self.assertEqual(auto.main([],self.root),0)
        self.opened.assert_called_once()
        self.assertNotIn(self.token,self.console.getvalue())
        self.assertNotIn(self.token,"".join(f.read_text("utf8") for f in self.root.rglob("*") if f.is_file()))

    def test_root_priority_and_missing_ecos(self):
        (self.root/".env").write_text("FSC_API_KEY=fixture")
        self.assertEqual(auto.main([],self.root),1)
        self.fetch.assert_not_called()
        self.opened.assert_not_called()
        self.assertIn("ECOS_API_KEY",self.console.getvalue())

    def test_no_env(self):
        root = self.root/"empty"
        with patch("lab.launch.main") as demo:
            self.assertEqual(auto.main([],root),0)
            self.assertEqual(auto.main(["--require-data"],root),1)
            self.assertEqual(auto.main(["--env-file",str(root/"missing")],root),1)
            demo.assert_called_once()
        self.fetch.assert_not_called()

    def test_failed_ecos_never_opens_browser(self):
        self.fetch.side_effect = ValueError("untrusted error "+self.token)
        self.assertEqual(auto.main([],self.root),1)
        self.assertNotIn(self.token,self.console.getvalue())
        self.assertNotIn("ECOS_API_KEY",os.environ)
        self.opened.assert_not_called()

    def test_reuse_refresh_and_tampered_history(self):
        (self.root/".env.txt").write_text("ECOS_API_KEY=fixture")
        for expected, options in ((3,[]),(3,[]),(4,[]),(7,["--refresh"])):
            if expected==4:
                next(self.root.rglob("history.csv")).write_text("broken")
            self.assertEqual(auto.main(["--no-browser",*options],self.root),0)
            self.assertEqual(self.fetch.call_count,expected)
        self.opened.assert_not_called()
