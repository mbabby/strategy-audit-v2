import unittest
from datetime import date,timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from intelligence import accounts,holdings,database,panel,learn,study


def holding(day="2020-05-15",period="2020-03-31",flag="N"):
    return dict(id=7,manager="Example",day=day,period=period,omitted=flag,acc=day,lag=45,reason=None,top5=1.,
                longs=[dict(cusip="abc",name="Example Corp",weight=1.,shares=100)])


def annual(day="2020-03-02",cik=3):
    return dict(id=cik,acc="annual",day=day,period="20191231",name="EXAMPLE",sector="XLV")


class PointInTime(unittest.TestCase):
    def test_ratio_validity(self):
        self.assertEqual(accounts.values([("assets",1e7),("income",1e6),("research",None)]),dict(income=.1))
        self.assertEqual(accounts.values([("assets",1e7),("income",2.),("income",3.)]),{})
        self.assertEqual(accounts.values([("assets",0.),("income",1.)]),{})

    def test_missing_is_not_zero(self):
        self.assertEqual(panel.rank({"XLP":1.}),[0.]*9)
        values=panel.rank({"XLP":.2,"XLK":.1})
        self.assertEqual(values[panel.SECTORS.index("XLP")],1.)
        self.assertEqual(values[panel.SECTORS.index("XLK")],-1.)
        self.assertEqual(values.count(0),7)

    def test_match_must_precede_filing(self):
        for refs in ([],[annual("2020-05-15")],[annual("2020-05-16")],[annual(),annual(cik=4)]):
            self.assertFalse(holdings.links([holding()],refs)[0]["eligible"])
        self.assertTrue(holdings.links([holding()],[annual()])[0]["eligible"])

    def test_out_of_order_published_history(self):
        old=holding("2022-11-15","2013-12-31")
        current=holding("2022-11-15","2022-09-30")
        for x in (old,current):
            x["id"]=1652044
        info=holdings.summary(holdings.links([current,old],[]))[0]
        self.assertEqual((info["first"],info["last"]),("2013-12-31","2022-09-30"))

    def test_omission(self):
        for flag in ("unknown","Y"):
            self.assertFalse(holdings.links([holding(flag=flag)],[annual()])[0]["eligible"])

    def test_no_phantom_trade(self):
        for p,expected in [("2020-06-30",0.),("2020-09-30",None)]:
            a,b=holdings.links([holding(),holding("2020-11-10",p)],[annual()])
            self.assertEqual(b["shift"],expected)

    def test_lookup_uses_publication(self):
        data=holdings.links([holding()],[annual()])
        with TemporaryDirectory() as t,patch.object(database,"DB",Path(t)/"index.db"), \
                patch.object(accounts,"load",return_value=(data,"test")):
            database.build()
            self.assertEqual(database.inspect(7,"2020-05-15")["status"],"unknown")
            self.assertEqual(database.inspect(7,"2020-05-16")["positions"][0]["cusip"],"abc")

    def test_latest_failed_blocks_prior(self):
        state={}
        for r in [holding(),holding("2020-08-15","2020-06-30","Y"),holding()]:
            panel.latest(state,r)
        self.assertEqual(state[7]["omitted"],"Y")

    def test_policy_lag_and_future_filing(self):
        days=[str(date(2013,1,1)+timedelta(days=t)) for t in range(13*365+3)]
        p=dict(dates=days,close=[[1.]*len(days)]*18)
        rate=dict.fromkeys(days,.02)
        series=(dict.fromkeys(days,[20]),dict.fromkeys(days,[1,2]))
        orders=[dict(day=d,doc=d,sectors=["XLY"]) for d in ("2019-12-30","2019-12-31","2020-01-02")]
        a=[dict(annual("2013-03-01"),x={})]
        base=panel.build(p,a,[],(orders,rate),series)[72]
        self.assertEqual(base["meta"]["events"],["2019-12-30"])
        rate["2019-12-31"]=120
        self.assertEqual(base,panel.build(p,a,[],(orders,rate),series)[72])


class Programs(unittest.TestCase):
    def test_exposure(self):
        base=[.2,.1]+[0.]*8+[.05]*8
        w=[.5,.5]+[0.]*7
        out=learn.overlay(base,w)
        self.assertEqual(base[10:],out[10:])
        self.assertAlmostEqual(sum(base),sum(out))
        self.assertEqual(learn.overlay(base,[0.]*9),base)
        with self.assertRaises(ValueError):
            learn.overlay(base,[.5]*9)

    def test_published_controls(self):
        runs=study.snapshot(True)
        self.assertEqual(len(runs["training"]),40)
        for m in runs["managers"]:
            days=[x["period"] for x in m["history"]]
            self.assertEqual(days,sorted(days))
            self.assertEqual((m["first"],m["last"]),(days[0],days[-1]))
            self.assertEqual(m["used"],sum(x["used"] for x in m["history"]))
        for k,old in [("A","front"),("B","v17")]:
            original=study.legacy.snapshot(True)["samples"]["main"]["monthly"][old]
            for d,v in runs["samples"]["main"]["monthly"][k].items():
                self.assertAlmostEqual(v,original[d],places=10)

    def test_generation(self):
        for k in "CDEF":
            rules=learn.propose(k,2017,[])
            self.assertEqual(len(rules),36)
            self.assertEqual(rules,learn.propose(k,2017,[]))
            nxt=learn.propose(k,2018,list(rules)[:3])
            self.assertTrue(any(r.startswith("mutation:") for r in nxt.values()))
            self.assertTrue(all("SPY" in learn.explain(r) for r in rules))
        for terms,_ in rules:
            self.assertIn("policy",dict(terms))
            self.assertTrue(set(dict(terms))&set(learn.FAMILIES["D"]))

    def test_ties_and_ablation(self):
        r=((("policy",1),),"always")
        row=dict(x=dict(policy=[1.]*4+[0.]*5))
        self.assertEqual(learn.weights(r,row),[.25]*4+[0.]*5)
        self.assertEqual(learn.weights(r,row,"policy"),[0.]*9)

    def test_no_future_label(self):
        with self.assertRaises(ValueError):
            learn.search("F",2019,[dict(end="2019-01-02")]*18,[])
        p=dict(dates=["2017-11-01","2017-11-30","2017-12-01","2017-12-29","2018-01-02"],
               close=[[1.,2.,3.,4.,5.]]*10,daily=[(0,None,[1.]*10)]*5)
        rows=[dict(index=i) for i in (0,2,4)]
        first=study.labels(p,rows,2018)
        p["close"][0][-1]=999.
        self.assertEqual(first,study.labels(p,rows,2018))
        self.assertEqual(first[-1]["end"],"2017-12-29")
