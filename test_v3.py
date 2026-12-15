import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import audit
import diagnostics
import engine
import extract
import reconcile
from market import Bar


def bars(values):
    return [Bar(f"2025-01-{i//24+1:02} {i%24:02}:00:00", p, p, None, p+1, p-1, 3)
            for i,p in enumerate(values)]


def condition(name, n=2, other=0, op=">", value=0):
    return dict(indicator=name, period=n, other=other, op=op, value=value)


def example(**values):
    raw = json.loads(Path(__file__).with_name("examples").joinpath("plan.json").read_text())
    rule=extract.upgrade(raw["rules"][1])
    rule.update(fee_bps=10,funding="include")
    return dict(rule, **values)


class V3Execution(unittest.TestCase):
    def test_extremes_exclude_current_and_no_future(self):
        seq = bars([7, 5, 3, 8, 4, 2])
        low = list(engine.indicator(seq, condition("low_breakout")))
        self.assertEqual(low[:2], [None, None])
        self.assertAlmostEqual(low[2], 3/4-1)
        self.assertAlmostEqual(low[-1], 2/3-1)
        for name, other in [("low_breakout",0), ("ema_atr",2), ("dema_gap",0),
                            ("wilder_min",2), ("wilder_max",2)]:
            c = condition(name, other=other)
            entire = list(engine.indicator(seq, c))
            self.assertEqual(entire[:-1], list(engine.indicator(seq[:-1], c)))
            self.assertEqual(len(entire), len(seq))

    def test_rolling_rsi_requires_complete_window(self):
        seq = bars([10, 11, 12, 10, 12])
        def series(kind):
            return list(engine.indicator(seq, condition(kind, other=2)))
        self.assertEqual(series("wilder_min")[:3], [None]*3)
        self.assertEqual(series("wilder_max")[3], 100)
        self.assertAlmostEqual(series("wilder_min")[3], 100/3)
        self.assertAlmostEqual(series("wilder_max")[4], 100*1.25/1.75)
        self.assertEqual(list(engine.indicator(seq[:1], condition("dema_gap"))), [None])

    def test_dema_and_atr(self):
        seq = bars([2,4,6,8])
        self.assertEqual(list(engine.indicator(seq, condition("dema_gap"))), [None, None, 0, 0])
        self.assertAlmostEqual(list(engine.indicator(seq, condition("ema_atr",other=2)))[1], 1/2.5)

    def test_reversal_charges_both_legs_and_funding(self):
        seq = bars([100,100,110,99,100])
        seq[2] = seq[2]._replace(rate=.01)
        seq[3] = seq[3]._replace(rate=.01)
        stats, legs, _ = engine.simulate(seq, dict(side="both",hold=0), [1,0,1,0,0],
                                        [0,1,0,0,0], 0,5,10)
        self.assertEqual([leg["side"] for leg in legs], ["long","short","long"])
        self.assertEqual(legs[0]["exit"],legs[1]["entry"])
        self.assertEqual(legs[1]["reason"], "reverse")
        self.assertAlmostEqual(legs[0]["net"],.1-.011-.0021)
        self.assertAlmostEqual(legs[1]["net"],.1+.009-.0019)
        self.assertEqual(stats["trades"],3)
        with self.assertRaisesRegex(ValueError, "冲突"):
            engine.simulate(seq, dict(side="both",hold=0), [1]*5,[1]*5,0,5,10)

    def test_trailing_previous_hour_and_gap(self):
        seq = bars([100,100,110,90,90])
        seq[1] = seq[1]._replace(high=120,low=96)
        seq[2] = seq[2]._replace(high=111,low=109)
        _,legs,_ = engine.simulate(seq,dict(side="long",hold=0,trailing_pct=.1),
                                   [1,0,0,0,0],[0]*5,0,5,0)
        self.assertEqual(legs[0]["exit"],seq[3].time)
        self.assertEqual(legs[0]["exit_px"],90)
        self.assertEqual(legs[0]["reason"],"trailing")
        seq = bars([100,100,90,93,100])
        seq[1] = seq[1]._replace(low=85)
        _,legs,_ = engine.simulate(seq,dict(side="short",hold=0,trailing_pct=.1),
                                   [1,0,0,0,0],[0]*5,0,5,0)
        self.assertAlmostEqual(legs[0]["exit_px"],93.5)

    def test_rebound_resets_only_after_purchase(self):
        seq=bars([100,90,91,93,100,80,90,100])
        _,legs,_ = engine.simulate(seq,dict(side="long",hold=1,rebound_pct=.01),
                                   [0]*8,[0]*8,0,8,0,setup=[1,0,0,0,0,0,0,0])
        self.assertEqual(len(legs),1)
        self.assertEqual(legs[0]["entry_px"],93)
        _,legs,_ = engine.simulate(seq,dict(side="long",hold=1,rebound_pct=.01),
                                   [0]*8,[0]*8,1,8,0,setup=[1,0,0,0,0,0,0,0])
        self.assertFalse(legs)

    def test_reject_invalid_variants(self):
        for changes in [dict(side="both",market="spot"),dict(side="both",hold=10),
                        dict(trailing_pct=1),dict(rebound_pct=.1), dict(claim_evidence=["不存在"]),
                        dict(entry=[condition("ema_atr", 20, 0)])]:
            rule = example(**changes)
            with self.assertRaises(ValueError):
                extract.validate(dict(rules=[rule],issues=[]),rule["evidence"])
        self.assertEqual(engine.settings(example(side="both",market="unspecified")), "perp")


class Diagnostics(unittest.TestCase):
    def test_reuse_exact_text_and_settings_without_model(self):
        article = (audit.BASE/"examples/demo.txt").read_text().strip()
        plan = json.loads((audit.BASE/"examples/demo.json").read_text())
        with tempfile.TemporaryDirectory() as d, patch("audit.RUNS", Path(d)):
            with patch("audit.extract",return_value=plan) as parser:
                first = audit.run(article)
                second = audit.run(article)
                self.assertNotEqual(first,second)
                self.assertEqual(parser.call_count,1)
                self.assertIn(first.name,json.loads((second/"manifest.json").read_text())["parser"])
                self.assertIsNone(audit.prior_plan(article,"https://example.org/a"))
                audit.verify(second)
                audit.run(article+"新增段落")
                self.assertEqual(parser.call_count,2)
                audit.run(article,fresh=True)
                self.assertEqual(parser.call_count,3)

    def test_ignore_tampered_or_stale_prior_plan(self):
        article = (audit.BASE/"examples/demo.txt").read_text().strip()
        plan = json.loads((audit.BASE/"examples/demo.json").read_text())
        with tempfile.TemporaryDirectory() as d, patch("audit.RUNS",Path(d)):
            with patch("audit.extract",return_value=plan) as parser:
                first=audit.run(article)
                with patch("audit.PROMPT","changed"):
                    self.assertIsNone(audit.prior_plan(article,"text"))
                (first/"plan.json").write_text('{"rules":[],"issues":["changed"]}')
                self.assertIsNone(audit.prior_plan(article,"text"))
                audit.run(article)
                self.assertEqual(parser.call_count,2)

    def test_numeric_evidence_is_signed_and_anchored(self):
        r = example(claim_pct=-12.5,claim_trades=12,claim_evidence=["Return +12.5% on 112 trades"])
        self.assertEqual(diagnostics.claim_checks(r),dict(percent=False,trades=False))
        r.update(claim_evidence=["Return −12.5% on 12 trades"])
        self.assertTrue(all(diagnostics.claim_checks(r).values()))
        r.update(claim_evidence=["12% win rate"])
        self.assertFalse(any(diagnostics.claim_checks(r).values()))

    def test_parameter_probe_links_exits_without_modifying_source(self):
        r = example()
        before = json.dumps(r)
        variants = list(diagnostics.perturbations(r))
        self.assertEqual([v["entry"][0]["other"] for _,v in variants], [40,60])
        self.assertEqual([v["exit"][0]["other"] for _,v in variants], [40,60])
        self.assertEqual(json.dumps(r),before)

    def test_replay_with_probes_does_not_change_baseline(self):
        seq = bars([100,101,100,102,101,102,104,102]*30)
        r = example(start="2025-01-02",end="2025-01-10", entry=[condition("wilder",3,0,"<",50)],
                    exit=[condition("wilder",3,0,">",65)])
        before, trades, _ = engine.study(r,seq)
        actual = before["results"]["base"][0]
        r.update(claim_pct=actual["total"]*100,claim_trades=actual["trades"])
        after, second, _ = engine.study(r,seq)
        self.assertEqual(trades, second)
        self.assertEqual(before["results"],after["results"])
        self.assertEqual(after["status"],"缺原文对照")
        self.assertGreaterEqual(len(after["probes"]),5)
        self.assertEqual(after["probes"][0]["first_change"]["field"],"net")
        self.assertEqual(after["probes"][0]["count_gap"],0)
        self.assertLessEqual(after["score"]["points"],39)
        r.update(claim_evidence=[f"{actual['total']*100}% / {actual['trades']} trades"])
        self.assertEqual(engine.study(r,seq)[0]["status"],"汇总接近")
        self.assertEqual(engine.study(dict(r,inferred_dates=True),seq)[0]["status"],"情景回测")

    def test_score_caps_and_no_trade(self):
        r = example(claim_pct=10,claim_trades=120,claim_evidence=["10% / 120 trades"])
        def score(n, status="汇总接近"):
            row = dict(trades=n,total=.1,ex_best=.05)
            results = dict(base=[dict(row,split=s,bps=b) for s,b in [
                ("article",10),("standard",10),("train",10),("test",10),("test",20)]])
            return diagnostics.score(status,r,results,[row,row])["points"]
        self.assertIsNone(score(0))
        self.assertEqual(score(1),39)
        self.assertEqual(score(99),59)
        self.assertEqual(score(100),100)
        self.assertEqual(score(100,"复现有差异"),59)

    def test_first_difference_is_not_a_best_fit(self):
        a=dict(entry="a",exit="b",net=.2)
        b=dict(entry="b",exit="c",net=.1)
        self.assertIsNone(diagnostics.difference([a],[a]))
        self.assertEqual(diagnostics.difference([a,b],[a])["number"],2)
        self.assertEqual(diagnostics.difference([a,b],[a,dict(b,net=.2)])["field"],"net")

    def test_reference_csv_missing_tail_and_changed_price(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref=root/"reference.csv"
            fields="side,entry,exit,entry_px,exit_px"
            first="long,2025-01-01 00:00:00,2025-01-02 00:00:00,100,105"
            next_row="short,2025-01-02 00:00:00,2025-01-03 00:00:00,105,101"
            (root/"trades-1.csv").write_text("variant,split,reason,"+fields+"\nbase,article,reverse,"+first+
                "\nbase,article,mark,"+next_row+"\nbase,standard,signal,"+first+"\n")
            ref.write_text(fields+"\n"+first+"\n")
            self.assertIsNone(reconcile.compare(root,ref,1)["first_difference"])
            ref.write_text(fields+"\n"+first+"\n"+next_row+"\n")
            self.assertEqual(reconcile.compare(root,ref,1)["matched_prefix"],1)
            ref.write_text(fields+"\n"+first.replace(",105",",103")+"\n")
            diff=reconcile.compare(root,ref,1)["first_difference"]
            self.assertEqual(diff["changes"]["exit_px"],dict(local=105,reference=103))
            ref.write_text(fields+"\n"+first.replace(",105",",nan")+"\n")
            with self.assertRaises(ValueError):
                reconcile.compare(root,ref,1)

    def test_report_and_offline_verification(self):
        with tempfile.TemporaryDirectory() as d, patch("audit.RUNS",Path(d)):
            r=example(evidence="移动止损示例", trailing_pct=.05, claim_pct=5, claim_trades=50,
                      claim_evidence=["5% <script> 50 trades"], start="2024-05-01", end="2024-06-01")
            folder=audit.publish("移动止损示例 5% <script> 50 trades","text",dict(rules=[r],issues=[]),"测试")
            self.assertEqual(audit.outcome(folder)["status"],"已跳过")
            plan=json.loads((audit.BASE/"examples/demo.json").read_text())
            plan["issues"].append("<script>bad()</script>")
            folder=audit.publish((audit.BASE/"examples/demo.txt").read_text(),"text",plan,"测试")
            html=(folder/"report.html").read_text()
            self.assertIn("差异诊断",html)
            self.assertNotIn("<script>",html)
            self.assertIn("收益稳健性",html)
            self.assertEqual(json.loads((folder/"manifest.json").read_text())["version"],4)
            audit.verify(folder)
