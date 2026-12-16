import json
import io
import zipfile
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit
import engine
import market
import library
import screening
import discovery
import sources
import validation

ANCHORS = "Binance BTC/USDT spot 1h 2024-01-01 to 2024-12-31. Net return 4%, 110 closed trades. Fee 0.1%."


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        guard = patch.object(audit, "RUNS", Path(tmp.name))
        guard.start()
        self.addCleanup(guard.stop)

    def test_index_only_uses_expected_urls(self):
        xml = '<urlset xmlns="https://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(
            '<url><loc>https://' + domain + '/blog/btc-rsi-backtest</loc></url>'
            for domain in ['www.seekalgo.com', 'localhost', 'www.seekalgo.com@host']) + '</urlset>'
        with patch("sources.index", return_value=xml.encode()):
            self.assertEqual(sources.website("www.seekalgo.com"), ['https://www.seekalgo.com/blog/btc-rsi-backtest'])
        with patch("sources.index", return_value=b'<!DOCTYPE bad>'):
            with self.assertRaises(ValueError):
                sources.website("www.seekalgo.com")
        data = {"items":[{"full_name":n} for n in ["abc/xyz", "x/../foo", "x/y?z", "mbabby/strategy-audit-v2"]]}
        with patch("sources.index", return_value=json.dumps(data).encode()):
            self.assertEqual(sources.github("q",1), ["https://raw.githubusercontent.com/abc/xyz/HEAD/README.md"])

    def test_paper_prioritization_does_not_use_return_magnitude(self):
        a = sources.evidence(ANCHORS)
        self.assertFalse(a[0])
        self.assertEqual(a, sources.evidence(ANCHORS.replace("4%", "-94%")))
        self.assertIn("两个完整日期", sources.evidence(ANCHORS.replace("2024-12-31","2024-12"))[0])
        self.assertIn("资金费口径", sources.evidence(ANCHORS.replace("spot","perpetual"))[0])

    def test_limits(self):
        for args in [(201,5,1),(0,0,1),(True,1,1),(1,-1,3),(1,31,2),(1,0,21)]:
            with self.assertRaises(ValueError):
                discovery.run(*args)

    def test_prefilter_rejects_only_fully_uncovered_tables(self):
        single = "BTCUSDT (spot, Binance)"
        bad, good = "2016-01-01 to 2025-01-01", "2020-01-01 to 2025-03-01"
        self.assertIsNone(sources.coverage_gap(f"Instrument {single}\nTested window {good}"))
        self.assertTrue(sources.coverage_gap(f"Instrument {single}\nTested window {bad}"))
        self.assertIsNone(sources.coverage_gap(f"Instrument {single} {single}\nTested window {bad} {good}"))
        self.assertIsNone(sources.coverage_gap(f"Instrument {single}\nTested window {bad} and another period"))
        self.assertTrue(sources.evidence(ANCHORS.replace("110 closed trades","number of trades"))[0])

    def test_queue_budget_duplicates_errors_and_continuation(self):
        articles = dict(a=ANCHORS, b=ANCHORS, c="unusable", d=ANCHORS+" trades.csv", e=ANCHORS+" RSI")
        with patch("sources.catalog", return_value=(["a","b","c","d","e","f"],[])), \
                patch("audit.read_article", side_effect=lambda url:(url,articles[url])), \
                patch("audit.extract",return_value=dict(rules=[],issues=["缺少退出规则"])) as model:
            first = discovery.run(10,1)
            model.assert_called_once_with(articles["d"])
            self.assertEqual(first["summary"]["counts"], dict(skip=2, error=1, duplicate=1, deferred=2))
            self.assertEqual(discovery.latest(), first)
            second = discovery.run(10,3)
            self.assertEqual([r["url"] for r in second["rows"]],["a","e","f"])
            self.assertEqual(model.call_count,3)
            self.assertEqual(second["summary"]["counts"],dict(skip=2,error=1))
            overall = discovery.overview(list(discovery.history()))
            self.assertEqual(overall["selected"],6)
            self.assertEqual(overall["summary"]["counts"],dict(skip=4,duplicate=1,error=1))

    def test_positive_path_and_no_model_for_missing_evidence(self):
        article = (audit.BASE / "examples/demo.txt").read_text().split("\n", 1)[1]
        plan = json.loads((audit.BASE / "examples/demo.json").read_text())
        with patch("sources.catalog",return_value=(["irrelevant","article"],[])), \
                patch("audit.read_article",side_effect=lambda u:(u,article if u=="article" else "Binance")), \
                patch("audit.extract",return_value=plan) as model:
            result = discovery.run(2,2)
            model.assert_called_once_with(article)
            self.assertEqual(result["summary"]["accepted"],1)
            self.assertEqual(result["summary"]["quality"],0)
            key = next(r["run"] for r in result["rows"] if r.get("run"))
            path = audit.RUNS/key
            with zipfile.ZipFile(io.BytesIO(library.complete_bundle(path))) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertEqual(json.loads(bundle.read("validation.json")), validation.repeat(path))
                self.assertIn("snapshots/ETHUSDT.csv.gz", bundle.namelist())
            with zipfile.ZipFile(path/"review.zip") as original:
                self.assertNotIn("validation.json", original.namelist())
            self.assertEqual(discovery.run(2,2)["selected"],0)
            self.assertEqual(model.call_count,1)

    def test_partition(self):
        spans=validation.windows("2025-01-01 00:00:00","2025-01-10 23:00:00")
        self.assertEqual([a[:10] for a,b in spans],["2025-01-01","2025-01-04","2025-01-07"])
        self.assertEqual([b[:10] for a,b in spans],["2025-01-03","2025-01-06","2025-01-10"])
        with self.assertRaises(ValueError):
            validation.windows("2025-01-01 00:00:00","2025-01-02 23:00:00")

    def test_indicators_use_trailing_data(self):
        bars = [market.Bar("t", p, p, volume=v) for p,v in [(10,1),(12,2),(11,3),(11,0),(14,6)]]
        for name, expected in [("volume_sma_gap", [None, 1/3, .2, -1, 1]),
                               ("rma_gap", [None, 12/11-1, 0, 0, 14/12.5-1]),
                               ("cmo", [None, None, 100/3, -100, 100])]:
            cond = dict(indicator=name, period=2, other=0)
            actual = list(engine.indicator(bars, cond))
            self.assertEqual(actual[:-1], list(engine.indicator(bars[:-1], cond)))
            for a,b in zip(actual, expected):
                if b is None:
                    self.assertIsNone(a)
                else:
                    self.assertAlmostEqual(a,b)

    def test_total_trades_alone_and_mixed_columns_fail(self):
        base = ["Total Return -2.5% +10%", "Total Trades 15 2"]
        both = base + ["Win Rate 40% (6W / 9L) 50% (1W / 1L)"]
        def check(pct,count,evidence):
            screening.primary_claim(dict(claim_pct=pct,claim_trades=count,claim_evidence=evidence))
        check(-2.5,15,both)
        check(10,2,both)
        for args in [(-2.5,15,base),(-2.5,2,both),(10,15,both),(-2.5,15,base+["5W / 9L"])]:
            with self.assertRaises(screening.Skip):
                check(*args)

    def test_no_extraction_with_budget_zero_and_lock_visible(self):
        with patch("sources.catalog",return_value=(["test"],[])), \
                patch("audit.read_article",return_value=("url",ANCHORS)),patch("audit.extract") as model:
            result = discovery.run(1,0,on_update=lambda b:self.assertTrue(discovery.active()))
            self.assertFalse(discovery.active())
            self.assertEqual(result["summary"]["counts"],dict(deferred=1))
            model.assert_not_called()

    def test_no_peer_substitution(self):
        rule=dict(symbol="ETHUSDT", interval="1d")
        t=dict(start="2025-01-01 00:00:00",end="2025-10-31 23:00:00")
        pos,neg=dict(trades=3,total=.1),dict(trades=5,total=-.1)
        for peer,expected in [(dict(results=[pos]),True),(dict(results=[neg]),False),(ValueError("缺口"),False)]:
            with patch("validation.evaluate",side_effect=[dict(results=[pos,pos,neg]),peer]) as evaluate:
                result=validation.check(rule,t)
                self.assertEqual(result["passed"],expected)
                self.assertEqual(evaluate.call_args.args[1],"BTCUSDT")
                self.assertEqual(result["wins"],2)

    def test_explicit_candle_count_and_fill_boundaries(self):
        rule=dict(start="2025-01-01",end="2025-01-03",interval="4h")
        article="First trade to last exit 2025-01-01 04:00 to 2025-01-02 04:00 UTC. 18 bars of 4 hours"
        first,last="2025-01-01 04:00:00","2025-01-02 04:00:00"
        self.assertEqual(validation.conflicts(article,rule,first,last),[])
        changed=article.replace("18 bars","19 bars").replace("04:00","08:00")
        self.assertEqual(len(validation.conflicts(changed,rule,first,last)),3)

    def test_intraday_holdout_uses_signal_boundaries(self):
        spans=validation.windows("2026-04-17 12:00:00","2026-08-01 23:00:00",4)
        self.assertEqual(spans[0][0],"2026-04-17 12:00:00")
        self.assertEqual(spans[-1][1],"2026-08-01 23:00:00")
        for start,end in spans:
            self.assertEqual(int(start[11:13])%4,0)
            self.assertEqual(int(end[11:13])%4,3)
