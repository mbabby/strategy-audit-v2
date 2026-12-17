import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from factors import data, filings, panel, ideas, evaluate, study


def proposal(**mods):
    obj = dict(title="title", mechanism="why", rival="risk", falsifier="fail",
               evidence="a_b", left_side="high", right_side="low", operation="mean")
    obj.update(mods)
    return obj


class Dates(unittest.TestCase):
    def test_membership(self):
        hist = {"2020-01-01": {"OUT"}, "2020-01-05": {"NEW"}}
        self.assertEqual(data.asof(hist, sorted(hist), "2020-01-03"), {"OUT"})
        self.assertEqual(data.asof(hist, sorted(hist), "2020-01-05"), {"NEW"})
        for bad in ("2019-12-31", "2020-01-06"):
            self.assertRaises(ValueError, data.asof, hist, sorted(hist), bad)

    def test_bad_codes(self):
        bad = "date,tickers\n2013-01-01,\"../BAD," + ",".join(map(str,range(499))) + "\"\n"
        self.assertRaises(ValueError, data.membership, bad.encode())

    def test_filing_lag_revision_and_staleness(self):
        a = dict(end="2018-12-31", filed="2019-02-01")
        b = dict(end="2018-12-31", filed="2019-04-01")
        self.assertIsNone(filings.available([a,b], "2019-02-01"))
        self.assertEqual(filings.available([a,b], "2019-04-01"), a)
        self.assertEqual(filings.available([a,b], "2019-04-02"), b)
        self.assertIsNone(filings.available([a,b], "2019-08-01"))

    def test_boundaries_include_delays(self):
        days = [str(date(2013,1,1)+timedelta(days=i)) for i in range(4900)]
        for p, (start, end) in panel.PERIODS.items():
            windows = list(panel.windows(days, p))
            self.assertTrue(windows)
            for i, j in windows:
                self.assertGreaterEqual(days[i][:4], start)
                self.assertLessEqual(days[j+2][:4], end)
                self.assertNotEqual(days[i][:7], days[i+1][:7])

    def test_feature_history(self):
        prices = {i:[i,1,1,2,.5,1,1] for i in range(128)}
        f = panel.features(prices, range(127))
        prices[127][2] = 4000
        self.assertEqual(panel.features(prices, range(127)), f)
        del prices[41]
        self.assertIsNone(panel.features(prices, range(127)))

    def test_missing_execution(self):
        prices = {1:[1,10], 2:[2,11]}
        self.assertEqual(panel.outcome(prices, 0, 2), [0., "cash"])
        self.assertEqual(panel.outcome(prices, 1, 3), [-1., "lost"])
        self.assertAlmostEqual(panel.outcome(prices, 1, 2)[0], .1)
        self.assertEqual(evaluate.net([-1, "lost"], 20), -1)
        self.assertEqual(evaluate.net([0, "cash"], 20), 0)
        self.assertLess(evaluate.net([0, "ok"], 20), evaluate.net([0, "ok"], 10))


class Research(unittest.TestCase):
    def test_train_only(self):
        for p,d in (("test","2019"),("train","2020-01-01")):
            self.assertRaises(ValueError, ideas.discover, [dict(period=p, delayed_exit=d)], False)

    def test_slots(self):
        context = {"evidence":[dict(id="a_b", left="a", right="b"), dict(id="b_a", left="b", right="a")]}
        reply = {"ideas":[proposal(), proposal(operation="import"), proposal(evidence="unknown"),
                          proposal(evidence="b_a", left_side="low", right_side="high")]}
        result = list(ideas.validated(reply, context))
        self.assertTrue(result[0])
        self.assertEqual(result[1:], [None]*3)
        reply["ideas"].pop()
        self.assertRaises(ValueError, list, ideas.validated(reply, context))

    def test_tied_rank(self):
        self.assertEqual(panel.rank({"a":1,"b":2,"c":2,"d":4}), dict(a=.125,b=.5,c=.5,d=.875))

    def test_financial_control(self):
        month = dict(stocks={s:dict(report=s<20, x={k:s for k in [*panel.PRICE,*panel.ACCOUNT]})
                             for s in range(40)})
        _, stocks, ranks = next(panel.groups([month], True))
        self.assertEqual(set(stocks),set(range(20)))
        self.assertEqual(ranks["volume"], ranks["cash"])
        self.assertEqual(max(ranks["volume"].values()),.975)

    def test_bootstrap(self):
        self.assertEqual(evaluate.probability([-1,0,0], 3), 1)
        self.assertEqual(evaluate.probability([.1]*12, 6), 1/(evaluate.DRAWS+1))

    def test_archive_mutation(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"input.json"
            self.assertRaises(FileNotFoundError, study.seal, p, {}, True)
            study.seal(p, {"a":1}, False)
            self.assertRaises(ValueError, study.seal, p, {"a":2}, False)
            obj = json.loads(p.read_text())
            obj["payload"]["a"] = 5
            p.write_text(json.dumps(obj))
            self.assertRaises(ValueError, study.seal, p, {"a":1}, True)
            with patch.object(study,"FINAL",p):
                self.assertRaises(ValueError, study.experiment)
