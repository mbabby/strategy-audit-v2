import unittest
from copy import deepcopy
from importlib.util import find_spec


class Cycle(unittest.TestCase):
    def test_module(self):
        self.assertIsNotNone(find_spec("cycle26"))

    def test_quarantine_and_evidenced_total(self):
        from cycle26.data import revenue
        bad=dict(contracts=15008000,revenue=121167000)
        self.assertIsNone(revenue(bad,"other",0))
        self.assertEqual(revenue(bad,"0001084991-24-000017",0),121167000)
        self.assertIsNone(revenue(dict(bad,revenue=999),"0001084991-24-000017",0))
        self.assertEqual(revenue(dict(contracts=90,sales=90),"other",0),90)
        self.assertIsNone(revenue(dict(sales=-1),"other",0))

    def test_extreme_denominator(self):
        from cycle26.data import change
        self.assertEqual(change([100,20],[0,-20]),[-10000,-4000])
        self.assertEqual(change([100,10],[120,11]),[2000,100])

    def test_two_year_peer_rule(self):
        from cycle26.data import label
        high=[500,100,20]
        low=[-2000,-800,-100]
        shock=[-2000,-800,-900]
        self.assertEqual(label([high,high]),"R")
        self.assertEqual(label([low,low]),"P")
        self.assertEqual(label([shock,shock]),"M")
        self.assertEqual(label([low,high]),"M")
        self.assertIsNone(label([low,None]))

    def test_unique_cohorts(self):
        from cycle26.data import check,read_plan
        rows=read_plan()
        check(rows)
        rows[-1]["cik"]=rows[0]["cik"]
        with self.assertRaises(ValueError):
            check(rows)

    def test_blind(self):
        from cycle26.data import read_plan
        from cycle26.policy import blind
        x=read_plan()[0]
        self.assertNotIn("peer_d",blind(x,"B"))
        self.assertIn("peer_d",blind(x,"C"))
        self.assertEqual(blind(x,"C"),blind(dict(x,label="P",follow=[],name="future",outcomes=[]),"C"))

    def test_equivalent_actions_merge(self):
        from cycle26.policy import menu
        f=dict(g=-600,d=-201,prior=15,ocf=12,capex=None,rd=2,gross=100,peer_g=0,peer_d=-50)
        few=[dict(features=f,role="confirm")]*49
        self.assertEqual(menu(few),{})
        rules=menu(few*2)
        self.assertEqual(len(rules),3)
        self.assertEqual({x["target"] for x in rules.values()},set("RMP"))

    def test_no_confirmation_in_learning(self):
        from cycle26.policy import learning
        rows=[dict(role=k,label="R") for k in ["confirm","test","learn"]]
        self.assertEqual(learning(rows),rows[-1:])

    def test_balanced_score(self):
        from cycle26.policy import brier
        self.assertEqual(brier([1,0,0],"R"),0)
        self.assertEqual(brier([1,0,0],"P"),2)

    def test_replication_floor(self):
        from cycle26.policy import confirm
        self.assertFalse(confirm([.2]*23)["accept"])
        self.assertFalse(confirm([.2,-.1]*30)["accept"])
        self.assertTrue(confirm([.2]*36)["accept"])
        self.assertFalse(confirm([0]*100)["accept"])

    def test_round_budget_and_no_repeats(self):
        from cycle26.study import slots
        a,b=slots("D2",2,list("abcdefgh"),["b","g"])
        self.assertFalse(set(a)&set(b))
        self.assertEqual(set(a+b),set("acdefh"))
        self.assertEqual((a,b),slots("E2",2,list("abcdefgh"),["b","g"]))

    def test_forecast_normalization(self):
        from cycle26.study import decode
        c=dict(R=10,M=20,P=70,channel="scale")
        self.assertEqual(decode(c)["prob"],[.1,.2,.7])
        with self.assertRaises(ValueError):
            decode(dict(c,P=-1))

    def test_ordinal_auc(self):
        from cycle26.policy import auc
        self.assertAlmostEqual(auc([(.9,"P"),(.7,"R"),(.7,"P"),(1,"M")]),.75)

    def test_confirm_not_seen_by_proposal(self):
        from cycle26.study import examples
        from cycle26.data import read_plan
        rows=read_plan()
        predictions={x["acc"]:dict(C=dict(prob=[.4,.3,.3])) for x in rows}
        a=examples(rows,predictions,"D1",2)
        for x in rows:
            if x["role"]!="learn":
                x["label"]="P"
                x["outcomes"]=None
        self.assertEqual(a,examples(rows,predictions,"D1",2))
        self.assertEqual(len(a),16)
        self.assertTrue(all(x["label"]=="?" for x in examples(rows,predictions,"F1",2)))

    def test_memory_rotates_within_industry(self):
        from cycle26.study import training_view
        from cycle26.data import read_plan
        from cycle26.policy import learning
        rows=read_plan()
        real=learning(rows)
        fake=training_view(rows,"E1")
        self.assertEqual([x["acc"] for x in real],[x["acc"] for x in fake])
        self.assertNotEqual([x["label"] for x in real],[x["label"] for x in fake])
        self.assertEqual(sorted((x["group"],x["label"]) for x in real),
                         sorted((x["group"],x["label"]) for x in fake))

    def test_no_tuning_on_holdout(self):
        from cycle26.study import gate
        m=dict(A=.5,B=.51,C=.50,D=.48,E=.49,F=.49)
        self.assertTrue(all(gate(m,.71,6,[.1,.1,.1],.02,.03,.7).values()))
        self.assertFalse(all(gate(dict(m,D=.5),.71,6,[.1,.1,.1],.02,.03,.7).values()))
        self.assertFalse(all(gate(m,.71,6,[.1,-.01,.1],.02,.03,.7).values()))

    def test_filings_select_causal_sentences(self):
        from cycle_text import extract
        body=" ".join(["Revenue declined due to weaker customer demand, lower shipments and aggressive price discounts."]*3)
        cards=extract(body,"A shortage of components could cause our competitors to gain significant market share.","TEST CORP")
        self.assertEqual(len(cards),2)
        self.assertEqual([x["section"] for x in cards],["7","1A"])
        self.assertEqual(extract("See financial statements.",None,"ABC"),[])

    def test_attestation_has_no_future(self):
        from cycle_text import prompt
        from cycle26.data import read_plan
        x=read_plan()[-1]
        t=prompt(x,["a","b"])
        self.assertEqual(t,prompt(dict(x,actual=123,label="M",follow=[],outcomes=[]),["a","b"]))
        self.assertNotIn(x["acc"],t)

    def test_independent_cohort(self):
        import replay_cycle as rc
        rows=rc.sample()
        self.assertEqual(len(rows),880)
        f=deepcopy(next(x for x in rows if x["label"]))
        f["follow"][0]["values"][1]+=f["before"][0]
        with self.assertRaises(AssertionError):
            rc.verify_row(f)

    def test_unreported_bounds_preserve_weights(self):
        from cycle_report import limits
        r=limits([.5,.4,.1],[.2,.3,.5])
        self.assertLess(r[0],0)
        self.assertGreater(r[1],0)
        self.assertEqual(limits([.5,.4,.1],[.5,.4,.1]),(0.,0.))

    def test_low_cost_control_ignores_unseen(self):
        from cycle_report import control,read_plan
        rows=read_plan()
        one=control(rows)
        self.assertEqual(len(one),400)
        for x in rows:
            if x["role"]!="learn":
                x["label"]="P"
        self.assertEqual(one,control(rows))
        for p in one.values():
            self.assertAlmostEqual(sum(p),1.)
            self.assertGreater(min(p),0)

    def test_release(self):
        import cycle_report as report
        from unittest.mock import patch
        with patch.object(report,"ARCHIVE","bad"):
            with self.assertRaises(ValueError):
                report.dashboard()
        d=report.dashboard()
        self.assertEqual(len(d["firms"]),400)
        self.assertEqual(len(d["evidence"]),16)
        self.assertEqual(len(d["trace"]),36)
        self.assertEqual(d["calls"],112)
        self.assertEqual(sum(d["labels"].values()),284)
        self.assertFalse(d["trading"])
        self.assertEqual(d["sensitivity"]["pairs"]["DC"]["industries"],0)
        for z in d["sensitivity"]["review80"].values():
            self.assertEqual(sum(z.values()),80)
        self.assertLess(d["sensitivity"]["same_group"]["C"],d["sensitivity"]["same_group"]["L"])
        from replay_cycle import replay
        for a,v in replay().items():
            self.assertAlmostEqual(d["loss"][a],v)
