from datetime import date,timedelta
import unittest
from unittest.mock import patch

from frontier import policy as pol, search, study, evaluate, transfer, data, public


def fixture(spot=False):
    names=data.SPOT if spot else data.ETF
    days=[str(date(2011,1,1)+timedelta(days=i)) for i in range(2192)]
    cols=[[50+.01*i*(j+1)+.04*(i%5) for i in range(len(days))] for j in range(len(names))]
    return dict(symbols=names,dates=days,close=cols,
                daily=[(d,[1.]*len(names),[1.]*len(names),0.) for d in days])


def metrics(growth,risk):
    return dict(cagr=growth,vol=risk,drawdown=risk,tail=risk/10)


class Frontier(unittest.TestCase):
    def test_offline_view(self):
        with patch.object(public.report,"view",return_value={}):
            published=public.view()
            self.assertTrue(published["published"])
            self.assertEqual(len(published["rounds"]),10)
            self.assertNotIn("rule",published["rounds"][0])
        with patch.object(public.report,"view",return_value={"local":True}):
            self.assertEqual(public.view(),{"local":True})

    def test_snapshot_tampering(self):
        with patch.object(public,"read",return_value={"payload":{},"sha":"wrong"}):
            with self.assertRaises(ValueError):
                public.public_view()

    def test_dominated_and_equal(self):
        scores=dict(cheap=metrics(.1,.1),bad=metrics(.09,.11),same=metrics(.1,.1),
                    small=metrics(.08,.07))
        self.assertEqual(pol.frontier(scores),["cheap","same","small"])

    def test_caps_apply_separately(self):
        for name,limit in pol.LIMITS.items():
            high=dict(metrics(.3,.01),**{name:limit+.0001})
            self.assertEqual(pol.best(dict(high=high,low=metrics(.07,.09))),"low")

    def test_matching_only_feasible(self):
        self.assertEqual(pol.nearest(dict(x=metrics(.22,.13),y=metrics(.1,.11),z=metrics(.01,.05)),
                                    metrics(.19,.12)),"y")

    def test_baskets(self):
        self.assertEqual(len(pol.choices()),81)
        for basket in pol.BASKETS.values():
            self.assertAlmostEqual(sum(basket.values()),1)
            self.assertTrue(set(basket).issubset(data.ETF))

    def test_seeded(self):
        self.assertEqual(search.random_batch(2019),search.random_batch(2019))
        self.assertNotEqual(search.random_batch(2020),search.random_batch(2019))

    def test_bad_rules(self):
        rules=[dict(r,reason="x") for r in search.random_batch(2021)]
        self.assertEqual(len(search.validate(dict(ideas=rules))),10)
        rules[1]["sizing"]="200"
        with self.assertRaises(ValueError):
            search.validate(dict(ideas=rules))
        with self.assertRaises(ValueError):
            search.validate(dict(ideas=[]))

    def test_spot_missing_day(self):
        with self.assertRaises(ValueError):
            data.panel(["BTC"],{"BTC":[["2018-03-01"],[data.END]]})

    def test_no_future(self):
        p=fixture()
        rule=dict(search.random_batch(2019)[0],sizing="target10")
        expected=pol.Planner(p).target_for(400,rule)
        for j,c in enumerate(p["close"]):
            c[400:]=[10000.-j]*len(c[400:])
        self.assertEqual(pol.Planner(p).target_for(400,rule),expected)

    def test_no_leverage_and_anchor(self):
        pl=pol.Planner(fixture())
        for r in search.random_batch(2019):
            for mask in range(16):
                w=pl.target_for(400,r,mask)
                self.assertGreaterEqual(min(w),0)
                self.assertLessEqual(sum(w),1+1e-12)
                if not mask:
                    self.assertAlmostEqual(sum(w),.8)
                    for g in pol.GROUPS:
                        self.assertAlmostEqual(sum(w[j] for j in g),.2)

    def test_spot_delay(self):
        pl=pol.Planner(fixture(True))
        span=pl.span(2015,2015)
        plan=pl.manager(search.random_batch(2020)[0],span,spot=True)
        self.assertEqual(list(plan),[i+1 for i in pl.dates_for(span)])

    def test_freeze(self):
        p=fixture()
        r=dict(year=2016,train_end="2016-01-01")
        with self.assertRaises(ValueError):
            evaluate.plans(p,[r],False)

    def test_lock_before_feedback(self):
        pl=pol.Planner(fixture())
        with patch.object(study,"score",return_value=metrics(.1,.09)) as check:
            record=study.lock_year(pl,2016,search.random_batch(2016))
            end=pl.span(2016,2016)[0]
            self.assertTrue(all(call.args[2][1]<=end for call in check.call_args_list))
            self.assertLess(record["train_end"],"2016-01-01")

    def test_all_combinations(self):
        values={m:float((m&3)==3)+float(m&4) for m in range(16)}
        effects=evaluate.shapley(values)
        self.assertAlmostEqual(effects["allocation"],.5)
        self.assertAlmostEqual(effects["selection"],.5)
        self.assertAlmostEqual(effects["timing"],4)
        self.assertAlmostEqual(effects["sizing"],0)
        with self.assertRaises(ValueError):
            evaluate.shapley({0:1})

    def test_incomplete_study(self):
        with self.assertRaises(ValueError):
            evaluate.compare({"ai":{},"front":{}},{"ai":{},"front":{}},{},"front")

    def test_positive_growth_insufficient(self):
        annual={k:{y:.02 if k=="ai" and y<6 else 0. for y in range(10)} for k in ("ai","front")}
        monthly={k:{m:.01 if k=="ai" else 0. for m in range(120)} for k in annual}
        stats={k:dict(metrics(.1 if k=="ai" else .01,.08),stress=0.,delay=0.,no_yield=0.) for k in annual}
        with patch.object(evaluate,"interval",return_value={"low":.01}):
            res=evaluate.compare(annual,monthly,stats,"front")
        self.assertTrue(res["checks"]["growth"])
        self.assertFalse(res["passed"])

    def test_late_filings(self):
        month=dict(entry="2020-02-01",exit="2020-03-01",signal="2020-01-31",
                   stocks={"test":dict(filed="2020-02-07")})
        with self.assertRaises(ValueError):
            transfer.stocks([month],[dict(year=2020,ai={})])
