import unittest

class Change29(unittest.TestCase):
    def test_timing(self):
        from change29.rules import preceding
        x=dict(cik=1,filed="2021-02-04",end="2020-12-31",acc="a")
        b=dict(cik=1,filed="2020-02-03",end="2019-12-31",acc="b")
        self.assertEqual(preceding(x,[x,b]),b)
        for bad in [dict(b,cik=2),dict(b,filed=x["filed"]),dict(b,end="2017-12-31")]:
            self.assertIsNone(preceding(x,[bad]))
        self.assertIsNone(preceding(x,[b,dict(b,acc="c")]))

    def test_growth_and_price(self):
        from change29.rules import implied
        # A constant stream of 8 growing 2% starting at t=1 gives PV 102 at 10%.
        self.assertAlmostEqual(implied(102,8)[1],.02)
        lo,mid,hi=implied(102,8)
        self.assertLess(lo,mid)
        self.assertLess(mid,hi)
        self.assertEqual(implied(10,0),[None]*3)
        self.assertEqual(implied(1e12,1),[None]*3)

    def test_no_mixing_pairs(self):
        from change29.rules import select
        pairs=[[0,20],[1,21],[2,22],[3,23],[4,24]]
        self.assertEqual(select(pairs,{}),pairs[:4])
        self.assertEqual(select(pairs,{23:-.1,24:.1}),pairs[:3]+[pairs[-1]])
        self.assertEqual(select(pairs[:2],{0:.1}),pairs[:2])

    def test_quote(self):
        from change29.rules import valid
        cards={"strain":"we incurred higher costs of production this quarter"}
        self.assertTrue(valid(cards,"strain","incurred higher costs of production"))
        self.assertFalse(valid(cards,"strain","higher costs of services"))
        self.assertFalse(valid(cards,"demand","higher costs of production"))

    def test_discount(self):
        from change29.rules import spread
        self.assertEqual(spread(.08,[.06,.08,.11]),0)
        self.assertEqual(spread(.08,[.06,.07,None]),0)
        self.assertEqual(spread(.13,[.04,.06,.08]),.1)
        self.assertEqual(spread(.01,[.04,.06,.07]),-.1)

    def test_matching(self):
        from change29.source import lookup
        x=dict(cik=2,end="2023-12-31",filed="2024-02-01",acc="x")
        self.assertEqual(lookup([x],2,"2023-12-30"),x)
        self.assertIsNone(lookup([x],3,"2023-12-30"))
        self.assertIsNone(lookup([x],2,"2024-12-31"))
        self.assertIsNone(lookup([x,x],2,"2023-12-30"))

    def test_delta(self):
        from change29.source import polarity
        b=dict(topics={"demand":1.0})
        self.assertGreater(polarity(b),polarity(dict(topics={"strain":2.0})))

    def test_blind(self):
        from change29.research import payload
        s=dict(previous={"strain":dict(text="prior information",section="7",conditional=False)},
               current={"strain":dict(text="current costs",section="7",conditional=False)},price=450,net=-.3)
        self.assertEqual(payload("D",s),{"strain":"current costs"})
        self.assertEqual(payload("E",s),dict(previous={"strain":"prior information"},current={"strain":"current costs"}))

    def test_cases(self):
        from change29.research import audit_vote
        t=dict(previous={"strain":"pressure from unit costs and wages"},current={"strain":"costs declined during this year"})
        vote=dict(previous="strain",current="strain",old="unit costs and wages",new="costs declined during this",
                  p=20,growth=5,finding="lower expenses",test="margin rises")
        self.assertTrue(audit_vote("E",t,vote))
        self.assertFalse(audit_vote("E",t,dict(vote,old="nonexistent sentence here today")))
        with self.assertRaises(ValueError):
            audit_vote("E",t,dict(vote,p=101))

    def test_protocol_roundtrip(self):
        import json
        from change29.rules import PROTOCOL
        self.assertEqual(json.loads(json.dumps(PROTOCOL)),PROTOCOL)

    def test_apply_only_after_cutoff(self):
        from change29.decide import effects
        r=dict(p=90,growth=-5,grounded=True)
        rec=dict(E=("2022-04-02",r),D=("2022-04-02",dict(grounded=True)))
        x=dict(implied=[.01,.02,.03],growth=.05)
        self.assertEqual(effects("2022-04-01",x,-2,rec),{})
        a=effects("2022-04-02",x,-2,rec)
        self.assertEqual(a["D"],-.10)
        self.assertLess(a["F"],a["E"])
        self.assertGreater(a["H"],0)
        self.assertEqual(effects("2022-04-02",x,-2,dict(E=("2022-04-02",dict(r,grounded=False))))["E"],0)

    def test_next_only(self):
        from change29.settle import label
        f=dict(cik=4,end="2020-12-31",filed="2021-03-01",acc="base",years=[dict(ocf=120,capex=20)])
        y=dict(f,end="2021-12-31",filed="2022-02-15",acc="next",years=[dict(ocf=110,capex=20)])
        self.assertEqual(label(f,[f,y],"2021-03-02")["event"],True)
        self.assertIsNone(label(f,[dict(y,cik=5)],"2021-03-02"))
        self.assertIsNone(label(f,[y],"2022-03-01"))
        self.assertIsNone(label(f,[dict(y,end="2022-12-31")],"2021-03-02"))

    def test_cost_and_traps(self):
        from change29.settle import measure
        x=dict(net=-.21,loss=-.21,delay=-.23,stress=-.22,missing=0,unresolved=0)
        t=dict(legs=[x]*20,spy=dict(net=.10))
        a=measure(t,list(range(20)),"F",12)
        self.assertAlmostEqual(a["net"],-.234)
        self.assertAlmostEqual(a["stress"],-.244)
        self.assertEqual(a["traps"],20)
        self.assertAlmostEqual(measure(t,list(range(20)),"F",6)["net"],-.222)

    def test_history_boundary(self):
        from change29.skill import prior
        z=[dict(known="2019-03-02",bucket=2,event=True),dict(known="2020-01-01",bucket=2,event=False)]
        self.assertEqual(prior(z,"2020-01-01",2),prior(z[:1],"2020-01-01",2))
        self.assertGreater(prior(z,"2020-01-02",2),0)
        self.assertLess(prior(z,"2020-01-02",2),prior(z[:1],"2020-01-02",2))

    def test_auc_ties(self):
        from change29.skill import auc
        self.assertEqual(auc([(1,.7),(0,.7),(0,.2)]),.75)
        self.assertIsNone(auc([(1,.7)]))

    def test_rolling(self):
        from change29.score import spread_stats
        ds=[.02,-.01,.03]
        a=spread_stats(ds,12)
        self.assertEqual(a["wins"],2)
        self.assertAlmostEqual(a["mean"],.04/3)
        self.assertIsNone(a["interval"])
        self.assertAlmostEqual(spread_stats([.01]*120,12)["interval"][0],.01)

    def test_investment_gate(self):
        from change29.score import gate
        stats=dict(mean=.025,interval=[.003,.04],wins=20)
        self.assertFalse(gate(stats,0,0,0.02,.02,0))
        self.assertFalse(gate(stats,210,8,-.001,.02,0))
        self.assertFalse(gate(stats,210,8,.02,.02,1))
        self.assertTrue(gate(stats,210,8,.01,.02,0))

    def test_holdings_permutation(self):
        from change29.decide import shuffled
        from random import Random
        p=[[0,20],[1,21],[2,22],[3,23],[4,24]]
        q=shuffled(p,{21:.20,24:-.40},Random(0))
        self.assertEqual(len(q),4)
        self.assertEqual(len(set(sum(q,[]))),8)

    def test_five_year(self):
        from change29.longterm import realized
        f=dict(cik=1,end="2015-12-31",filed="2016-03-02",years=[dict(ocf=110,capex=10)]*3)
        b=dict(f,acc="next",end="2020-12-31",filed="2021-03-02",years=[dict(ocf=171.051,capex=10)]*3)
        self.assertAlmostEqual(realized(f,[b])["annual"],.10,places=5)
        self.assertIsNone(realized(f,[dict(b,end="2019-12-31")]))
        self.assertIsNone(realized(f,[dict(b,cik=2)]))
        y=dict(b,years=[dict(ocf=5,capex=10)]*3)
        self.assertEqual(realized(f,[y])["annual"],None)

    def test_reject_rewrite(self):
        from change29.cli import accept
        from change29.source import PLAN,load
        data=load(PLAN)["payload"]
        accept(data)
        data["months"][0]["pool"][0]["equity"]=0
        with self.assertRaises(ValueError):accept(data)

    def test_no_markup_from_model(self):
        from change29.dashboard import encode
        import json
        x=dict(finding="</script><img src=x onerror=foo>")
        self.assertNotIn("<",encode(x))
        self.assertEqual(json.loads(encode(x)),x)

    def test_contribution_roundtrip(self):
        import json
        from change29.score import changes
        r=dict(i=0,held=dict(B=[0],F=[1]),stats=dict(F=dict(net=.0088),B=dict(net=0)))
        x=changes([r],[dict(pool=[dict(cik=1,acc="a"),dict(cik=2,acc="b")])],
                  [dict(legs=[dict(net=0),dict(net=.2)])])
        self.assertEqual(x,json.loads(json.dumps(x)))
