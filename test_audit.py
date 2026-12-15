import csv
import json
import math
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import audit
import engine
import extract
import market
from market import Bar


class Execution(unittest.TestCase):
    def test_next_open_and_charges(self):
        bars = [Bar("a", 50, 80), Bar("b", 100, 108, .03), Bar("c", 110, 120, .01), Bar("d", 90, 90)]
        for side, sign in (("long", 1), ("short", -1)):
            stats, trades, _ = engine.simulate(bars, dict(hold=1, side=side),
                                               [True, False, False, False], [False]*4, 0, 4, 10)
            self.assertEqual(len(trades), 1)
            self.assertEqual((trades[0]["entry"], trades[0]["exit"]), ("b", "c"))
            self.assertAlmostEqual(stats["total"], sign * (.10 - .011) - .0021)

    def test_no_prior_split_signal_or_open_tail(self):
        bars = [Bar(str(i), 100, 100) for i in range(7)]
        _, trades, _ = engine.simulate(bars, dict(hold=20, side="long"),
                                       [True]*7, [False]*7, 3, 7, 10)
        self.assertEqual((trades[0]["entry"], trades[0]["exit"]), ("4", "6"))
        self.assertEqual(trades[0]["reason"], "boundary")

    def test_funding_history_excludes_current(self):
        bars = [Bar(str(i), 100, 100, rate) for i, rate in enumerate([.01,.01,.01,.02,None])]
        values = list(engine.rate_gap(bars, 1))
        self.assertEqual(values[:3], [None]*3)
        self.assertAlmostEqual(values[3], .01)
        self.assertEqual(values[3], values[4])

    def test_indicators_ignore_future_prices(self):
        bars = [Bar(str(i), i, i) for i in [1, 2, 4, 3, 5]]
        for kind, expected in [("breakout", .25), ("return", .25), ("sma_gap", 0), ("rsi", 200/3)]:
            rule = dict(indicator=kind, period=2, other=2)
            result = list(engine.indicator(bars, rule))
            self.assertAlmostEqual(result[-1], expected)
            self.assertEqual(result[:-1], list(engine.indicator(bars[:-1], rule)))


    def test_cross_is_an_event(self):
        cond = dict(indicator="sma_gap", period=1, other=2, op="cross_up", value=0)
        prices = [5, 4, 4, 5, 6, 7, 6]
        bars = [Bar(str(i), p, p) for i,p in enumerate(prices)]
        self.assertEqual(engine.signals(bars, [cond]), [False]*3 + [True] + [False]*3)
        self.assertFalse(engine.triggered(None, 5, cond))
        self.assertTrue(engine.triggered(0, -1, dict(cond, op="cross_down")))

    def test_filters_and_indicators(self):
        prices = [2, 4, 2, 4, 5]
        bars = [Bar(str(i), p, p, None, p+1, p-1, 3) for i,p in enumerate(prices)]
        def values(kind):
            return list(engine.indicator(bars, dict(indicator=kind,period=2,other=0)))
        self.assertAlmostEqual(values("wilder")[-1], 100*1.25/1.5)
        self.assertAlmostEqual(values("rsi")[-1], 100)
        self.assertEqual(values("bb_z")[-1],1)
        self.assertAlmostEqual(values("atr")[1],2.5)
        self.assertEqual(engine.smooth([1,3,5],2,2/3),[None,2,4])

    def test_utc_aggregation_no_early_signal(self):
        bars = [Bar(f"2025-10-01 {i:02}:00:00", 2, i+1, None, i+2, 1, 3) for i in range(12)]
        frames = engine.aggregate(bars,4)
        self.assertEqual(frames[1], [3,7,11])
        self.assertEqual(frames[0][1].volume,12)
        cond = dict(indicator="return",period=1,other=0,op=">",value=0)
        flags = engine.signals(bars,[cond],frames)
        self.assertEqual([i for i,v in enumerate(flags) if v],[7,11])

    def test_sequential_entry_and_gap_stop(self):
        bars = [Bar(str(i),100,100,None,105,99,1) for i in range(6)]
        bars[3] = Bar("3",90,92,None,98,88,2)
        rule = dict(side="long", hold=10, stop_pct=.05, size=.5)
        stats,trades,_ = engine.simulate(bars,rule,[True,True,False,False,False,False],
                                         [False]*6,0,6,0,setup=[True]+[False]*5)
        self.assertEqual(trades[0]["entry"], "2")
        self.assertEqual(trades[0]["exit_px"],90)
        self.assertAlmostEqual(stats["total"],-.05)

    def test_exit_before_settlement(self):
        bars = [Bar(str(i),100,101,.01) for i in range(4)]
        stats,trades,_ = engine.simulate(bars, dict(side="long",hold=1,before_funding=True),
                                         [True,False,False,False],[False]*4,0,4,0)
        self.assertEqual(trades[0]["funding"],0)
        self.assertAlmostEqual(stats["total"],.01)


class Research(unittest.TestCase):
    def setUp(self):
        example = market.BASE / "examples"
        self.article = (example/"article.txt").read_text()
        self.plan = json.loads((example/"plan.json").read_text())

    def test_reject_unverified_rules(self):
        for invalid in (dict(hold=-1), dict(symbol="../../path"), dict(evidence="invented"), dict(code="x")):
            rule = dict(self.plan["rules"][0], **invalid)
            with self.assertRaises(ValueError):
                extract.validate(dict(rules=[rule], issues=[]), self.article)

    def test_x_article_includes_code(self):
        content = {"blocks":[{"text":"一段策略文章。","entityRanges":[{"key":2}]}],
                   "entityMap":[{"key":"2","value":{"data":{"markdown":"sample.rule()"}}}]}
        post = {"id":"123", "article":{"content":content, "title":"标题"}}
        with patch("extract.fetch", return_value=json.dumps({"tweet":post})):
            _, article = extract.read_article("https://x.com/example/status/123?s=12")
        self.assertIn("sample.rule()", article)

    def test_unsupported_rule_skips_without_report(self):
        with tempfile.TemporaryDirectory() as tmp, patch("audit.RUNS", Path(tmp)):
            plan = dict(rules=[], issues=["<script>bad()</script>"])
            with patch("audit.extract", return_value=plan):
                path = audit.run("这是无法回测的非交易文章。")
            self.assertEqual([p.name for p in path.iterdir()],["skip.json"])
            self.assertEqual(audit.outcome(path)["status"],"已跳过")

    def test_invalid_time_and_price(self):
        for utc, price in [("2021-01-01 01:00:00", "100"), ("2021-01-01 00:00:00", "nan")]:
            with self.assertRaisesRegex(ValueError, "行情缺口|价格异常"):
                market.parse(f"utc_hour,open,close,funding\n{utc},{price},100,0\n".encode())

    def test_website_text_and_private_hosts(self):
        import webtext
        html = webtext.Article()
        html.feed("<nav>junk</nav><article>"+"可读正文"*100+"<script>unsafe</script></article>")
        self.assertEqual(html.text(),"可读正文"*100)
        with self.assertRaises(ValueError):
            webtext.public_article("https://127.0.0.1/")

    def test_daily_replay_with_funding(self):
        rule = extract.upgrade(self.plan["rules"][1])
        rule.update(start="2021-01-21",end="2026-11-01",interval="1d",funding="exclude",fee_bps=10,
                    claim_pct=365.1,claim_trades=61,claim_evidence=["+365.1% / 61 trades"])
        rule["exit"][0]["op"]="<"
        result, _, _ = engine.study(rule, market.load("BTCUSDT")[0])
        self.assertEqual(result["status"],"汇总接近")
        self.assertEqual(result["count_delta"],0)
        actual, standard = result["results"]["base"][:2]
        self.assertAlmostEqual(actual["total"],3.65589,places=4)
        self.assertAlmostEqual(standard["total"],1.9497,places=4)

    def test_secondary_market(self):
        bars, _ = market.load("ETHUSDT")
        self.assertEqual(len(bars), 56256)
        stats, _, _ = engine.study(self.plan["rules"][1], bars)
        self.assertGreater(stats["test"]["trades"], 0)

    def test_offline_replay_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp, patch("audit.RUNS", Path(tmp)):
            folder = audit.demo()
            results = json.loads((folder/"results.json").read_text())
            funding, _, _=engine.study(self.plan["rules"][0],market.load("BTCUSDT")[0])
            self.assertEqual(funding["test"]["trades"],0)
            self.assertEqual(funding["results"]["365 天 >="][-1]["trades"],9)
            with (folder/"trades-1.csv").open() as fp:
                rows = [row for row in csv.DictReader(fp) if row["split"] == "test"]
            net = math.prod(1 + float(t["net"]) for t in rows) - 1
            self.assertAlmostEqual(net, results[0]["test"]["total"])
            self.assertEqual(results[0]["results"]["base"][0]["trades"],479)
            with zipfile.ZipFile(folder/"review.zip") as bundle:
                self.assertIsNone(bundle.testzip())
            audit.verify(folder)
            (folder/"results.json").write_text("[]")
            with self.assertRaises(ValueError):
                audit.verify(folder)
