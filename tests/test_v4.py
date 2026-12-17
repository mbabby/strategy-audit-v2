"""Controls for the strict publication boundary, independent of model availability."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit
import engine
import extract
import market
import screening
import server


class StrictResearch(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs=Path(tmp.name)
        guard=patch.object(audit,"RUNS",self.logs)
        guard.start()
        self.addCleanup(guard.stop)
        self.article=(audit.BASE/"examples/demo.txt").read_text().strip()
        self.plan=json.loads((audit.BASE/"examples/demo.json").read_text())
        self.r=self.plan["rules"][0]

    def publish(self):
        return audit.publish(self.article,"text",self.plan,"测试")

    def skipped(self,folder):
        self.assertEqual(list(folder.iterdir()),[folder/"skip.json"])
        result=audit.outcome(folder)
        self.assertEqual(result["status"],"已跳过")
        self.assertEqual(result["kept"],0)
        self.assertFalse(list(server.history()))
        return result["reasons"][0]["phase"]

    def test_no_proof_no_snapshot_read(self):
        with patch("audit.load",side_effect=AssertionError("must not load")):
            for key in self.r["proof"]:
                if key=="blockers":continue
                old=self.r["proof"][key]
                self.r["proof"][key]=[]
                self.assertEqual(self.skipped(self.publish()),"evidence")
                self.r["proof"][key]=old

    def test_invalid_fields_or_misattributed_numbers_skip_before_simulation(self):
        initial=copy.deepcopy(self.r)
        with patch("audit.study",side_effect=AssertionError("unexpected study")):
            for delta in (dict(claim_pct=-999),dict(claim_trades=-1),dict(claim_trades=2024),
                          dict(inferred_dates=True),dict(fee_bps=-1),dict(fee_bps=20),
                          dict(funding="exclude"),dict(market="unspecified"),
                          dict(symbol="ETHUSDT"),dict(interval="4h"),dict(start="2024-01-02"),
                          dict(evidence="虚构条件"),dict(claim_evidence=["伪造收益"])):
                with self.subTest(change=delta):
                    self.plan["rules"]=[dict(initial,**delta)]
                    self.skipped(self.publish())

    def test_claim_context_and_sign(self):
        for quote in ["累计收益 −53.1016%，479 天，交易共 24 笔",
                      "年化收益 −53.1016%，平仓479笔",
                      "累计收益 +53.1016%，平仓479笔",
                      "胜率 10%，最大回撤 −53.1016%，交易 479 笔，净收益 5%"]:
            with self.assertRaises(screening.Skip):
                screening.primary_claim(dict(self.r,claim_evidence=[quote]))
        with self.assertRaises(screening.Skip):
            screening.primary_claim(dict(self.r,claim_evidence=["Net return 10% 20% Trades 30 closed 50 closed"],
                                          claim_pct=10,claim_trades=50))

    def test_missing_prices_do_not_fall_back_to_shorter_window(self):
        bars,sha=market.load("BTCUSDT")
        broken=[b for b in bars if b.time!="2024-09-09 09:00:00"]
        with patch("audit.load",return_value=(broken,sha)),patch("engine.simulate") as simulated:
            self.assertEqual(self.skipped(self.publish()),"data")
            simulated.assert_not_called()
        with patch("audit.load",side_effect=ValueError("hash mismatch")):
            self.assertEqual(self.skipped(self.publish()),"data")

    def test_mismatch_stops_after_one_simulation(self):
        self.r["claim_trades"]=478
        self.r["claim_evidence"]=["累计净收益 −53.1016%，平仓 478 笔。"]
        self.article=self.article.replace("479","478")
        with patch("engine.simulate",wraps=engine.simulate) as simulate,patch("engine.diagnose") as diagnostics:
            self.assertEqual(self.skipped(self.publish()),"comparison")
            self.assertEqual(simulate.call_count,1)
            diagnostics.assert_not_called()

    def test_comparison_boundary_and_zero_trades(self):
        for total,count in [(.11,10),(.09,10),(.10,9),(.10,0)]:
            with self.assertRaises(screening.Skip):
                screening.compare(dict(claim_pct=10,claim_trades=10),dict(total=total,trades=count))
        screening.compare(dict(claim_pct=10,claim_trades=10),dict(total=.109999,trades=10))

    def test_one_bad_sibling_does_not_erase_the_match(self):
        self.plan["rules"]=[dict(self.r,market="unspecified",name="无市场"),
                            dict(self.r,evidence="不在原文的引用"),self.r]
        folder=self.publish()
        result=audit.outcome(folder)
        self.assertEqual(result["kept"],1)
        self.assertFalse((folder/"trades-1.csv").exists())
        self.assertTrue((folder/"trades-2.csv").exists())
        self.assertEqual(len(list(server.history())),1)
        rs=json.loads((folder/"results.json").read_text())
        self.assertNotIn("robustness",rs[0])
        self.assertFalse(rs[1]["replication"]["fills_verified"])
        self.assertNotIn("score",rs[1])
        self.assertEqual(len(rs[1]["robustness"]["items"]),5)
        self.assertNotIn("无市场",(folder/"report.html").read_text())
        audit.verify(folder)

    def test_unattended_batch_continues_on_bad_input(self):
        with patch("audit.extract",side_effect=[dict(rules=[],issues=["未披露"]),self.plan]):
            rows=list(audit.batch(["文章不含任何交易规则和具体披露","x",self.article]))
        self.assertEqual([r["status"] for r in rows],["已跳过","运行失败","汇总接近"])
        self.assertNotIn("report",rows[0])

    def test_no_date_override(self):
        with self.assertRaises(ValueError):
            audit.publish(self.article,"text",self.plan,"测试",{"start":"2024-03-01"})
