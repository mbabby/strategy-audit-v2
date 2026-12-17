import unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from recovery import contest,paper,risk,study,mentors
from frontier.data import ETF
from mandate import feed,study as legacy


def signal(**kw):
    return dict(dict(dd=.02,r5=.01,r20=.03,above10=True,above20=True,breadth=6),**kw)


class Recovery(unittest.TestCase):
    def test_veto(self):
        self.assertEqual(risk.review(1.,.85,signal(dd=.13)),.4)
        self.assertEqual(risk.review(.95,.68,signal(r5=-.055)),.65)
        self.assertEqual(risk.review(.4,.4,signal(dd=.07)),.85)
        self.assertEqual(risk.review(.4,.4,signal()),1.)

    def test_resumption(self):
        self.assertEqual(risk.review(.4,.4,signal(breadth=3)),.65)
        self.assertEqual(risk.review(.4,.4,signal(),block=True),.4)
        self.assertEqual(risk.review(.4,.85,signal(breadth=1)),.85)
        self.assertEqual(risk.review(.4,.85,signal(dd=.08,above10=False,above20=False)),.4)

    def test_month_boundary(self):
        a=dict(base=[.8],legacy=.5,mix=[.8],legacy_target=[.4])
        prior,orders=risk.advance(a,{},signal(),True)
        now,orders=risk.advance(a,prior,signal(dd=.13),False)
        self.assertEqual(now["monthly"],1.)
        self.assertEqual(now["v17"],.4)
        self.assertEqual(now["v16"],.5)
        self.assertNotIn("v16",orders)
        self.assertAlmostEqual(sum(orders["v17"]),.32)

    def test_signal_cutoff(self):
        p=dict(dates=list(range(65)),close=[list(range(5,70)) for _ in ETF])
        initial=risk.signal(p,63,[1.]+[0.]*(len(ETF)-1))
        for col in p["close"]:
            col[63:]=[1.,2.]
        self.assertEqual(initial,risk.signal(p,63,[1.]+[0.]*(len(ETF)-1)))

    def test_event_count(self):
        self.assertEqual(study.episodes([10,8,9,7,10,12,10]),[(0,3,4),(5,6,None)])

    def test_macro_known_at_decision(self):
        d=[str(date(2021,1,1)+timedelta(days=i)) for i in range(67)]
        self.assertFalse(study.stress(({d[64]:[15],d[65]:[44]},{d[64]:[3,4],d[1]:[2,4]}),d,66))
        with self.assertRaises(ValueError):
            study.stress(({d[57]:[15]},{d[64]:[3,4],d[1]:[2,4]}),d,66)

    def test_frozen_controls(self):
        s=study.snapshot(True)["samples"]["main"]
        for a,b in (("v16","ai"),("front","front")):
            for d,x in legacy.snapshot(True)["samples"]["main"]["monthly"][b].items():
                self.assertAlmostEqual(x,s["monthly"][a][d],places=10)

    def test_paired_only(self):
        self.assertIsNone(contest.compare([],[])["last"])
        row=dict(end="2026-12-17",states={k:dict(nav=1.) for k in ("ai","v16","v17")},pending=dict(action="hold"))
        result=contest.compare([row],[row,row])
        self.assertEqual((result["unpaired"],result["count"]),(1,1))

    def test_complete_forward_replay(self):
        def snapshot(end):
            d=date(2020,1,1)
            days=[]
            while d.isoformat()<=end:
                if d.weekday()<5 and (d.year<2026 or feed.session(d)):
                    days.append(d.isoformat())
                d+=timedelta(days=1)
            return dict(calendar=days,rates=dict.fromkeys(days,.04),second=dict.fromkeys(days,101),
                        quotes={s:[[k,100,101,102,99,1,101] for k in days] for s in ETF})
        with TemporaryDirectory() as tmp, patch.multiple(paper,HOME=Path(tmp),
                REGISTER=Path(tmp)/"registration.json",STATUS=Path(tmp)/"status.json"):
            stamp=datetime(2026,12,17,12,tzinfo=timezone.utc)
            x=snapshot("2026-12-16")
            paper.store_source(x)
            paper.commit(paper.REGISTER,paper.registration(x,stamp))
            with patch.object(feed,"now",return_value=datetime(2026,12,19,2,tzinfo=timezone.utc)), \
                 patch.object(feed,"download",return_value=snapshot("2026-12-18")):
                paper.tick()
                paper.tick()
                result=paper.summary(True)
                self.assertEqual((result["count"],result["missing"]),(2,1))
                self.assertEqual(result["next"],"2026-12-21")

    def test_disclosure_gap(self):
        old=dict(omitted="N",period="2024-03-31",filed="2024-05-14")
        row=dict(omitted="N",period="2024-09-30",filed="2024-11-14")
        self.assertFalse(mentors.previous_ok(old,row))
        row["period"]="2024-06-30"
        self.assertTrue(mentors.previous_ok(old,row))
        row["omitted"]=""
        self.assertFalse(mentors.previous_ok(old,row))

    def test_first_trade_after_filing(self):
        dates=list(range(64))
        keys=list(mentors.WATCH)[:2]
        prices={mentors.WATCH[c]:{0:(1,10),1:(10,10),63:(100,10)} for c in keys}
        self.assertAlmostEqual(mentors.test_returns(prices,dates,0,keys)[keys[0]],.999/1.001-1)
        self.assertFalse(mentors.test_returns(prices,dates,1,keys))
