from itertools import groupby
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lab
import lab_data
import lab_report
import lab_rules as rules
import lab_eval as ev
import market


def bars(n=320):
    return [market.DailyBar(str(i),10+i,10.5+i,None,11+i,9+i,100+i,10+i,10.5+i)
            for i in range(n)]


class LabTests(unittest.TestCase):
    def test_bounded_language(self):
        idea=rules.grid(1)[0]
        rules.validate(idea,[],[])
        for key,value in (("window","-1"),("trigger","eval()"),("days",True),("extra","a")):
            with self.assertRaises(ValueError):
                rules.validate(dict(idea,rule=dict(idea["rule"],**{key:value})),[],[])
        with self.assertRaises(ValueError):
            rules.validate(idea,[idea["rule"]],[])
        with self.assertRaises(ValueError):
            rules.validate(dict(idea,rival=""),[],[])

    def test_trace_requires_mechanism(self):
        old=rules.grid(1)[0]["rule"]
        mem=[dict(id="C11",rule=old)]
        child=dict(rules.grid(2)[0],parent="C11",change="扩展窗口")
        with self.assertRaises(ValueError):
            rules.validate(child,[old],mem)
        actual=dict(child,rule=dict(old,gate="loud"))
        with self.assertRaises(ValueError):
            rules.validate(dict(actual,parent="B11"),[old],mem)
        self.assertEqual(rules.validate(actual,[old],mem),{"gate":["none","loud"]})

    def test_feedback_boundary(self):
        idea=rules.grid(1)[0]
        rows=[dict(id=a+"11",arm=a,valid=True,idea=idea,
                   test=dict(secret=8),dev=dict(metrics=dict(net=-2),fail=["失效"])) for a in "ABC"]
        self.assertEqual(lab.context([],"B",1),lab.context([],"C",1))
        self.assertNotIn("failures",lab.context(rows,"B",2))
        ctx=lab.context(rows,"C",2)
        self.assertNotIn("secret",str(ctx))
        self.assertEqual([f["id"] for f in ctx["failures"]],["C11"])
        self.assertNotIn("IWM",str(ctx))
        self.assertEqual(len(ctx["previous"]),1)

    def test_paired_calls_and_archive(self):
        with TemporaryDirectory() as d,patch.object(lab,"ROOT",Path(d)),patch.object(rules,"propose") as model:
            model.return_value=dict(ideas=rules.grid(1))
            for arm in "BC":
                lab.proposals(arm,1,{},False)
            self.assertEqual(model.call_count,1)
            self.assertRaises(ValueError,lab.proposals,"C",1,dict(unexpected=True),True)
            lab.freeze("opened.json",dict(seal="abc"),False)
            self.assertRaises(ValueError,lab.execute,False)
            self.assertRaises(ValueError,lab.freeze,"opened.json",dict(seal="def"),True)
            lab.save("result.json",{})
            lab.save("checksum.json",dict(sha256="err"))
            self.assertRaises(ValueError,lab.view)

    def test_time_order_and_next_open(self):
        b=bars()
        r=rules.grid(1)[0]["rule"]
        with self.assertRaises(ValueError):
            rules.schedule(b,10,200,r)
        sched=rules.schedule(b,125,210,r)
        stats,ledger,curve=ev.account("GLD",b,125,210,sched,10)
        self.assertEqual((ledger[0]["entry"],ledger[0]["exit"],ledger[1]["entry"]),("125","130","131"))
        self.assertEqual(len(curve),85)
        self.assertAlmostEqual(ledger[0]["net"],140/135*.999-1.001)
        for trigger in rules.TRIGGERS:
            for gate in rules.FILTERS:
                rule=dict(r,trigger=trigger,gate=gate)
                orig=rules.schedule(b,125,210,rule)
                revised=rules.schedule(b[:170]+list(reversed(b[170:])),125,210,rule)
                for k in orig:
                    self.assertEqual(orig[k][:170],revised[k][:170])

    def test_delay(self):
        b=bars()
        b[124]=b[124]._replace(close=2)
        r=rules.grid(1)[0]["rule"]
        self.assertFalse(rules.schedule(b,125,200,r)["entries"][124])
        self.assertTrue(rules.schedule(b,125,200,r,1)["entries"][124])

    def test_matching_and_mark(self):
        b=bars()
        mask=[True,False,True,True,False,False,True,True,True]
        def runs(seq):
            return sorted((k,len(list(g))) for k,g in groupby(seq))
        for seed in range(5):
            m=ev.shuffle_mask(mask,Random(seed))
            self.assertEqual(runs(m),runs(mask))
            self.assertEqual((m[0],m[-1]),(True,True))
            prices=[x.open for x in b[125:134]]+[b[133].close]
            for fee in (10,20):
                ret,_=ev.mask_return(prices,m,fee)
                self.assertAlmostEqual(ret,ev.replay(b,125,134,m,fee)[0]["total"])

    def test_posthoc_ledger(self):
        b=bars(8)
        first=dict(entry="0",exit="3",reason="signal")
        end=dict(entry="6",exit="7",reason="mark")
        self.assertEqual(lab_report.positions(b,[first,end]),[True]*3+[False]*3+[True]*2)
        self.assertRaises(ValueError,lab_report.positions,b,[first,first])

    def test_data_check(self):
        row=["2022-01-04",2,3,4,1,10,2,3]
        lab_data.validate([row],[row[0]])
        self.assertRaises(ValueError,lab_data.validate,[row,row],[row[0]])
        for bad in (0,-1,float("nan"),float("inf")):
            self.assertRaises(ValueError,lab_data.validate,[row[:3]+[bad]+row[4:]],[row[0]])

    def test_pass_rules(self):
        m=dict(net=.5,edge=.2,benchmark=.3,wins=2,markets=3,stress=.4,delay=.4,
               min_trades=6,without_best=.1)
        self.assertEqual(ev.reasons(m),[])
        for key in ("net","edge","wins","stress","delay","min_trades","without_best"):
            self.assertTrue(ev.reasons(dict(m,**{key:0})))
        self.assertEqual(ev.PLAN["attempts"],ev.PLAN["slots"]*ev.PLAN["rounds"]*3)
