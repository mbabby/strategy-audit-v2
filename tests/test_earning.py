import unittest
from unittest.mock import patch
from earning import model,panel,policy,validation,report


def report_row(acc,end,day):
    base=dict(earnings=1e7,ocf=2e7,capex=5e6,assets=1e8,equity=5e7,operating=1.5e7,
              sales=1e8,shares=1e6)
    return dict(cik=1,acc=acc,filed=day,end=end,years=[base.copy() for _ in range(3)],
                sic="3500",name="Example")


class Earnings(unittest.TestCase):
    def test_coverage_and_no_silent_zero(self):
        f=report_row("a","2019-12-31","2020-02-01")
        self.assertEqual(model.features(f)["moat"],4)
        del f["years"][0]["capex"]
        self.assertEqual(model.features(f),"missing")
        f["sic"]="6000"
        self.assertEqual(model.features(f),"financial")

    def test_warning_and_shares(self):
        f=report_row("a","2019-12-31","2020-02-01")
        y=f["years"][0]
        y.update(basic=1e6,equity=1e6,sales=5e7)
        del y["shares"]
        info=model.features(f)
        self.assertTrue(policy.blocked(dict(**info,risk=0)))
        def run():
            return panel.company(f,info,"2020-04-30",[100,100,100,"yahoo"],[])
        self.assertEqual(run()["units"],"basic")
        y["shares"]=1e5
        self.assertEqual(run(),"conflict")

    def test_first_month_uses_only_past_cash(self):
        days=["a","b","c","d"]
        cash=dict(a=1.,b=1.,c=100.,d=200.)
        self.assertEqual(panel.annual_cash(days,cash,2),0)
        with self.assertRaises(ValueError):
            panel.annual_cash(days,cash,1)

    def test_same_day_never_trains(self):
        f=report_row("a","2019-12-31","2020-02-01")
        g=report_row("b","2020-12-31","2021-03-01")
        data={x["acc"]:model.features(x) for x in (f,g)}
        labels=model.pairs([f,g],data)
        self.assertEqual(set(labels),{"a"})
        self.assertEqual(model.fit(data,labels,g["filed"])["n"],0)
        self.assertEqual(model.fit(data,labels,"2021-03-02")["n"],1)
        self.assertEqual(model.pairs([f,dict(g,end="2022-12-31")],data),{})

    def test_ridge_direction_and_limits(self):
        data={i:dict(vector=[i%2,1.]) for i in range(300)}
        targets={i:dict(filed="2021-04-30",actual=.2*(i%2),miss=1-i%2) for i in data}
        fit=model.fit(data,targets,"2021-05-01")
        low,high=[model.predict(fit,data[i]) for i in range(2)]
        self.assertGreater(high[0],low[0])
        self.assertLess(high[1],low[1])
        self.assertEqual(model.collapse(.1,.04),1)
        self.assertEqual(model.collapse(.01,.002),0)
        self.assertEqual(model.collapse(.01,-.001),1)

    def test_expired_comparisons(self):
        rows=[dict(exit="2018-01-01",gap=-.01)]*12+[dict(exit="2019-01-01",gap=100)]
        self.assertFalse(policy.active(rows,"2019-01-01")["enable"])
        self.assertTrue(policy.active(rows,"2018-01-01")["enable"])

    def test_counterfactual_budget(self):
        stocks={str(i):dict(cap=100.,flow=10.,pred=11 if i<4 else 8,moat=2,
                           warnings=0,risk=.2,units="shares") for i in range(20)}
        m=dict(stocks=stocks,cash_yield=0,hurdle=.05,legacy=list(stocks))
        r=policy.plan(m,True)
        self.assertEqual(set(r),set(policy.ARMS))
        for name in ("adaptive","matched"):
            self.assertAlmostEqual(dict(r[name])["SPY"],.8)
            self.assertAlmostEqual(sum(w for _,w in r[name]),1)
        self.assertEqual(policy.plan(m,False)["adaptive"],[("SPY",1.)])

    def test_cancellation_and_reused_symbol(self):
        a,b,c="2017-01-01","2018-01-01","2019-01-01"
        p=dict(months=[dict(entry=d,delay=d) for d in (a,b,c)],cash={a:1,b:1,c:1},
               quotes={"X":{a:[1,1,1,"test"],b:[20,20,20,"test"],c:[25,25,25,"test"]}})
        s=policy.Settlement(p,[dict(ticker="X",cancel=b)])
        self.assertEqual(s.returns(0,1,[("X",1)])["net"],-1)
        self.assertGreater(s.returns(1,1,[("X",1)])["net"],0)

    def test_uniqueness_and_missing_targets(self):
        x=dict(cik=1,moat=2,risk=.1,warnings=0,flow=5,assets=100,typical=6,pred=7)
        m=dict(signal="2019-01-31",stocks={"A":dict(x,acc="a"),"B":dict(x,acc="b")})
        v,r=validation.evaluate([m,m],dict(a=dict(filed="2019-02-01",target="t",actual=.05,miss=0)))
        self.assertEqual((v["total"],v["missing"],len(r)),(2,1,1))

    def test_archive(self):
        report.audit()
