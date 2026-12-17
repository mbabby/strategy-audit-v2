from datetime import date,timedelta
from math import isclose
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from portfolio import engine as e, study, search, report, diagnostics


def sample():
    days=[str(date(2012,1,1)+timedelta(days=i)) for i in range(1300)]
    cols=[[50+i*(k+1)*.05 for i in range(len(days))] for k in range(10)]
    daily=[(d,[1.]*10,[col[i]/col[i-1] if i else 1 for col in cols],.0001)
           for i,d in enumerate(days)]
    return dict(close=cols,daily=daily,dates=days,symbols=list(range(10)))


class Accounting(unittest.TestCase):
    def test_identical_position_zero_cost(self):
        pos,cash,amount=e.rebalance([.6,.4],0,[.6,.4],.001)
        self.assertEqual(amount,0)
        self.assertEqual(pos,[.6,.4])
        self.assertEqual(cash,0)

    def test_change_by_weight_drift(self):
        pos,cash,amount=e.rebalance([.6,.4],0,[.5,.5],.001)
        self.assertAlmostEqual(amount,.2)
        self.assertAlmostEqual(sum(pos)+cash+.001*amount,1)
        self.assertAlmostEqual(pos[0],pos[1])

    def test_round_trip(self):
        a,c,t=e.rebalance([0],1,[1],.001)
        self.assertAlmostEqual(t,1/1.001)
        _,balance,_=e.rebalance(a,c,[0],.001)
        self.assertAlmostEqual(balance,.999/1.001)

    def test_unsafe(self):
        for weights in ([-1],[1.1],[float('nan')],[1,0]):
            self.assertRaises(ValueError,e.rebalance,[0],1,weights,.001)

    def test_overnight_pnl_precedes_sale(self):
        p=dict(symbols=["a"],daily=[("a",[1],[1.1],.1),("b",[.8],[2],.1),("c",[1],[1],.1)])
        plan={0:[1],1:[0]}
        a=e.ledger(p,(0,3),plan,0,detail=True)
        self.assertAlmostEqual(a[-1]["nav"],.88*1.1)
        self.assertEqual(a[1]["positions"],[0])
        self.assertAlmostEqual(e.ledger(p,(0,3),plan,0,cash_on=False)[-1]["nav"],.88)
        self.assertAlmostEqual(e.ledger(p,(0,3),plan,0,lag=1)[-1]["nav"],2.2)

    def test_intra_month_crash_and_unrecovered(self):
        rows=[dict(nav=n,r=r) for n,r in [(1.,0.),(.5,-.5),(1.,1.),(.8,-.2),(.8,0.)]]
        a=e.risk(rows)
        self.assertEqual(a["drawdown"],.5)
        self.assertEqual((a["underwater"],a["recovered"],a["ongoing"]),(2,1,2))
        self.assertEqual(a["tail"],.5)

    def test_beta_and_sharpe(self):
        p=sample()
        rows=e.ledger(p,(1,240),{1:[1.]+[0.]*9})
        a=e.metrics(rows,rows)
        self.assertAlmostEqual(a["beta"],1.)
        self.assertAlmostEqual(a["alpha"],0.)
        self.assertIsNone(a["ir"])
        self.assertEqual(a["edge"],0)
        self.assertRaises(ValueError,e.metrics,rows,rows[1:])

    def test_balance(self):
        p=sample()
        rows=e.ledger(p,(1,100),{1:[.1]*10,30:[0.,1.]+[0.]*8},detail=True)
        for row in rows:
            self.assertGreaterEqual(row["cash"],0.)
            self.assertAlmostEqual(row["nav"],row["cash"]+sum(row["positions"]))


class Search(unittest.TestCase):
    def test_targets_ignore_trade_day(self):
        p=sample()
        r=dict(e.FIXED,exposure="breadth",weight="inverse")
        before=e.Planner(p).target(810,r)
        for col in p["close"]:
            col[810:]=[.0001]*len(col[810:])
        self.assertEqual(before,e.Planner(p).target(810,r))

    def test_flatten_and_size(self):
        p=sample()
        p["close"][0][400]=1
        planner=e.Planner(p)
        self.assertEqual(sum(planner.target(401,dict(e.FIXED,exposure="trend"))),0.)
        self.assertAlmostEqual(sum(planner.target(401,dict(e.FIXED,fraction="25"))),.25)

    def test_multiobjective(self):
        rows={k:dict(cagr=r,drawdown=d,tail=t) for k,r,d,t in [
            ("a",1,.2,.1),("b",2,.2,.1),("c",1,.2,.05),("d",3,.5,.4)]}
        self.assertEqual(study.front(rows),["b","c","d"])
        self.assertNotIn("a",study.representatives(rows))

    def test_no_feedback_or_lookahead(self):
        past=[dict(year=2016,secret="x")]
        self.assertNotIn("memory",search.context("C",2017,past))
        self.assertIn("memory",search.context("D",2017,past))
        self.assertRaises(ValueError,search.context,"E",2016,past)

    def test_budget_and_whitelist(self):
        ten=[dict(e.FIXED,reason="test") for i in range(10)]
        self.assertEqual(len(search.validate(dict(ideas=ten))),10)
        self.assertRaises(ValueError,search.validate,dict(ideas=ten[:-1]))
        ten[0]["weight"]="import"
        self.assertRaises(ValueError,search.validate,dict(ideas=ten))

    def test_recovery_does_not_resample(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"a"
            reply=dict(ideas=[dict(e.FIXED,reason="test")]*10)
            with patch.object(search,"request",return_value=reply) as request:
                study.propose(path,{},'old',False)
                study.propose(path,{},'old',False)
                self.assertRaises(ValueError,study.propose,path,{},'changed',True)
                self.assertEqual(request.call_count,1)

    def test_locked_picks(self):
        p=sample()
        pl=e.Planner(p)
        with patch.object(pl,"span",side_effect=[(260,640),(640,875)]*2):
            a={arm:[dict(e.FIXED,signal=k) for k in ["calm","momentum","reversal"]] for arm in search.ARMS}
            def run():
                return study.evaluate(pl,2016,a,{k:{} for k in study.VARIANTS})[0]
            first=run()
            for i in range(640,875):
                p["daily"][i][2][1]=.99
            second=run()
            self.assertEqual(first["E"]["selected"],second["E"]["selected"])
            self.assertNotEqual(first["E"]["forward"],second["E"]["forward"])

    def test_dominance(self):
        x=dict(cagr=.1,drawdown=.3,tail=.02)
        y=dict(cagr=.1,drawdown=.2,tail=.02)
        self.assertTrue(diagnostics.dominates(y,x))
        self.assertFalse(diagnostics.dominates(x,x))
        self.assertFalse(diagnostics.dominates(dict(y,tail=.03),x))

    def test_bootstrap(self):
        result=report.interval([.01]*120)
        self.assertTrue(isclose(result["low"],result["high"]))
        self.assertEqual(result["months"],120)
