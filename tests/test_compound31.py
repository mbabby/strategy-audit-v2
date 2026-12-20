import unittest
from compound31.rules import factors, ranks, matched, blind, choose
from compound31.market import settle

def annual(y,op,assets,rd):
    return dict(cik=1,sic="3570",end=f"{y}-12-31",filed=f"{y+1}-03-01",acc=str(y),
                years=[dict(assets=assets,cash=10,current=10,operating=op,rd=rd,gross=op*2,
                            sales=op*4,ocf=op,capex=5,shares=10)])

class TestCompound(unittest.TestCase):
    def setUp(self):
        self.fs=[annual(2015,10,100,5),annual(2016,20,110,10),annual(2017,30,140,50)]
    def test_lags_and_filing(self):
        z=factors(self.fs+[annual(2018,90,200,200)],"2019-03-01")
        self.assertAlmostEqual(z["innovation"],40/15,5)
        self.assertAlmostEqual(z["roiic"],.375)
        self.assertEqual(z["positive"],1)
        self.assertEqual(z["acc"],"2017")
        self.assertIsNone(factors(self.fs[:2],"2018-06-01"))
    def test_missing_and_shrinking(self):
        del self.fs[1]["years"][0]["rd"]
        self.fs[-1]["years"][0]["assets"]=90
        z=factors(self.fs,"2018-05-31")
        self.assertIsNone(z["roiic"])
        self.assertIsNone(z["innovation"])
        self.assertLess(z["reinvest"],0)
    def test_market(self):
        q={"2019-01-03":(10,10),"2019-03-05":(8,8)}
        self.assertEqual(settle(q,"2019-01-03","2020-01-03",None,[])["state"],"unknown")
        self.assertEqual(settle(q,"2019-01-03","2020-01-03",["2019-03-06",12],[])["gross"],1.2)
        self.assertEqual(settle(q,"2019-01-02","2020-01-03",None,[])["state"],"cash")
        self.assertEqual(settle(q,"2019-01-03","2019-03-05",None,["2019-02-01"])["state"],"unknown")
    def test_ties(self):
        self.assertEqual(ranks([1,None,2,2,3]),[0,.5,.5,.5,1])
    def test_pair(self):
        a=dict(cik=99,cap=1200,group="35",momentum=.03,rd=.2,assets=100)
        b=dict(a,cik=1,cap=1800)
        self.assertEqual(matched([a],[dict(b,group="30")],set()),[])
        self.assertEqual(matched([a],[dict(b,cap=20000)],set()),[])
        self.assertEqual(matched([a],[b],{1}),[])
        self.assertEqual(matched([a],[b],set()),[[99,1]])
        self.assertNotIn("cik",blind(a))
    def test_bad_answer(self):
        with self.assertRaises(ValueError):
            choose([[9,1],[2,3]],"A")
        self.assertEqual(choose([[9,1],[2,3]],"AB"),[9,3])

class TestRelease(unittest.TestCase):
    def test_blind_inputs_invariant_to_outcomes(self):
        from compound31.study import jobs
        from compound31.market import PACK
        from winner30.archive import read
        p=read(PACK)["panels"][0]
        invest=next(jobs([p]))
        for r in p["outcomes"]["3"]["rows"].values():
            r["gross"]=500.
        self.assertEqual(invest,next(jobs([p])))
        self.assertNotIn("cik",invest[3])
        self.assertNotIn("2015",invest[3])

    def test_order_flip(self):
        from compound31.mirror import reverse
        from compound31.study import jobs,validate
        from compound31.market import PACK
        from winner30.archive import read
        j=next(jobs(read(PACK)["panels"]))
        flip=reverse(j)
        self.assertEqual(flip[2],[x[::-1] for x in j[2]])
        self.assertEqual(j[3],reverse(flip)[3])
        with self.assertRaises(ValueError):
            validate(j,dict(binding="wrong"))

    def test_late_and_mixed_ids(self):
        fs=[annual(y,10,100,5) for y in (2015,2016,2017)]
        self.assertIsNone(factors(fs,"2022-06-01"))
        fs[0]["cik"]=2
        self.assertIsNone(factors(fs,"2018-05-31"))

    def test_rights_only_unresolved(self):
        from compound31.rights import apply
        p=dict(year=2015,outcomes={"3":dict(rows={"1":dict(state="priced")})})
        with self.assertRaises(ValueError):
            apply([p],[dict(year=2015,h="3",key="1",value={})])

    def test_realized_quality(self):
        from compound31.quality import realized,durable
        fs=[annual(y,10+y-2015,100,5) for y in range(2015,2019)]
        self.assertTrue(durable(realized(fs,"2015")))
        self.assertIsNone(durable(realized(fs[:-1],"2015")))
        fs[2]["years"][0]["ocf"]=0
        self.assertFalse(durable(realized(fs,"2015")))

    def test_no_rights_leak(self):
        q={"2019-01-03":(10,10),"2019-03-05":(8,8)}
        m=settle(q,"2019-01-03","2019-03-05",["2019-03-06",12],[])
        self.assertEqual(m,dict(state="priced",gross=.8))
