import unittest


class ChainData(unittest.TestCase):
    def test_annual_vintage(self):
        from chain33.signals import snapshot
        def f(year):
            return dict(cik=10,acc=str(year),filed=f"{year+1}-02-20",end=f"{year}-12-31",
                        years=[dict(capex=120,sales=200,operating=20),dict(capex=100,sales=180,operating=10)])
        row=snapshot([f(2018),f(2019)],"2020-02-20")
        self.assertEqual(row["acc"],"2018")
        self.assertAlmostEqual(row["cap"],.2)
        self.assertIsNone(snapshot([f(2018)],"2021-02-21"))
    def test_inconsistent_tag(self):
        from chain33.signals import growth
        self.assertIsNone(growth(dict(sales=2),dict(contracts=1),("sales","contracts")))
        self.assertAlmostEqual(growth(dict(sales=2),dict(sales=1),("sales","contracts")),1)
    def test_operating_target(self):
        from chain33.signals import outcome
        x=dict(acc="one",cik=1,end="2018-12-31",filed="2019-02-12")
        y=dict(acc="two",cik=1,end="2019-12-31",filed="2020-02-11",
               years=[dict(sales=120,operating=24),dict(sales=100,operating=10)])
        self.assertAlmostEqual(outcome(x,[x,y],"2019-05-31")["margin"],.1)
        self.assertIsNone(outcome(x,[x,y],"2020-03-01"))
        self.assertIsNone(outcome(x,[x,dict(y,cik=2)],"2019-05-31"))
    def test_independent(self):
        from chain33.study import masked
        x=dict(fin=[1],chain=[2],wrong=[3],truth=44,other_vote=42)
        self.assertEqual(masked(x,"plain"),[[1]])
        self.assertEqual(masked(x,"bear"),[[1],[2]])
        self.assertEqual(masked(x,"placebo"),[[1],[3]])
    def test_challenge(self):
        from chain33.evaluate import fuse
        a=dict(growth=10,margin=2,risk=10)
        b=dict(growth=-10,margin=-2,risk=70)
        self.assertEqual(fuse(a,b),dict(growth=0,margin=0,risk=40))

class Validation(unittest.TestCase):
    def test_block_post_signal(self):
        from chain33.validate import revise
        with self.assertRaises(ValueError):
            revise(dict(state="priced",gross=2),1.4,"deal")
    def test_sector_neutral(self):
        from chain33.evaluate import rank
        pool=[dict(cik=j,fin=[0,0,j,0,j,0,0,j,j],ret=-j) for j in range(4)]
        votes={j:{k:dict(growth=j,margin=j,risk=4-j) for k in ("chain","plain","placebo","bear","dual")} for j in range(4)}
        self.assertTrue(all(v==[3,2] for v in rank(pool,votes).values()))
    def test_signs(self):
        from chain33.evaluate import errors
        v=errors(dict(growth=12,margin=-15,risk=60),dict(growth=.10,margin=-.02))
        self.assertAlmostEqual(v["growth"],2)
        self.assertAlmostEqual(v["margin"],.5)
        self.assertAlmostEqual(v["brier"],.16)
    def test_falsifier(self):
        from chain33.evaluate import triggered
        self.assertTrue(triggered("sales_accelerate",[.05],dict(growth=.06)))
        self.assertFalse(triggered("sales_accelerate",[.10],dict(growth=.06)))
        self.assertIsNone(triggered("cash_negative",[.10],dict(growth=.06)))

class Portfolio(unittest.TestCase):
    def test_disjoint_and_cost(self):
        from chain33.report import portfolio
        def make(i,p):
            return dict(cik=i,pay=p)
        cases={1:make(1,3),2:make(2,1)}
        v=portfolio([1,2],cases,1.5)
        self.assertAlmostEqual(v["net"],.9772)
        self.assertAlmostEqual(v["drop"],.2272)
        with self.assertRaises(ValueError):
            portfolio([1,1],cases,1.5)
    def test_control(self):
        from chain33.report import flip
        self.assertEqual(flip([1,1,1,1]),.125)
        self.assertEqual(flip([0,0]),1)
    def test_response_binding(self):
        from chain33.study import check
        with self.assertRaises(ValueError):
            check(dict(binding="frozen"),dict(binding="other"))

class Transmission(unittest.TestCase):
    def test_correlation(self):
        from chain33.transmission import correlation
        self.assertEqual(correlation([1,2,3],[3,2,1]),-1)
        self.assertIsNone(correlation([2,2,2],[1,2,3]))
    def test_bad_vintage(self):
        from chain33.transmission import check_dates
        bad=dict(signal="2020-05-31",sources={"a":[dict(filed="2020-05-31",end="2019-12-31",lag=None)]})
        with self.assertRaises(ValueError):
            check_dates(bad)
    def test_fixed_panel(self):
        from chain33.source import read,PLAN
        from chain33.validate import LABELS
        z=read(PLAN)
        t=read(LABELS)
        seen=set()
        for p,r in zip(z["rounds"],t):
            now=set()
            for group,pool in p["sets"].items():
                for x in pool:
                    self.assertNotIn(x["cik"],now)
                    now.add(x["cik"])
                    self.assertEqual(x["debut"],x["cik"] not in seen)
                    self.assertLess(x["filed"],p["signal"])
                    self.assertEqual(x["chain"][-2:],x["wrong"][-2:])
                    self.assertNotEqual(x["chain"][0],x["wrong"][0])
                    self.assertNotEqual(r["actual"][str(x["cik"])]["pay"]["state"],"unknown")
            seen.update(now)
        self.assertEqual(len(seen),63)
    def test_annualized(self):
        from chain33.robust import geometric
        self.assertAlmostEqual(geometric([.25,-.2]),0)
    def test_industry_weights(self):
        from chain33.robust import passive
        self.assertEqual(passive([[1,3],[1]],False,1),1.5)
        self.assertEqual(passive([[1,3],[1]],True,1),1)


class Release(unittest.TestCase):
    def test_public(self):
        from chain33.cli import run
        run("audit")
