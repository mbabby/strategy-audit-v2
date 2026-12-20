import unittest
from expect32.policy import hurdle, value, target, select, card, choose, assess
from expect32.exits import payout

class Expectations(unittest.TestCase):
    def test_price_hurdle(self):
        self.assertAlmostEqual(hurdle(.07/1.03),1.03**3,7)
        self.assertAlmostEqual(value(hurdle(.04),.04),1.,7)
        self.assertGreater(hurdle(.03),hurdle(.06))
        with self.assertRaises(ValueError):
            hurdle(0)
    def test_per_share(self):
        def row(i,f,c,b):
            return dict(end=f"{2015+i}-12-31",filed=f"{2016+i}-02-01",cik=1,acc=str(i),
                        years=[dict(ocf=f,capex=0,diluted=c),dict(diluted=b)])
        fs=[row(0,100,1,1),row(1,100,4,4),row(2,150,5,4),row(3,200,5,5)]
        self.assertAlmostEqual(target(fs,"0")["ratio"],1.6)
        self.assertIsNone(target(fs[:3],"0"))
        fs[2]["years"][1]={}
        self.assertIsNone(target(fs,"0"))
    def test_no_outcome(self):
        x=dict(core=[1],context=[2],price=.01,cik=1045810,final=500)
        self.assertEqual(card(x,"cash"),[[1]])
        self.assertEqual(card(x,"sector"),[[1],[2]])
        self.assertEqual(card(x,"price"),[[1],[2],.01])
    def test_distinct(self):
        pool=[dict(cik=i,cap=2000 if i%2 else 15000,compound=i) for i in range(60)]
        selected=select(pool+[{**pool[1],"cik":1045810,"compound":200}],{59,58})
        self.assertEqual(len(selected),32)
        self.assertFalse({59,58,1045810}&{x["cik"] for x in selected})
        self.assertEqual(len(choose(selected,lambda x:x["compound"])),8)
    def test_exit_floor(self):
        self.assertEqual(payout({"state":"cancelled","gross":0.}),0)
        self.assertEqual(payout({"state":"unknown","gross":5}),0)
    def test_extreme(self):
        self.assertAlmostEqual(assess([5,1],1.1,1,"tail"),1.05-1-.0228)
        self.assertAlmostEqual(assess([2,1],1.1,1,"top"),1.05-1-.0228)

class Experiment(unittest.TestCase):
    def test_mask(self):
        from expect32.study import tasks
        sample=[dict(core=[1],context=[2],price=[39877],s="secret",cik=i) for i in range(32)]
        jobs=list(tasks([dict(year=2020,pool=sample)]))
        self.assertEqual(len(jobs),6)
        for job in jobs:
            self.assertNotIn("secret",job["text"])
            self.assertEqual("39877" in job["text"],job["lane"]=="price")
    def test_pairing(self):
        from expect32.study import check
        with self.assertRaises(ValueError):
            check(dict(binding="x",lane="cash"),dict(binding="y"))
    def test_missing(self):
        from expect32.inputs import eligible
        y=dict(diluted=100,ocf=10,capex=3)
        x=dict(cik=1,shares_check="confirmed",yield_fcf=.05,positive=1,acc="a",filed="2019-01-05")
        f=dict(cik=1,years=[y,y,y],filed=x["filed"],acc="a")
        self.assertFalse(eligible(x,f,"2019-01-05"))
        self.assertTrue(eligible(x,f,"2019-01-06"))
        self.assertFalse(eligible(x,dict(f,cik=2),"2019-01-06"))

class ExitAndScore(unittest.TestCase):
    def test_unknown_only(self):
        from expect32.exits import patch
        with self.assertRaises(ValueError):
            patch(dict(state="priced",gross=.8),dict(state="deal",gross=2))
    def test_distribution(self):
        from expect32.evaluate import mechanical
        self.assertEqual(mechanical({"core":[0]*8+[1,1,0]}),1.)
    def test_symmetric_trim(self):
        from expect32.evaluate import compare
        self.assertEqual(compare([4.,-.1],[-.2,-.3],3)["wins"],2)

class Stress(unittest.TestCase):
    def test_refill(self):
        from expect32.stress import retained
        pool=[dict(cik=i) for i in range(4)]
        t={str(i):dict(state="priced",gross=g) for i,g in enumerate([2.,3.,3.1,4.5])}
        self.assertEqual([x["cik"] for x in retained(pool,t,3)],[0,1])
    def test_unique(self):
        from expect32.inputs import PLAN
        from winner30.archive import read
        r=read(PLAN)["rounds"]
        self.assertEqual(len({x["cik"] for p in r for x in p["pool"]}),288)
        for p in r:
            self.assertTrue(all(x["filed"]<p["signal"]<p["entry"] for x in p["pool"]))

class Industry(unittest.TestCase):
    def test_no_forced_peer(self):
        from expect32.peers import distance
        a=dict(cik=1,group='35',cap=2000,momentum=.2)
        self.assertIsNone(distance(a,dict(a,cik=2,cap=8000)))
        self.assertIsNone(distance(a,dict(a,cik=2,group='36')))
        self.assertIsNone(distance(a,dict(a,cik=2,momentum=1.2)))
        self.assertAlmostEqual(distance(a,dict(a,cik=2,momentum=.3)),.1)

class FrozenResearch(unittest.TestCase):
    def test_audit(self):
        from expect32.cli import run
        run("audit")
