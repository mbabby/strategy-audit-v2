import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import fill_audit
import forward
import research_export
import market
import research
import research_sources as origin
import research_view
import signal_evidence as proof
import source_review
import transport


SPEC=dict(kind="sma_state",fast=5,slow=20,lower=0,upper=0)
LOGIC="fast = close.rolling(5).mean()\nslow = close.rolling(20).mean()\nposition = fast > slow"


def archive(commit=b"a"*40):
    mem=io.BytesIO()
    with zipfile.ZipFile(mem,"w") as z:
        z.comment=commit
        z.writestr("demo/signal.py",LOGIC)
        z.writestr("demo/README.md","buy and sell")
        z.writestr("demo/../../pass.py","position = 100")
        z.writestr("demo/.private.py","position = 100")
        z.writestr("demo/unsafe.sh","exit 1")
    return mem.getvalue()


def decision():
    return dict(SPEC,reason="ok",scope="experiment",references=[
        dict(locator="signal.py",quote=x) for x in LOGIC.splitlines()])


class EvidenceTests(unittest.TestCase):
    def test_source_without_execution(self):
        with patch("subprocess.run") as command:
            doc=origin.github("alpha/demo",archive())
            command.assert_not_called()
        self.assertEqual(doc["revision"],"a"*40)
        self.assertEqual({b["locator"] for b in doc["blocks"]},{"signal.py","README.md"})
        with self.assertRaises(ValueError):
            origin.github("alpha/demo",archive(b"HEAD"))

    def test_only_whitelisted_ids(self):
        for key in ("../a","u/../x","a/..","u/test?query","a/.", "file:///tmp/foo"):
            self.assertFalse(origin.valid_repo(key))
        for key in ("2201.1234","../1234v1","2101.3456v1?x", "https://localhost"):
            self.assertFalse(origin.ARXIV.fullmatch(key))
        self.assertTrue(origin.ARXIV.fullmatch("1504.04254v1"))
        with self.assertRaises(ValueError):
            research.folder("../current")

    def test_no_notebook_output(self):
        raw=json.dumps({"cells":[{"cell_type":"code","source":["SMA = 5"],"outputs":["poison"]},
                                 {"cell_type":"markdown","source":["fake"]}]}).encode()
        self.assertEqual(origin.code_text("example.ipynb",raw),"SMA = 5")

    def test_source_anchor_tampering(self):
        doc=dict(origin.github("a/b",archive()),kind="github")
        self.assertEqual(proof.verify(doc,decision()),SPEC)
        for change in (dict(fast=7),dict(slow=19),dict(kind="unknown"),dict(fast=True)):
            with self.assertRaises(ValueError):
                proof.verify(doc,dict(decision(),**change))
        for key,value in [("locator","README.md"),("quote","fabricated positions")]:
            d=decision()
            d["references"][1][key]=value
            with self.assertRaises(ValueError):
                proof.verify(doc,d)

    def test_mixed_files_not_spliced(self):
        doc=dict(origin.github("a/b",archive()),kind="github")
        doc["blocks"].append(dict(category="code",locator="other.py",text="position = fast > slow"))
        d=decision()
        d["references"][-1]["locator"]="other.py"
        with self.assertRaises(ValueError):
            proof.verify(doc,d)
        d["references"].append(decision()["references"][-1])
        self.assertEqual(proof.verify(doc,d),SPEC)

    def test_secret_text_blocked(self):
        doc=dict(origin.github("a/b",archive()),kind="github")
        doc["blocks"][0]["text"]+="\napi_key = '"+("x"*30)+"'"
        with patch("signal_evidence.read_model") as model:
            result=source_review.review(doc)
            self.assertEqual(result["status"],"skip")
            model.assert_not_called()

    def test_no_inferred_claims(self):
        doc=dict(origin.github("a/b",archive()),kind="github")
        with patch("audit.publish") as publish:
            self.assertFalse(source_review.strict(doc)["called"])
            publish.assert_not_called()

    def test_arguments(self):
        for args in [("github",12,13,1),("paper",1,1,True),("url",1,1,1),("paper",55,2,1)]:
            with self.assertRaises(ValueError):
                research.validate(*args)

    def test_paper_locator(self):
        doc=dict(kind="paper",blocks=[dict(category="page",locator="5",text=LOGIC)])
        d=decision()
        for ref in d["references"]:
            ref["locator"]="5"
        self.assertEqual(proof.verify(doc,d),SPEC)
        d["references"][0]["locator"]="2"
        with self.assertRaises(ValueError):
            proof.verify(doc,d)

    def test_offline_batch_and_modified_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            doc=dict(origin.github("a/b",archive()),kind="github",key="a/b",sha256="f"*64)
            digest=doc["sha256"]
            research.save(base/(digest+".json"),doc)
            research.save(base/"github.json",[dict(kind="github",key="a/b",doc=digest)])
            research.freeze(base,{"github":1})
            result=dict(fingerprint=source_review.fingerprint(doc),status="verified",reason="ok",
                        decision=decision(),strict=dict(status="skip"))
            research.save(base/(digest+".review.json"),result)
            with patch.dict(transport.PROTOCOL,{"basket":[["spot","BTCUSDT"]]}):
                research.freeze(base,{"github":1})
                item=research.seal(base)
                self.assertEqual(research.verify(base),item)
                self.assertEqual(len(item["experiments"]),1)
                self.assertIn("test",item["experiments"][0])
                self.assertFalse(list(base.glob("*/manifest.json")))
                research.save(base/(digest+".json"),{})
                with self.assertRaises(ValueError):
                    research.verify(base)

    def test_dedup_and_multiplicity(self):
        d=dict(rows=[],cases=[],specs={"x":SPEC},experiments=[
            dict(id="x",symbol="A",venue="us",p=.04,edge=.1),
            dict(id="x",symbol="B",venue="us",error="missing")])
        overall=research_view.combined([d,d])
        self.assertEqual(overall["summary"]["experiments"],2)
        self.assertEqual(overall["experiments"][0]["adjusted"],.08)

    def test_author_equity_distinguishes_costs(self):
        prices={"2020-01-01":100,"2020-01-02":110,"2020-01-03":105}
        ref=[("2020-01-02",110.11,"2020-01-03",104.9)]
        result=fill_audit.compare(prices,ref,1,2,.0003,.001)
        self.assertTrue(result["exact"])
        self.assertLess(result["with_slippage"],result["fees_only"])
        self.assertAlmostEqual(result["fees_only"],105/110*(1-.0003)**2-1)
        with self.assertRaises(ValueError):
            fill_audit.author_rows("买入日期,买入价格,卖出日期,卖出价格\n2020-01-02,4,2019-01-01,3")

    def test_decimal_reconstruction_detects_drift(self):
        bars=[market.DailyBar("day"+str(i),10.,11.,None,11.,10.,1.,10.,11.) for i in range(4)]
        s=dict(entries=[True,False,False,False],exits=[False,True,False,False])
        with self.assertRaises(ValueError):
            transport.check_ledger(bars,s,1,4,10,False,dict(total=0,trades=1),[])

    def test_forward_registry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(forward,"ROOT",Path(tmp)), \
                patch.object(forward,"BOOK",Path(tmp)/"registry.json"), \
                patch("research_export.verified",return_value={"specs":{"x":SPEC}}), \
                patch("forward.day_bar") as get:
            info=forward.register()
            with self.assertRaises(ValueError):
                forward.register()
            self.assertEqual(info,forward.load())
            self.assertEqual(forward.refresh()["results"],[])
            get.assert_not_called()
            row=research.read(forward.BOOK)
            row["info"]["cost"]=0
            research.save(forward.BOOK,row)
            with self.assertRaises(ValueError):
                forward.load()

    def test_verified_archive_day(self):
        d=forward.date(2026,1,1)
        t=1767225600000000
        buff=io.BytesIO()
        with zipfile.ZipFile(buff,"w") as z:
            z.writestr("quote.csv",f"{t},10,12,9,11,25")
        raw=buff.getvalue()
        with tempfile.TemporaryDirectory() as tmp,patch.object(forward,"ROOT",Path(tmp)), \
                patch("research_sources.download",side_effect=[raw,market.sha(raw).encode()]):
            self.assertEqual(forward.day_bar("BTCUSDT",d).close,11)
            self.assertEqual(forward.day_bar("BTCUSDT",d).time[:10],"2026-01-01")

    def test_spreadsheet_formula_guard(self):
        self.assertEqual(research_export.cell(" =1+1"),"' =1+1")
        self.assertEqual(research_export.cell(-2),-2)

    def test_reproducible_bootstrap(self):
        points=[(str(i),1.,1.) for i in range(100)]
        self.assertEqual(transport.bootstrap(points,"fixed"),1.)
        points[-1]=("99",1.2,1.)
        self.assertEqual(transport.bootstrap(points,"fixed"),transport.bootstrap(points,"fixed"))
