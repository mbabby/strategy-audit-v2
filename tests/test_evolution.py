from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from evolution import financials, panel, evaluate as ev, learning as ai, study
from factors.study import seal


class Historical(TestCase):
    def test_ticker_issuer(self):
        codes = {"AET":[(date(2016,1,i),1) for i in (2,8)] + [(date(2016,2,2),2)]}
        self.assertEqual(financials.issuer(codes,"AET-201811","2016-02-02"),(1,"2016-01-08"))
        self.assertIsNone(financials.issuer(codes,"AET-201811","2016-02-03"))
        self.assertIsNone(financials.issuer(codes,"AET","2016-01-08"))
        self.assertIsNone(financials.issuer(codes,"AET","2017-02-04"))

    def test_rename_conflict(self):
        link = {"FB":[(date(2022,1,1),1),(date(2022,2,1),1)]}
        self.assertEqual(financials.issuer(link,"META","2022-03-01")[0],1)
        link["META"] = [(date(2022,2,10),4)]
        self.assertIsNone(financials.issuer(link,"META","2022-03-01"))

    def test_stale_quote_and_roundoff(self):
        self.assertFalse(panel.tradeable(["x",1,1,1,1,1234,1]))
        self.assertFalse(panel.tradeable(["x",1,1,2,.5,0,1]))
        self.assertTrue(panel.tradeable(["x",1,2+1e-15,2,.5,123,2]))
        self.assertFalse(panel.tradeable(["x",1,2.01,2,.5,123,2]))

    def test_exit_rights(self):
        quotes = {"2022-10-03":["",20,20,21,19,100,40],
                  "2022-10-27":["",25,25,28,24,120,50]}
        r = panel.outcome(quotes,"TWTR","2022-10-03","2022-11-01")
        self.assertEqual(r["state"],"merger")
        self.assertAlmostEqual(r["r"],54.2/40-1)
        before = panel.outcome(quotes,"TWTR","2022-10-03","2022-10-11")
        self.assertEqual(before["state"],"unresolved")
        self.assertEqual(before["stress"],-1)
        self.assertEqual(panel.outcome(quotes,"TWTR","2022-10-05","2022-11-01")["state"],"cash")

    def test_beta(self):
        x = {1:1.,2:2.,3:1.,4:1.1}
        self.assertAlmostEqual(panel.beta({k:[0,0,v] for k,v in x.items()},x,list(x)),1.)


class Research(TestCase):
    def setUp(self):
        self.rules = {s:dict(first="high_"+k, second="low_noise",op="mean")
                      for s,k in zip(ai.SLOTS,("cash","equity","bounce","gap"))}

    def test_feedback_isolated(self):
        private = [{"scores":"TEST_ONLY"}]
        self.assertNotIn("TEST_ONLY",str(ai.context("control",[self.rules],private)))
        self.assertIn("TEST_ONLY",str(ai.context("learning",[self.rules],private)))
        self.assertRaises(ValueError, ev.feedback, [dict(signal="2023-01-31")])
        self.assertRaises(ValueError, study.memories, {}, 3)

    def test_single_mutation(self):
        reply = {s:dict(rule=dict(r,op="product"),title="x",change="step",falsifier="test")
                 for s,r in self.rules.items()}
        reply["P1"]["rule"].update(second="low_volume")
        reply["P2"]["rule"].update(op="mean")
        reply["F2"]["rule"].update(first="high_noise",op="mean")
        checked = ai.validate(reply,self.rules,[self.rules])
        self.assertEqual([v["valid"] for v in checked.values()],[False,False,True,False])
        self.assertEqual(checked["P1"]["rule"],self.rules["P1"])
        reply["P2"]["rule"]["first"]="exec()"
        self.assertRaises(ValueError,ai.validate,reply,self.rules,[self.rules])

    def test_archive_reply_cannot_redraw(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"a.json"
            seal(path,dict(context={},answer={"one":1},parent="a"),False)
            with mock.patch.object(ai,"propose",side_effect=AssertionError):
                self.assertEqual(study.ask(path,{},False,"a")["answer"],{"one":1})
                self.assertRaises(ValueError,study.ask,path,{},True,"b")
                self.assertRaises(FileNotFoundError,study.ask,Path(tmp)/"b",{},True,"a")

    def test_effective_sample(self):
        rows = {a:{s:[dict(excess=i)]*34 for s in ai.SLOTS} for i,a in enumerate(ai.ARMS)}
        result,delta = ev.compare(rows)
        self.assertEqual((len(delta), result["difference"]),(34,1.))
        self.assertEqual(ev.confidence(delta),[1.,1.])

    def test_cost_and_adverse(self):
        obs = dict(state="unresolved",r=.1,stress=-1.)
        self.assertEqual(ev.returns(obs,adverse=True),-1.)
        self.assertLess(ev.returns(obs,20),ev.returns(obs))
        self.assertEqual(ev.returns(dict(state="cash")),0.)

    def test_window_requires_every_month(self):
        self.assertRaises(ValueError,ev.window,[],0)
        self.assertEqual(ev.BUDGET,24)
