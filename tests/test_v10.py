from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lab_rules
import market
from transport import digest
from v10 import evaluate as ev, feeds, study, reports, journal


class Matching(unittest.TestCase):
    def test_capital_days_by_stratum(self):
        cells=[(("2025","up",3),.8),(("2025","up",3),.8),(("2025","down",3),.8),
               (("2026","up",3),.8),(("2026","up",6),.4)]
        diff,act,ctl,_=ev.matched([True,False,True,False,True],cells,[.02,-.01,.01,.01,.01],0)
        self.assertEqual(ctl,[.4,.4,.8,0.,.4])
        for key,w in cells:
            self.assertAlmostEqual(sum(x-y for x,y,(g,_) in zip(act,ctl,cells) if g==key),0)
        self.assertAlmostEqual(sum(diff),.012)

    def test_flat_and_cost(self):
        cells=[(("2025","down",2),1.)]*4
        args=([True,True,False,False],cells,[0.]*4)
        self.assertEqual(sum(ev.matched(*args,0)[0]),0.)
        self.assertLess(sum(ev.matched(*args,20)[0]),sum(ev.matched(*args,10)[0]))
        self.assertEqual(ev.matched([False]*4,cells,[.2]*4,10)[0],[0.]*4)

    def test_features_use_only_past(self):
        b=[market.DailyBar("2026-01-01",1.,100+i,None,102+i,99+i,5,1,100+i) for i in range(160)]
        cell=ev.features(b,140,252)
        self.assertEqual(cell[0][1],"up")
        b[140]=b[140]._replace(close=.1)
        self.assertEqual(cell,ev.features(b,140,252))
        self.assertLessEqual(cell[1],1)
        self.assertEqual(ev.features(b,141,252)[0][1],"down")

    def test_mask_at_execution_and_reset(self):
        sig=dict(entries=[False,True,False,False,False],exits=[False,False,False,True,False])
        self.assertEqual(ev.mask(sig,2,5),[True,True,False])
        self.assertEqual(ev.mask(sig,3,5),[False,False])

    def test_zero_significance(self):
        self.assertEqual(ev.adjusted([{"2026-01-01":0.}]),1.)
        self.assertEqual(len(ev.GROUPS)*ev.PLAN["rounds"]*ev.PLAN["slots"]*3,ev.PLAN["attempts"])


class Protocol(unittest.TestCase):
    def test_prevent_validation_leak(self):
        row=dict(arm="C",valid=True,id="US-C11",batch="US",idea=lab_rules.grid(1)[1],
                 dev=dict(fail=["x"],metrics=None),test=dict(secret="unseen"))
        records=study.memory([row])
        self.assertNotIn("unseen",str(records))
        for a in "BC":
            self.assertNotIn("failures",study.context("CN",a,1,[],records))
        self.assertNotIn("failures",study.context("CN","B",2,[],records))
        ctx=study.context("CN","C",2,[],records)
        self.assertEqual(ctx["failures"][0]["id"],row["id"])
        self.assertNotIn("unseen",str(ctx))
        self.assertFalse(set(feeds.DEV["CN"])&set(feeds.TEST["CN"]))

    def test_chain_tamper(self):
        with TemporaryDirectory() as tmp,patch.object(study,"ROOT",Path(tmp)),patch.object(study,"MEMORY",Path(tmp)):
            feeds.write(study.ROOT/"protocol.json",dict(seed=digest([])))
            feeds.write(study.MEMORY/"v9.json",[])
            self.assertEqual(journal.history(),[])
            feeds.write(study.MEMORY/"US.json",dict(previous="bad",failures=[]))
            self.assertRaises(ValueError,journal.history)

    def test_restart_and_seal(self):
        with TemporaryDirectory() as tmp,patch.object(study,"ROOT",Path(tmp)),patch.object(lab_rules,"propose") as model:
            model.return_value=dict(ideas=lab_rules.grid(2))
            study.request("test",{},False)
            study.request("test",{},True)
            self.assertEqual(model.call_count,1)
            self.assertRaises(ValueError,study.request,"test",dict(change=1),True)
            feeds.write(study.ROOT/"opened.json",{})
            self.assertRaises(ValueError,study.execute,"run")
            self.assertRaises(FileNotFoundError,study.request,"missing",{},True)
            self.assertEqual(model.call_count,1)

    def test_rejected_slots_do_not_disappear(self):
        row=dict(arm="C",batch="CN",step=3,external=False,delta={},passed=False,
                 dev=dict(fail=["x"]),test=dict(metrics=None))
        group=reports.summary([row])
        self.assertEqual((group["slots"],group["tested"],group["edge"]),(1,0,None))

    def test_date_and_price_guard(self):
        r=["2025-01-03",2,3,4,1,45,2.2,3.2]
        feeds.check([r],[r[0]])
        for bad in (float("nan"),0,-1):
            self.assertRaises(ValueError,feeds.check,[r[:5]+[bad]+r[6:]],[r[0]])
        self.assertRaises(ValueError,feeds.check,[r,r],[r[0],r[0]])
        self.assertRaises(ValueError,feeds.check,[r],["2025-01-04"])
        self.assertRaises(ValueError,feeds.check,[r[:6]+[4,3]],[r[0]])
        self.assertRaises(ValueError,feeds.refresh,"2999-12-01")
