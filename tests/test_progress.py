import unittest
from importlib.util import find_spec
from copy import deepcopy


class Progress(unittest.TestCase):
    def test_package(self):
        self.assertIsNotNone(find_spec("progress25"))

    def test_bridge_identity(self):
        from progress25.data import bridge
        before=[100,10,20,5]
        after=[125,10,17,9]
        x=bridge(before,after,100)
        self.assertAlmostEqual(sum(x[:2]),-200)
        self.assertAlmostEqual(sum(x[2:]),-700)
        self.assertEqual(x[2:],[-300,-400])

    def test_packet_never_sees_label(self):
        from progress25.data import packet
        row=dict(features={"prior":[1,2,3]},actual=[1,1,1],bridge=[2]*4,acc="123",reported="2018")
        self.assertEqual(packet(row),{"prior":[1,2,3]})

    def test_reserved(self):
        from progress25.data import PLAN,check
        from progress25.study import load
        rows=load(PLAN)["payload"]["rows"]
        check(rows)
        self.assertEqual(len(set(x["cik"] for x in rows)),480)
        self.assertEqual(sum(x["stage"]>=5 for x in rows),240)
        conflict=deepcopy(rows)
        conflict[-1]["cik"]=rows[0]["cik"]
        with self.assertRaises(ValueError):
            check(conflict)
        rows[10]["reported"]=rows[10]["filed"]
        with self.assertRaises(ValueError):
            check(rows)

    def test_rules_bounded_and_one_target(self):
        from progress25.methods import apply
        f=dict(margin=-50,base=[10,20,30],prior=[1,2,3],cash=-1,spend=1,ocf_change=2,capex_effect=-3)
        rule=dict(metric="margin",when="loss",action="up")
        self.assertEqual(apply(f,[0,290,2],[rule]),[10,320,32])
        self.assertEqual(apply(dict(f,margin=50),[0,290,2],[rule]),[10,310,32])

    def test_strict_confirmation(self):
        from progress25.methods import decide
        win=[[.1]*3 for _ in range(18)]
        self.assertTrue(decide(win,win,1.)["accept"])
        for x in ([],[[0]*3]*20,[[.3,.3,-.1]]*20,[[1]*3]+[[0]*3]*20,win[:9]):
            self.assertFalse(decide(win,x,1.)["accept"])
        self.assertFalse(decide([[0]*3]*20,win,1.)["accept"])

    def test_no_future_in_memory(self):
        from progress25.methods import visible
        rows=[dict(stage=s,reported=t,actual=[1]) for s,t in [(0,"2014-04-30"),(0,"2014-05-01"),(1,"2014-04-20"),(5,"2014-01-02")]]
        self.assertEqual(visible(rows,1),[rows[0]])
        with self.assertRaises(ValueError):
            visible(rows,5)

    def test_placebo_preserves_channel_counts(self):
        from progress25.methods import reveal
        items=[dict(i=i,driver=str(i)) for i in range(5)]
        self.assertEqual(reveal(items,"D"),items)
        self.assertTrue(all(x["driver"]=="hidden" for x in reveal(items,"C")))
        shuffled=reveal(items,"E")
        self.assertEqual(sorted(x["driver"] for x in shuffled),list("01234"))
        self.assertTrue(all(x["driver"]!=str(x["i"]) for x in shuffled))

    def test_forecast_keys(self):
        from progress25.study import decode
        data={f"r{j}":dict(sales=2,margin=-10,fcf=0) for j in range(16)}
        self.assertEqual(decode(data)[0],[200,-300,0])
        data["r1"]["margin"]=-11
        with self.assertRaises(ValueError):
            decode(data)
        del data["r1"]
        with self.assertRaises(ValueError):
            decode(data)

    def test_confirmation_cannot_choose(self):
        from progress25.study import select
        self.assertEqual(select([.01,.02],[True,True]),1)
        self.assertEqual(select([.02,.02],[True,True]),0)
        self.assertEqual(select([.02,.01],[False,True]),1)
        self.assertIsNone(select([.02,.01],[False,False]))

    def test_driver_interpretation(self):
        from progress25.methods import driver
        for v,expected in (([300,-500,10,30],"cost_up"),([0,0,10,-80],"capex_up"),
                           ([1,1,-200,110],"ocf_down"),([0,0,0,0],"unknown")):
            self.assertEqual(driver(dict(bridge=v)),expected)

    def test_learning_gate(self):
        from progress25.study import pass_tests
        ok=dict(A=1.2,B=1.,C=.99,D=.95,E=1.)
        self.assertTrue(all(pass_tests(ok,210,4,[.1]*3,[.01]*3).values()))
        for m,n,w,g,s in [(ok,190,5,[.01]*3,[.01]*3),(ok,205,3,[.01]*3,[.01]*3),
                          (ok,220,5,[.1,-.1,.2],[.01]*3),(dict(ok,C=.94),220,4,[.1]*3,[.01]*3),
                          (ok,215,5,[.1]*3,[0]*3)]:
            self.assertFalse(all(pass_tests(m,n,w,g,s).values()))

    def test_rule_requires_cited_example(self):
        from progress25.study import validate
        x=dict(metric="fcf",action="half",when="burn",batch=1,case=1,mechanism="ocf_down",
               hypothesis="cash falls",rival="costs rise",falsifier="cash rises")
        seen=[dict(batch=1,i=1)]
        self.assertTrue(validate(x,seen,[]))
        self.assertFalse(validate(x,seen,[["fcf","burn","half"]]))
        self.assertFalse(validate(dict(x,case=3),seen,[]))
        self.assertFalse(validate(dict(x,action="shell"),seen,[]))

    def test_balanced_years(self):
        from progress25.study import balanced
        self.assertAlmostEqual(balanced([[.5],[1.,1.,1.]]),.75)
        with self.assertRaises(ValueError):
            balanced([[],[1.]])

    def test_plateau(self):
        from progress25.study import speedup
        self.assertEqual(speedup([1,1,1,1]),0)
        self.assertEqual(speedup([1,2,3,4]),2)
        self.assertLess(speedup([3,4,2,3]),0)

    def test_independent_financial_bridge(self):
        import replay_progress as rp
        plan=rp.inputs()
        self.assertEqual(len(plan),480)
        bad=deepcopy(next(x for x in plan if x["actual"]))
        bad["after"][3]+=bad["assets"]*.01
        with self.assertRaises(AssertionError):
            rp.reconcile(bad)

    def test_paired_issuer_votes(self):
        from progress25.methods import grade
        g=grade([[1,1,1],[-1,0,-1],[1,0,-1],[0,0,0]])
        self.assertEqual((g["n"],g["wins"],g["p"]),(2,1,.75))

    def test_prefix_negative_control(self):
        from progress_report import prefix_check
        rows=[dict(stage=0,reported="2014-03-30",actual=[1],features={"prior":[3]}),
              dict(stage=1,reported="2015-07-01",actual=[2],features={"prior":[4]})]
        self.assertEqual(prefix_check(rows,1),1)
        with self.assertRaises(ValueError):
            prefix_check(rows,1,extract=lambda r:[r["features"],r["actual"]])

    def test_placebo_signs_preserve_repeats(self):
        from progress_report import stress
        same=[[[.2]*3]*15,[[.2]*3]*15]
        r=stress([(same,same,1.)],256)
        self.assertGreater(r["naive"],0)
        self.assertLess(r["strict"],r["naive"])
        self.assertEqual(r,stress([(same,same,1.)],256))
        zeros=[[0]*3]*15
        self.assertEqual(stress([([zeros],[zeros],1.)],32)["naive"],0)

    def test_mechanism_counts_abstention(self):
        from progress_report import mechanism
        rows=[dict(actual=[1],features=dict(margin=1,prior=[0]*3,cash=1,spend=1,ocf_change=0,capex_effect=0),bridge=[100,-5,10,-2])]
        r=mechanism(rows,dict(when="all",mechanism="scale_up"))
        self.assertEqual((r["n"],r["hits"]),(1,1))
        self.assertIsNone(mechanism(rows,dict(when="all",mechanism="unknown"))["rate"])
        self.assertIsNone(mechanism(rows,dict(when="loss",mechanism="scale_up"))["rate"])

    def test_economic_rate_weights_matched_filings(self):
        from progress_report import channel_review
        a=dict(when="all",mechanism="cost_up")
        b=dict(when="all",mechanism="unknown")
        f=dict(margin=1,prior=[0]*3,cash=1,spend=1,ocf_change=0,capex_effect=0)
        held=[dict(actual=[1],features=f,bridge=[0,-3,0,0]),dict(actual=[1],features=f,bridge=[10,0,0,0])]
        sample=[dict(path="D1",round=1,arm="D",chosen=0,options=[a,b],child=[a],screen_scores=[.01,0])]
        z=channel_review(held,sample)
        self.assertEqual((z["hits"],z["n"],z["rate"]),(1,2,.5))
        self.assertEqual(z["unique"],1)

    def test_null_candidate_is_not_a_success(self):
        from progress_report import channel_review
        empty=channel_review([],[])
        self.assertEqual(empty["n"],0)
        self.assertIsNone(empty["rate"])

    def test_page_assets_exist(self):
        import server
        for route in ["/progress","/progress.js"]:
            file,kind=server.STATIC[route]
            self.assertTrue((server.BASE.parent/"web"/file).is_file())
            self.assertTrue(kind.startswith("text/"))

    def test_all_proposal_histories_reconstructed(self):
        from progress_report import example_log
        from progress25.methods import reveal
        rows=[dict(stage=0,slot=i,acc=str(i),reported="2014-03-01",actual=[1,1,1],bridge=[1,0,0,0],
                   features=dict(prior=[0]*3,base=[0,0,0],cash=0,spend=1,margin=0,ocf_change=1,capex_effect=0))
              for i in range(4)]
        log=example_log(rows,{str(i):[[0,0,0]]*3 for i in range(4)},dict(parent=[],arm="C",round=1))
        self.assertEqual(len(log),4)
        self.assertEqual(log[2]["true_driver"],"scale_up")
        self.assertEqual(log[2]["visible"]["driver"],"hidden")

    def test_equivalent_flags_not_two_ideas(self):
        from progress_report import signature
        rule=dict(metric="sales",action="down",when="slump")
        self.assertEqual(signature(rule),signature(dict(rule,when="sales_down")))
        self.assertNotEqual(signature(rule),signature(dict(rule,when="sales_up")))

    def test_gate_stages_are_nested(self):
        from progress_report import stress,one_shot
        yes=[[1]*3]*16
        no=[[-1]*3]*16
        items=[([yes,no],[no,yes],1.,1)]
        self.assertEqual(one_shot(items),dict(chosen=1,improved=0,harmed=1,tied=0))
        counts=stress(items,128)
        self.assertTrue(counts["screen"]>=counts["confirmation"]>=counts["strict"])
        self.assertEqual(stress([([yes],[[[0]*3]*16],1.,1)],128)["confirmation"],0)

    def test_release_integrity(self):
        import progress_report as pr
        import replay_progress as rp
        from contextlib import redirect_stdout
        from io import StringIO
        bundle=pr.verified()
        data=pr.dashboard(bundle)
        self.assertEqual(len(data["issuers"]),240)
        self.assertEqual(data["n"],sum(x["actual"] is not None for x in data["issuers"]))
        self.assertEqual(data["calls"],126)
        with redirect_stdout(StringIO()):
            independent=rp.replay()
        for a in independent:
            self.assertAlmostEqual(independent[a],data["loss"][a])
        self.assertFalse(data["trading"] or data["forward"])

    def test_edited_response_fails_replay(self):
        from progress25.study import load,OUT,PLAN,Book,predict
        data=load(OUT)["payload"]
        row=data["records"]["exam-0-0"]["reply"]["r0"]
        row["margin"]=0 if row["margin"] else 1
        with self.assertRaises(ValueError):
            predict(Book(data),load(PLAN)["payload"]["rows"][240:],"exam")

    def test_no_repeat_after_scoring(self):
        from progress25.study import run,OUT
        self.assertTrue(OUT.is_file())
        with self.assertRaisesRegex(ValueError,"already scored"):
            run()

    def test_sales_conflict_quarantined(self):
        from progress_quality import conflicts,require_clear
        good={"revenue":100,"contracts":100}
        bad={"revenue":100,"contracts":12}
        self.assertEqual(conflicts([good,{"sales":12}]),{})
        self.assertEqual(conflicts([good,bad]),{"1":bad})
        with self.assertRaises(ValueError):
            require_clear([bad])

    def test_extreme_denominator_sensitivity(self):
        from progress_quality import sensitivity
        rows=[dict(acc=str(i),stage=5+i//2,actual=[0]*3) for i in range(10)]
        cases=[dict(acc=x["acc"],loss=dict(A=1000 if i==1 else 1,B=1)) for i,x in enumerate(rows)]
        d=sensitivity(rows,cases,{"0"})
        self.assertEqual(d["max_case"],"1")
        self.assertEqual(d["drop_max"]["A"],1)
        self.assertEqual(d["clear"]["n"],9)
        self.assertEqual(d["median"]["A"],1)

    def test_non_promoted_candidates_remain_visible(self):
        from progress_report import verified,shadow_check,review
        bundle=verified()
        q=review(bundle)
        x=shadow_check(bundle,[])
        self.assertEqual(len(x),4)
        for j,delta in enumerate(x):
            expected=[v[j] for p,v in bundle[2]["result"]["shadow"].items() if p.startswith("D")]
            self.assertAlmostEqual(delta,sum(expected)/len(expected))
        self.assertNotEqual(shadow_check(bundle,set(q["flags"])|{q["max_case"]}),x)
