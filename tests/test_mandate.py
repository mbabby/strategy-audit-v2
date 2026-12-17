import json
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from frontier import data,policy
from mandate import feed,decision,study,paper


def stamp(t):
    return datetime.fromisoformat(t).replace(tzinfo=timezone.utc)


def fixture(end="2026-12-16",n=39):
    days=[end]
    while len(days)<n:
        days.insert(0,feed.adjacent(days[0],-1))
    return dict(calendar=days,quotes={s:[[d,100,101,102,99,1,101] for d in days] for s in data.ETF},
                rates={d:.04 for d in days},second={d:101 for d in days})


class Model(TestCase):
    def test_coverage(self):
        value=study.snapshot(True)
        self.assertEqual(len(value["samples"]["main"]["records"]),120)
        for r in value["samples"]["main"]["records"]:
            self.assertLess(r["cutoff"],r["date"])
            self.assertLessEqual(r["learn_end"],r["cutoff"])
            self.assertEqual(r["active"],all(r["flags"].values()))

    def test_overlay_conservation(self):
        for mix in policy.BASKETS.values():
            base=[mix.get(s,0.)*.72 for s in data.ETF]
            other=decision.overlay(base,[[1,2,3],[10],[12],[15]])
            for group in decision.GROUPS:
                self.assertAlmostEqual(sum(other[i] for i in group),sum(base[i] for i in group))
            self.assertLessEqual(decision.shift(base,other),.36+1e-10)

    def test_few_samples(self):
        with self.assertRaises(ValueError):
            decision.learn([([0.],.1)]*47,[0.])

    def test_neighbors(self):
        history=[([0.],.01)]*16+[([1.],-.01)]*32
        a,b=[decision.learn(history,[x]) for x in (0.,1.)]
        self.assertGreater(a["estimate"],0)
        self.assertLess(b["estimate"],0)
        self.assertEqual(a["wins"],16)
        self.assertEqual(b["wins"],0)

    def test_no_same_day_leakage(self):
        days=[str(date(2011,1,1)+timedelta(days=i)) for i in range(2450)]
        q={s:[[d,10,10+.001*j+.001*m,11,9,1,10] for j,d in enumerate(days)]
           for m,s in enumerate(data.ETF)}
        p=feed.panel(dict(calendar=days,quotes=q,rates={d:0. for d in days}))
        i=days.index("2017-01-01")
        base=[.6]+[0.]*17
        a=decision.decide(policy.Planner(p),i,base)
        for col in p["close"]:
            col[i:]=[.1]*(len(days)-i)
        self.assertEqual(a,decision.decide(policy.Planner(p),i,base))
        info,_=decision.decide(policy.Planner(p),i+4,base)
        self.assertEqual(info["learn_end"],"2016-12-31")

    def test_lagged_interest(self):
        x=fixture()
        x["rates"][x["calendar"][-1]]=.2
        self.assertAlmostEqual(feed.panel(x)["daily"][-1][3],.04/360)


class Forward(TestCase):
    def test_market_clock(self):
        self.assertEqual(feed.adjacent("2026-12-24"),"2026-12-28")
        self.assertEqual(feed.adjacent("2026-12-31"),"2027-01-04")
        self.assertEqual(feed.completed(stamp("2026-12-17T20:59")),"2026-12-16")
        self.assertEqual(feed.completed(stamp("2026-12-17T23:59")),"2026-12-17")
        self.assertEqual(feed.opening("2027-06-01").astimezone(timezone.utc).hour,13)
        with self.assertRaises(ValueError):
            feed.session(date(2029,1,1))

    def test_bad_quote_or_missing_calendar(self):
        x=fixture()
        self.assertEqual(feed.validate(x,"2026-12-16",False)["paired"],20)
        x["quotes"]["XLE"].pop()
        with self.assertRaises(ValueError):
            feed.validate(x,"2026-12-16",False)
        x=fixture()
        x["calendar"].pop(-3)
        with self.assertRaises(ValueError):
            feed.validate(x,"2026-12-16",False)

    def test_cross_source_failure(self):
        x=fixture()
        x["second"]["2026-12-16"]=111
        with self.assertRaises(ValueError):
            feed.validate(x,"2026-12-16",False)

    def test_late_first_order(self):
        p=feed.panel(fixture())
        with self.assertRaises(ValueError):
            paper.order(p,"2026-12-17",stamp("2026-12-17T14:27"),True)
        self.assertEqual(paper.order(p,"2026-12-17",stamp("2026-12-17T15:00"))["action"],"missed")

    def test_cash_waits_for_first_trade(self):
        x=fixture()
        order=dict(day=x["calendar"][-1],action="passive",targets={k:[1.]+[0.]*17 for k in paper.BOOKS})
        states=paper.settle(paper.start_state(),order,feed.panel(x)["daily"][-1],True)
        self.assertAlmostEqual(states["ai"]["nav"],1.01/1.001)
        self.assertAlmostEqual(states["ai"]["fees"],.001/1.001)

    def test_no_retroactive_orders(self):
        state=paper.start_state()
        with self.assertRaises(ValueError):
            paper.settle(state,paper.missed("2026-12-16"),feed.panel(fixture())["daily"][-1],True)

    def test_append_and_tamper(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.json"
            paper.commit(path,{"a":1})
            with self.assertRaises(ValueError):
                paper.commit(path,{"a":2})
            path.write_text(path.read_text().replace('"a":1','"a":2'))
            with self.assertRaises(ValueError):
                paper.load(path)

    def test_catchup_and_duplicate(self):
        with TemporaryDirectory() as tmp, patch.multiple(paper,HOME=Path(tmp),
                REGISTER=Path(tmp)/"reg.json",STATUS=Path(tmp)/"status.json"):
            d="2026-12-16"
            order0=dict(day="2026-12-17",action="passive",targets={k:[.5]+[0.]*17 for k in paper.BOOKS})
            reg=dict(pending=order0,end=d,first="2026-12-17",simulation=True,
                     states=paper.start_state(),code=paper.code(),registered="mock")
            paper.commit(paper.REGISTER,reg)
            with patch.object(feed,"now",return_value=stamp("2026-12-18T23:30")), \
                    patch.object(feed,"download",return_value=fixture("2026-12-18")):
                paper.tick()
                first=paper.history()
                paper.tick()
                self.assertEqual(paper.history(),first)
                self.assertEqual(len(first[1]),2)
                self.assertEqual(first[1][0]["pending"]["action"],"missed")
                self.assertEqual(first[1][1]["pending"]["action"],"hold")
                self.assertEqual(first[1][0]["states"]["ai"]["fees"],first[1][1]["states"]["ai"]["fees"])
                paper.commit(paper.HOME/"checkpoint.json",dict(count=2,head=first[2]))
                (paper.HOME/"days/2026-12-18.json").rename(paper.HOME/"deleted")
                with self.assertRaises(ValueError):
                    paper.history()
