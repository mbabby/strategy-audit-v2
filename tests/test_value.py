import unittest
from unittest.mock import patch
from value import engine,library,study,portfolio as pf,report


class Valuation(unittest.TestCase):
    def test_dcf_perpetuity_and_inverse(self):
        pv=engine.dcf(100,.02,.10)
        self.assertAlmostEqual(pv,102/.08)
        self.assertAlmostEqual(engine.reverse(pv,100,.1),.02)
        self.assertIsNone(engine.reverse(1e7,100,.1))
        self.assertGreater(pv,engine.dcf(100,.02,.12))
        with self.assertRaises(ValueError):
            engine.dcf(100,.02,.02)

    def test_share_basis(self):
        events=[("2020-08-31",4)]
        def price(source,close,day,filed="2020-02-02"):
            return engine.basis(source,close,10,"2019-12-31",filed,day,events)
        self.assertEqual(price("yahoo",100,"2020-08-30"),(400,10))
        self.assertEqual(price("yahoo",100,"2020-08-31"),(100,40))
        self.assertEqual(price("crsp",400,"2020-07-30"),(400,10))
        self.assertIsNone(price("yahoo",100,"2020-09-02","2020-09-01"))
        self.assertIsNone(price("yahoo",100,"2020-02-02"))

    def test_missing_and_negative(self):
        self.assertIsNone(engine.cashflow(dict(ocf=2)))
        self.assertEqual(engine.cashflow(dict(continuing=8,productive=9)),-1)
        self.assertEqual(engine.cashflow(dict(ocf=6,continuing=8,capex=1)),5)

    def test_decision_and_archive_date(self):
        x=dict(check={"profit":True},margin=.25,value=100,price=75,low=70)
        m=dict(signal="2020-03-31",entry="2020-04-01",stocks={"X":x})
        following=dict(signal="2020-04-30",entry="2020-05-01",stocks={})
        with patch("value.panel.load",return_value=({"months":[m,following]},"")):
            self.assertEqual(library.inspect("X","2020-04-15")["decision"],"eligible")
            self.assertEqual(library.inspect("X","2020-04-30")["decision"],"unavailable")
            with self.assertRaises(ValueError):
                library.inspect("X","2022-01-01")
        self.assertEqual(library.explain("X",m,x,.40)["decision"],"wait")
        x["check"]["profit"]=False
        self.assertEqual(library.explain("X",m,x)["decision"],"skip")

    def test_maturity(self):
        rows=[dict(exit=str(i+100),full=.02,zero=0.,**{"15":.04,"25":0.,"40":0.}) for i in range(80)]
        rows[12]["40"]=999.
        self.assertEqual(study.choose(rows,"111",1)["chosen"],"25")
        self.assertEqual(study.choose(rows,"112",1)["chosen"],"15")
        self.assertEqual(study.choose(rows,"180",1)["n"],60)

    def test_waiting_and_identity(self):
        months=[dict(stocks={s:dict(cik=k,margin=v) for s,k,v in group}) for group in
                [[("A",1,.30)],[("B",1,.4),("C",3,.25)],[("D",4,0)],[("E",5,.5)]]]
        ranks=[dict(good=list(r["stocks"])) for r in months]
        self.assertEqual(pf.pick(months,ranks,0,36,.25),[(0,"A",.05),(1,"C",.05)])
        self.assertEqual(len(pf.pick(months,ranks,0,1,.25)),1)

    def test_cash_and_uncertain_exit(self):
        a,b="2020-01-02","2020-02-03"
        p=dict(months=[dict(entry=d,delay=d) for d in (a,b)],cash={a:1,b:1.01},
               quotes=dict(A={a:[1.,2.,2.,"test"]},B={}))
        s=pf.Scorer(p)
        r=s.settle(0,1,[(0,"A",.5),(0,"B",.5)])
        self.assertEqual((r["missing"],r["unresolved"]),(1,1))
        self.assertAlmostEqual(r["loss"],-.495)
        self.assertLess(r["stress"],r["net"])
        p["rights"]={"A":("2020-01-02",3)}
        self.assertEqual(pf.Scorer(p).settle(0,1,[(0,"A",1)])["mergers"],1)
        with self.assertRaises(ValueError):
            s.settle(0,1,[(0,"A",1.1)])

    def test_public_archive(self):
        report.audit()
