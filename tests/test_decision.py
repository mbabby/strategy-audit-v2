import unittest
from copy import deepcopy

class Decision(unittest.TestCase):
    def test_signal_only(self):
        from decision27 import screen,packet
        x=dict(roc=.12,equity=.3,history=[12,20,18],pe=16,margin=.1,yield_fcf=.09,
               sector="energy",vol=.24,acc="hidden",symbol="XYZ",filed="2014-05-01",future=-1)
        y=dict(x,history=[20,16,15],roc=.25,equity=.65)
        self.assertGreater(screen(x),screen(y))
        self.assertEqual(screen(x),screen(dict(x,future=1)))
        self.assertNotIn("hidden",str(packet(x,[])))
        self.assertNotIn("future",str(packet(x,[])))
        self.assertNotIn("XYZ",str(packet(x,[])))

    def test_dual_review(self):
        from decision27 import switch
        a=dict(choice="replace",confidence=71)
        self.assertTrue(switch(a,a))
        self.assertFalse(switch(a,dict(a,choice="unclear")))
        self.assertFalse(switch(dict(a,confidence=59),a))

    def test_time_and_issuer(self):
        from decision27 import check
        x=dict(signal="2020-01-31",entry="2020-02-03",
            pool=[dict(cik=i,filed="2019-03-01",symbol=str(i),margin=1/i,sector="misc",vol=.2)
                  for i in range(1,23)],pairs=[[0,20],[1,21]])
        check(x)
        for key,v in (("filed",x["entry"]),("cik",2),("vol",.7),("sector","other")):
            z=deepcopy(x)
            z["pool"][20][key]=v
            with self.assertRaises(ValueError):check(z)
        with self.assertRaises(ValueError):check(dict(x,pairs=[[0,20],[2,20]]))

    def test_cost_and_delisting(self):
        from decision_score import value,trap
        x=dict(net=.10,loss=-1,stress=.098,delay=.09,unresolved=1,missing=0)
        self.assertAlmostEqual(value(x,"net",500,100000),.095)
        self.assertLess(value(x,"loss",500,100000),-1)
        self.assertIsNone(trap(x,.10))
        self.assertTrue(trap(dict(x,net=-.25,unresolved=0),.10))
        self.assertFalse(trap(dict(x,net=-.25,unresolved=0),-.30))

    def test_no_automatic_failure(self):
        from missing27 import reconcile
        with self.assertRaises(ValueError):reconcile([],[],[])
        from decision_score import passed
        self.assertFalse(passed([.1]*9+[-1],True))
        self.assertFalse(passed([.1]*10,False))

    def test_release_and_selection(self):
        from decision_report import dashboard
        z=dashboard()
        self.assertEqual(len(z["rounds"]),10)
        self.assertEqual(z["extra"]["random_count"],384)
        self.assertEqual(len(z["pairs"]["CA"]["changes"]),5)
        self.assertFalse(z["passed"])
        self.assertFalse(z["live"])
        self.assertEqual(len(z["history"]),116)
        self.assertEqual(sum(x["kind"]=="direct" for x in z["history"]),12)

    def test_frozen_unknown(self):
        from missing27 import files,reconcile
        xs,events,patches=files()
        frozen=deepcopy(xs)
        results=reconcile(xs,events,patches)
        self.assertEqual(xs,frozen)
        self.assertFalse(any(x["label"] for x in results if x["status"]=="bankruptcy"))
        for field,value in [("filed","2030-01-01"),("sales",0),("cik",1)]:
            bad=deepcopy(patches)
            bad[0][field]=value
            with self.assertRaises(ValueError):reconcile(xs,events,bad)
        with self.assertRaises(ValueError):reconcile(xs,events,patches+patches[:1])

    def test_offsets(self):
        from decision_offsets import summary
        from decision_report import dashboard
        from decision27 import DOC,load
        rows=load(DOC/"v27-offsets.json")["payload"]
        stats=summary(rows)
        self.assertEqual(len(stats),12)
        self.assertAlmostEqual(stats[0]["gap"],dashboard()["pairs"]["BA"]["difference"])
        with self.assertRaises(ValueError):summary(rows[:-1])
