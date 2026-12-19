import unittest


class Winners(unittest.TestCase):
    def test_same_sales_concept(self):
        from winner30.policy import financial
        x=dict(years=[dict(assets=100,contracts=120,operating=20,rd=12),dict(sales=100,operating=10,rd=6)])
        self.assertIsNone(financial(x)["growth"])
        x["years"][1]["contracts"]=100
        f=financial(x)
        self.assertAlmostEqual(f["growth"],.2)
        self.assertAlmostEqual(f["research"],.1)
        self.assertAlmostEqual(f["margin"],1/15)

    def test_exclude_own_industry(self):
        from winner30.policy import peers
        rows=[dict(cik=i,sic="3571",growth=i,momentum=i/10,investment=i/5) for i in range(6)]
        self.assertEqual(peers(rows[0],rows)["sales"],3)
        rows[0]["growth"]=999
        self.assertEqual(peers(rows[0],rows)["sales"],3)
        self.assertIsNone(peers(rows[0],rows[:4])["sales"])

    def test_clock(self):
        from winner30.policy import latest
        fs=[dict(filed="2019-03-01",end="2018-12-31",cik=5),dict(filed="2020-03-01",end="2019-12-31",cik=5)]
        self.assertEqual(latest(fs,"2020-03-01")[5],fs[0])
        self.assertNotIn(5,latest(fs,"2022-05-01"))

    def test_policy_exit(self):
        from winner30.policy import exit_at
        marks=[dict(q=3,price=2.4,bad=False,weak=False),dict(q=6,price=1.5,bad=True,weak=True),
               dict(q=9,price=1.45,bad=True,weak=True)]
        self.assertEqual(exit_at(marks,"double"),3)
        self.assertEqual(exit_at(marks,"trail"),6)
        self.assertEqual(exit_at(marks,"joint"),9)
        self.assertIsNone(exit_at(marks[:2],"joint"))
        self.assertIsNone(exit_at(marks,"hold"))
        self.assertIsNone(exit_at(marks[:2]+[dict(marks[2],price=None)],"joint"))

    def test_no_exit_on_price_alone(self):
        from winner30.policy import exit_at
        m=[dict(q=q,price=.3,bad=None,weak=True) for q in (3,6,9)]
        self.assertIsNone(exit_at(m,"joint"))
        self.assertEqual(exit_at(m,"trail"),3)

    def test_threshold(self):
        from winner30.policy import winner
        self.assertTrue(winner(2.,36))
        self.assertFalse(winner(3.,60))
        self.assertTrue(winner(4.,60))
        self.assertIsNone(winner(None,60))

    def test_two_legs(self):
        from winner30.settle import switch
        self.assertAlmostEqual(switch(2,1.5,0),2.)
        self.assertAlmostEqual(switch(2,1.5,.001),3*(.999/1.001)**2-1)
        with self.assertRaises(ValueError):switch(-1,1.5,0)

    def test_technology_no_backfill(self):
        from winner30.inputs import innovation
        f=dict(acc="r",cik=1,filed="2018-02-01",end="2017-12-31")
        q=dict(acc="p",cik=1,filed="2017-02-01",end="2016-12-31")
        d={"r":dict(**f,topics=dict(adapt=2,replace=1,demand=3,erosion=1)),
           "p":dict(**q,topics=dict(adapt=1,replace=1,demand=1,erosion=0))}
        self.assertEqual(innovation(f,q,d),(1,1))
        self.assertEqual(innovation(f,None,d),(None,None))
        with self.assertRaises(ValueError):innovation(q,f,d)

    def test_price_only_on_completed_days(self):
        from winner30.inputs import strength
        dates=list(range(253))
        prices={i:100+i for i in dates+[253]}
        self.assertAlmostEqual(strength(prices,dates)[0],2.31)
        prices[253]=9999
        self.assertAlmostEqual(strength(prices,dates)[1],2.52)
        del prices[0]
        self.assertEqual(strength(prices,dates),(None,None))

    def test_early_winner(self):
        from winner30.evaluate import early
        self.assertTrue(early(dict(prior=.25)))
        self.assertFalse(early(dict(prior=None)))
        self.assertFalse(early(dict(prior=.26)))

    def test_next_annual(self):
        from winner30.settle import operating
        x=dict(cik=1,end="2020-12-31",filed="2021-02-15")
        b=dict(cik=1,end="2021-12-31",filed="2022-02-10",
               years=[dict(assets=100,contracts=110,operating=20),dict(contracts=100,operating=12)])
        self.assertAlmostEqual(operating(x,[b],"2021-11-30")["sales"],.1)
        self.assertIsNone(operating(x,[b],"2022-02-10"))
        self.assertIsNone(operating(x,[b,b],"2021-11-30"))

    def test_neutral_missing(self):
        from winner30.policy import score
        rows=[dict(cik=i,quality=i,conversion=i,momentum=i,growth=i,margin=i,industry_mom=i,
                   capex=i,sales=i,research=None,rd_change=None,adoption=None,technology=None) for i in range(20)]
        self.assertEqual(score(rows)["innovation"][-1],round(5.5/6,10))

    def test_unknown_winner(self):
        from winner30.evaluate import capture
        x=[dict(net=2.,state="traded"),dict(net=4.,state="unresolved"),dict(net=.1,state="traded")]
        self.assertEqual(capture(x,36),dict(wins=1,known=2,unknown=1))

    def test_same_industry_draw(self):
        from winner30.evaluate import matched
        from random import Random
        rows=[dict(cik=i,sic="3511" if i<3 else "2311",prior=i/10) for i in range(12)]
        ids=matched(rows,[1,2,5],Random(3))
        self.assertEqual(len(set(ids)),3)
        self.assertEqual(sum(i<3 for i in ids),2)
        self.assertTrue(all(i>=3 or rows[i]["prior"]<=.25 for i in ids))

    def test_no_lookahead_on_exit(self):
        from winner30.policy import exit_at
        m=[dict(q=q,price=v,bad=True,weak=True) for q,v in [(3,.70),(6,.71),(9,3.)]]
        self.assertEqual(exit_at(m,"joint"),6)
        self.assertEqual(exit_at(m,"double"),9)

    def test_stress_excludes_unverified(self):
        from winner30.stress import comparable
        a=dict(net=.25,state="traded")
        b=dict(net=.7,state="switched")
        u=dict(net=8,state="unresolved")
        self.assertAlmostEqual(comparable(a,b),.45)
        self.assertIsNone(comparable(u,b))

    def test_dashboard_sanitized(self):
        from winner30.dashboard import encode
        self.assertNotIn("<",encode({"a":"</script>"}))

    def test_outcome_audit(self):
        from winner30.evaluate import validate
        ms,ys=validate()
        self.assertEqual(len(ms),40)
        self.assertEqual(sum("60" in t["periods"] for t in ys),32)

    def test_sale_calendar(self):
        from winner30.followup import draw
        from random import Random
        values={3:{"A":1,"B":2},6:{"A":1,"B":2}}
        got,miss=draw({3:1,6:1},values,Random(42))
        self.assertEqual(got,3)
        self.assertEqual(miss,0)
        got,miss=draw({3:2,6:1},values,Random(42))
        self.assertEqual(got,3)
        self.assertEqual(miss,1)
