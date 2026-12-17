import unittest
from cognition import analyst,evaluate,forecast,guidance,panel,report


class Cognition(unittest.TestCase):
    def test_contract(self):
        text="We expect capital spending in 2021 of $800 million to $1.2 billion."
        self.assertEqual(guidance.parse(text,2021),(800000000,1200000000))
        self.assertIsNone(guidance.parse(text,2022))
        for bad in ("The division expects capital spending in 2021 of $800 million.",
                    "We expect capital spending in 2021 of $800 million related to this facility.",
                    "We expect debt of $800 million in 2021 to fund capital expenditures.",
                    "We expect capital spending in 2021 of up to $800 million.",
                    "We expect capital spending in 2021 of $800 million and sales of $5 billion."):
            self.assertIsNone(guidance.parse(bad,2021))

    def test_conflicting_plans(self):
        p=dict(plans=[dict(section="7",text=f"We expect capital spending in 2021 of ${v} million.") for v in (10,20)])
        self.assertEqual(guidance.contracts(dict(end="2020-12-31"),p)["status"],"conflict")

    def test_actual_not_proxy(self):
        c=dict(status="guidance",due=2021,low=100,high=120)
        g=dict(acc="x",end="2021-12-31",filed="2022-02-01",years=[dict(productive=110)])
        self.assertEqual(guidance.settle(c,g)["status"],"missing")
        g["years"][0]["capex"]=125
        r=guidance.settle(c,g)
        self.assertTrue(r["near"])
        self.assertFalse(r["inside"])
        self.assertFalse(guidance.known([dict(cik=1,**r)],1,g["filed"])["n"])

    def test_separate_context(self):
        x=dict(roles={"main":[{"text":"core"}],"bear":[{"text":"opposing"}]},
               trend=[0,0,0],margin=0,cash=0,plan=None,prior=0,near=0,actual="outcome")
        a,b=[str(analyst.prompt(x,k)) for k in analyst.ROLES]
        self.assertNotIn("opposing",a)
        self.assertNotIn("core",b)
        self.assertNotIn("outcome",a+b)
        self.assertEqual(panel.clean("ACME reported in 2018","ACME Inc"),"Issuer reported in YEAR")

    def test_training_cutoff(self):
        day="2020-01-01"
        f=dict(filed="2019-02-01",reported=day)
        self.assertEqual(forecast.train([f],day)["n"],0)
        self.assertEqual(forecast.learn([f],day)["n"],0)
        self.assertEqual(forecast.learn([dict(reported=None)],day)["n"],0)

    def test_next_filing_only(self):
        f=dict(acc="a",cik=1,end="2016-12-31",filed="2017-02-11")
        g=dict(acc="b",cik=1,end="2018-12-31",filed="2019-02-11")
        self.assertEqual(panel.future([f,g]),{})

    def test_direction(self):
        a=forecast.calibrated(0,[-1]*10+[2]*10)
        self.assertEqual(a,dict(low=-1,high=2,probability=.5))
        self.assertIsNone(forecast.calibrated(0,[1]*19))

    def test_pair(self):
        self.assertEqual(evaluate.paired([-1]*10)["wins"],10)
        self.assertEqual(evaluate.paired([0]*10)["ties"],10)

    def test_quarantine(self):
        memo=dict(review="Demand fell [N1].",sources=dict(N1=dict(filed="2015-01-15")))
        self.assertTrue(report.screen(memo,"2015-01-15")["review"])
        for bad in ("No citation","[N1] in 2022","[N1] [P2]","[1]"):
            self.assertFalse(report.screen(dict(memo,review=bad),"2015-01-15")["review"])
        self.assertFalse(report.screen(memo,"2014-01-01")["review"])

    def test_public(self):
        report.audit()
