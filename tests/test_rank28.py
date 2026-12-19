import unittest
from copy import deepcopy


class Ranking(unittest.TestCase):
    def test_no_future_price(self):
        from rank28.policy import indicators
        days=list(range(254))
        market={i:100+i%7 for i in days}
        bars={i:100+i for i in days}
        original=indicators(days[:253],market,bars)
        bars[253]=0
        self.assertEqual(indicators(days[:253],market,bars),original)
        self.assertAlmostEqual(original["momentum"],2.31)
        self.assertIsNone(indicators(days[:253],market,{})["beta"])

    def test_ranks_ignore_absent(self):
        from rank28.policy import percentiles
        self.assertEqual(percentiles([0,1,1,2,None]),[0,.5,.5,1,.5])
        self.assertEqual(percentiles([None,None]),[.5,.5])

    def test_no_future_earnings(self):
        from rank28.policy import features
        with self.assertRaises(ValueError):
            features(dict(filed="2020-01-01"),"2020-01-01",{},{})

    def test_pair_constraints(self):
        from rank28.policy import allowed
        a=dict(sector="resources",beta=1.,vol=.30,cik=1)
        b=dict(a,cik=2)
        self.assertTrue(allowed(a,b))
        for change in [dict(beta=1.4),dict(vol=.41),dict(sector="other"),dict(cik=1),dict(vol=None)]:
            self.assertFalse(allowed(a,dict(b,**change)))

    def test_grounding(self):
        from rank28.evidence import grounded
        cards={"erosion":dict(text="Reported lower sales following the loss of a major client.",section="7",conditional=False)}
        vote=dict(id="erosion",phrase="lower sales following the loss",state="realized")
        self.assertTrue(grounded(cards,vote))
        for bad in [dict(phrase="a future collapse"),dict(id="unknown"),dict(state="unknown")]:
            self.assertFalse(grounded(cards,dict(vote,**bad)))
        cards["erosion"]["conditional"]=True
        self.assertFalse(grounded(cards,vote))

    def test_month_block(self):
        from rank28.score import block
        self.assertTrue(all(abs(v-.03)<1e-10 for v in block([.03]*120)))
        with self.assertRaises(ValueError):block([1,2])

    def test_penalty_reorders_without_veto(self):
        from rank28.policy import priority,holdings,FACTORS
        pool=[dict(cik=i,**{k:i for k in FACTORS}) for i in range(26)]
        pairs=[[i,25-i] for i in range(6)]
        self.assertEqual(priority(pool,pairs,set()),pairs)
        self.assertEqual(priority(pool,pairs,{22})[:4],pairs[:3]+[pairs[4]])
        self.assertEqual(len(set(holdings(pairs[:4]))),20)
        for bad in [[[1,21],[2,21]],[[1,21],[1,22]],[[0,3]]]:
            with self.assertRaises(ValueError):holdings(bad)

    def test_flags_fail_closed(self):
        from rank28.score import flags,MODEL
        m=dict(pairs=[[0,20]])
        pin=dict(binding="x",slots={"r0":20})
        rec=dict(model=MODEL,binding="x",rows={"r0":dict(id="strain",state="realized",
                 grounded=True,finding="cost increase",falsifier="cost falls")})
        self.assertEqual(flags(m,pin,rec),{20})
        with self.assertRaises(ValueError):flags(m,pin,dict(rec,binding="y"))
        with self.assertRaises(ValueError):flags(m,dict(pin,slots={"r0":21}),rec)
        bad=deepcopy(rec)
        bad["rows"]["r0"]["state"]="hypothetical"
        with self.assertRaises(ValueError):flags(m,pin,bad)

    def test_isolation(self):
        from rank28.inputs import PLAN,load
        from rank28.policy import candidates
        from rank28.score import controls
        for i,m in enumerate(load(PLAN)["payload"]["months"]):
            self.assertFalse({"outcome","net","trap","returns"}&set(m["pool"][0]))
            self.assertEqual(m["pairs"],candidates(m["pool"]))
            self.assertTrue(all(len(v)==min(4,len(m["pairs"])) for v in
                                controls(m["pool"],m["pairs"],i).values()))
