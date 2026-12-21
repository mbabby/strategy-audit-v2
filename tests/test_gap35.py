import unittest


class Timing(unittest.TestCase):
    def test_no_same_day(self):
        from gap35.panel import eligible
        self.assertTrue(eligible("2024-05-01","2024-05-06","2024-05-07"))
        self.assertFalse(eligible("2024-05-06","2024-05-06","2024-05-07"))
        self.assertFalse(eligible("2024-04-01","2024-05-06","2024-05-07"))

    def test_no_pending_in_calibration(self):
        from gap35.panel import history
        rows=[dict(symbol='X',released=d,actual=100,market=90,guide=80)
              for d in ('2023-01-02','2023-03-02','2023-05-02')]
        a=history(rows,"X","2023-03-02")
        self.assertEqual(len(a),1)
        self.assertEqual(a[0],[11.1111,25.0])
        self.assertEqual(history(rows,"Y","2024-02-02"),[])

    def test_interval(self):
        from gap35.panel import midpoint
        self.assertEqual(midpoint([2,4]),3)
        with self.assertRaises(ValueError):
            midpoint([100,50])

    def test_only_price_as_of(self):
        from gap35.panel import bars
        days=[["2023-01-01",10,0],["2023-01-02",20,0],["2023-01-03",21,0],["2023-01-04",30,0]]
        self.assertEqual(bars(days,"2023-01-03",1),("2023-01-02","2023-01-04","2023-01-04"))
        with self.assertRaises(ValueError):
            bars(days,"2023-01-04",1)


class Inference(unittest.TestCase):
    def test_blind(self):
        from gap35.study import jobs
        x=dict(symbol="UNDISCLOSED",key="2026-test",actual=123456,fin=[2,3],role="optics",
               surpriseHistory=[[1,2]],consensusGrowth=777,guideGrowth=222,rangeWidth=4)
        a={j["arm"]:j for j in jobs(x)}
        self.assertEqual(len(a),3)
        for j in a.values():
            for hidden in ("UNDISCLOSED","123456","2026-test"):
                self.assertNotIn(hidden,j["text"])
        self.assertNotIn("777",a["blind"]["text"])
        self.assertIn("777",a["full"]["text"])
        self.assertNotIn("optics",a["anchors"]["text"])
        self.assertIn("optics",a["full"]["text"])

    def test_binding(self):
        from gap35.study import validate
        j=dict(binding='a')
        for b,prob in [('b',50),('a',-1),('a',True)]:
            with self.assertRaises(ValueError):
                validate(j,dict(binding=b,reply=dict(growthBp=500,beat=prob,up=55)))


class Payoffs(unittest.TestCase):
    def test_previous_close_only(self):
        from gap35.score import payoff
        self.assertAlmostEqual(payoff(1.05,1.04,0),1.04-1-.0057)
        self.assertAlmostEqual(payoff(1.05,1.04,1),1.05*.999/1.001-1-.0057)

    def test_threshold(self):
        from gap35.score import gate
        self.assertEqual(gate(101,100,60,60),1)
        self.assertEqual(gate(100.3,100,90,99),0)
        self.assertEqual(gate(105,100,55,55),0)
        self.assertEqual(gate(120,100,90,45),0)


class Archive(unittest.TestCase):
    def test_expanded_bias(self):
        from gap35.panel import prepare
        cases,truth,excluded=prepare()
        self.assertEqual(len(cases),53)
        self.assertEqual(len(excluded),3)
        for x,y in zip(cases,truth):
            self.assertEqual(x["key"],y["key"])
            self.assertLess(x["mark"],x["entry"])
            self.assertLess(x["entry"],y["released"])
            self.assertLess(y["released"],y["reactionDay"])
            self.assertLess(y["reactionDay"],y["exit"])
            for k in ["actual","reactionDay","holding","exit","drift","nextGuide"]:
                self.assertNotIn(k,x)
            self.assertLessEqual(len(x["surpriseHistory"]),4)
        self.assertEqual(cases[0]["market"],cases[0]["calibrated"])

    def test_percent_error(self):
        from gap35.score import loss
        self.assertAlmostEqual(loss(108,120),10)
        with self.assertRaises(ValueError):
            loss(100,0)

    def test_price_offset(self):
        from gap35.score import excess
        self.assertAlmostEqual(excess([1.13,1.08]),.05)

    def test_equal_rounds(self):
        from gap35.score import average
        r=[dict(round=1,amount=4),dict(round=1,amount=6),dict(round=2,amount=1)]
        self.assertEqual(average(r,lambda x:x["amount"]),3)

    def test_only_post_release(self):
        from gap35.score import after
        from gap35.panel import prepare
        x,y,_=prepare()
        a=after(x[0],y[0])
        self.assertEqual(a["next"],5300)
        self.assertAlmostEqual(a["surprise"],100*(y[0]["actual"]/5300-1))

    def test_score(self):
        from gap35.score import evaluate
        z=evaluate()
        self.assertEqual(sum(z['reaction'][k]['n'] for k in ('beat','miss')),53)
        self.assertEqual(len(z['rounds']),14)
        self.assertTrue(all(x['count'] in (3,4) for x in z['rounds']))


class Storage(unittest.TestCase):
    def test_view_as_known(self):
        from gap35.database import build,lookup
        import sqlite3
        db=sqlite3.connect(":memory:")
        build(db)
        build(db)
        self.assertEqual(db.execute('select count(*) from consensus').fetchone()[0],73)
        self.assertEqual(db.execute('select count(*) from guidance').fetchone()[0],60)
        self.assertEqual(lookup(db,'NVDA','2025-08-25')[-1]["estimate"],46030)
        self.assertEqual(lookup(db,'NVDA','2025-08-26')[-1]["estimate"],46140)
        self.assertIsNone(lookup(db,'NVDA','2025-08-26')[-1]["actual"])
        self.assertEqual(lookup(db,'NVDA','2025-08-28')[-2]["actual"],46743)
        self.assertEqual(lookup(db,'XXX','2025-08-28'),[])

    def test_database_refuses_overwrite(self):
        import sqlite3
        from gap35.database import build
        db=sqlite3.connect(":memory:")
        build(db)
        db.execute("update consensus set value=0")
        with self.assertRaises(ValueError):
            build(db)


class Attribution(unittest.TestCase):
    def test_equal_number_of_picks(self):
        from gap35.stress import matched
        x=[dict(round=1,post=dict(holding=a),invest=dict(full=i)) for a,i in [(1,1),(0,0)]]
        self.assertAlmostEqual(matched(x,2000),.5,delta=.05)

    def test_replay(self):
        from gap35.cli import audit
        z=audit()
        self.assertEqual(z['combined']['n'],53)


class ReportUI(unittest.TestCase):
    def test_full_history(self):
        from gap35.dashboard import page
        from gap35.cli import audit
        s=page(audit())
        self.assertEqual(s.count('data-firm='),53)
        self.assertIn("2026-08-27",s)
        self.assertIn('href="https://',s)
        self.assertNotIn('src="https://',s)


class Isolation(unittest.TestCase):
    def test_sensitivity_to_outcome_never_changes_positions(self):
        from gap35.score import positions
        x=dict(market=100,guide=105,prior=90,calibrated=99)
        r=dict(full=dict(growthBp=2000,beat=70,up=70))
        self.assertEqual(positions(x,r),positions(dict(x,actual=999,drift=900),r))
        self.assertEqual(positions(x,r)[1]['full'],1)

    def test_changing_industry_info_only_affects_informed_groups(self):
        from gap35.study import jobs
        from gap35.panel import prepare
        x=prepare()[0][0]
        a={j['arm']:j['binding'] for j in jobs(x)}
        b={j['arm']:j['binding'] for j in jobs(dict(x,fin={"new":1}))}
        self.assertEqual(a['anchors'],b['anchors'])
        self.assertNotEqual(a['full'],b['full'])
        self.assertNotEqual(a['blind'],b['blind'])


class Sizing(unittest.TestCase):
    def test_half_allocation_is_half_excess(self):
        from gap35.sizing import weighted
        a=weighted(1.1,1,50)
        self.assertAlmostEqual(a,0.5*(1.1*.999/1.001-1)-.0057)
        with self.assertRaises(ValueError):
            weighted(1.1,1,120)

    def test_constant_scores_no_timing(self):
        from gap35.sizing import scenario
        rows=[dict(round=1,truth=dict(holding=[v,1]),votes=dict(full=dict(up=51))) for v in (1.3,.9)]
        self.assertAlmostEqual(scenario(rows,'full')["matchedDiff"],0)


class CommandLine(unittest.TestCase):
    def test_dashboard_command(self):
        from gap35.cli import run
        from types import SimpleNamespace
        from gap35.panel import DOC
        run(SimpleNamespace(task="dashboard",as_of=None,input=None))
        self.assertTrue((DOC.parent/"runs/v35.html").exists())
