import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class Filings(unittest.TestCase):
    def test_avgo_primary_document(self):
        from cloud34.data import supplement
        x=dict(acc="0001730168-26-000016",filed="2026-03-11",sales=None)
        supplement(x)
        self.assertEqual(x["op"],8563000000)
        with self.assertRaises(ValueError):
            supplement(dict(x,sales=1))

    def test_ytd(self):
        from cloud34.data import flow
        self.assertEqual(flow({"4":76},{"3":50},4),26)
        self.assertEqual(flow({"1":17,"2":38},{"1":21},2),17)
        self.assertIsNone(flow({"4":76},{"2":40},4))

    def test_strict_cutoff(self):
        from cloud34.data import known
        rows=[dict(end="2024-03-31",filed="2024-05-03"),dict(end="2024-06-30",filed="2024-08-02")]
        self.assertEqual(known(rows,"2024-08-02"),rows[:1])

    def test_signal_stale(self):
        from cloud34.data import inputs
        self.assertIsNone(inputs([],"2025-03-21",1.5,1.2))

    def test_customer_embargo(self):
        from cloud34.evidence import packet
        d={k:10 for k in ["MSFT","META","GOOG","AMZN"]}
        self.assertFalse(packet("AAOI","2023-03-21",d,[])["links"])
        self.assertTrue(packet("AAOI","2023-09-21",d,[])["links"])
        self.assertFalse(packet("AVGO","2025-12-21",d,[])["links"])

    def test_expire_orders(self):
        from cloud34.evidence import packet
        d={k:10 for k in ["MSFT","META","GOOG","AMZN"]}
        self.assertEqual(packet("VRT","2026-03-21",d,[])["orders"]["organicYoY"],252)
        self.assertFalse(packet("VRT","2026-06-22",d,[])["orders"])
        self.assertEqual(packet("VRT","2026-12-21",d,[])["orders"]["organicYoYGreaterThan"],100)


class Blind(unittest.TestCase):
    def test_mask(self):
        from cloud34.study import jobs
        p=dict(day="2024-09-23",rows=[dict(symbol="A",fin=[11],extra={"a":9},future=999),
                                      dict(symbol="B",fin=[12],extra={"b":8},future=999)])
        a={j["arm"]:j for j in jobs(p)}
        self.assertEqual(len(a),4)
        for j in a.values():
            self.assertNotIn("999",j["text"])
            self.assertNotIn("2024",j["text"])
        self.assertNotIn('"a":',a['plain']['text'])
        self.assertEqual(a['deep']['data']['x0'][-1],{"a":9})
        self.assertEqual(a['sham']['data']['x0'][-1],{"b":8})

    def test_validation(self):
        from cloud34.study import validate
        job=dict(binding="abc",data={"x0":[]})
        with self.assertRaises(ValueError):
            validate(job,dict(binding="old",reply={}))
        with self.assertRaises(ValueError):
            validate(job,dict(binding="abc",reply={"x0":dict(growth=5,margin=2,risk=101,edge=1,driver="orders")}))

    def test_immutable(self):
        from cloud34.study import freeze
        with TemporaryDirectory() as d:
            p=Path(d)/"item"
            freeze(p,{"x":1})
            freeze(p,{"x":1})
            with self.assertRaises(ValueError):
                freeze(p,{"x":2})


class Rolling(unittest.TestCase):
    def test_late_report(self):
        from cloud34.ledger import resolve
        f=dict(end="2024-06-30",filed="2024-08-01",sales=110,op=11)
        r=dict(end="2024-03-31",priorSales=100,priorMargin=14)
        self.assertIsNone(resolve(r,[f],"2024-08-01"))
        y=resolve(r,[f],"2024-08-02")
        self.assertEqual(y["growth"],10)
        self.assertTrue(y["bad"])
        self.assertIsNone(resolve(r,[dict(f,end="2024-09-30")],"2024-11-30"))

    def test_dividend_cash(self):
        from cloud34.ledger import gross
        self.assertAlmostEqual(gross([["2025-01-01",20,0],["2025-02-01",25,1],["2025-03-01",26,0]],
                                     "2025-01-01","2025-03-01"),1.352)

    def test_missing_close(self):
        from cloud34.ledger import gross
        with self.assertRaises(ValueError):
            gross([["2025-01-01",20,0]],"2025-01-01","2025-02-01")

    def test_cost(self):
        from cloud34.score import net
        self.assertAlmostEqual(net([1.,1.]),.999/1.001-1-.0057)
        self.assertAlmostEqual(net([1.],False),.999/1.001-1)

    def test_randomization(self):
        from cloud34.score import flip
        self.assertEqual(flip([.5,.5,.5]),.25)
        self.assertEqual(flip([.5,-.5]),1)

    def test_picks_never_use_payoff(self):
        from cloud34.score import portfolios
        p=dict(rows=[dict(symbol=s,fin=[1]*10) for s in "ABCD"])
        v={k:[dict(growth=i,margin=i,edge=i,risk=10) for i in range(4)]
           for k in ["deep","plain","bear","sham"]}
        result=portfolios(p,v,dict(A=20,B=1,C=1,D=1,SPY=1))
        self.assertEqual(result["deep"]["names"],list("DCB"))
        self.assertLess(result["deep"]["net"],0)

    def test_archive(self):
        from cloud34.score import evaluate
        report=evaluate()
        self.assertEqual(len(report["quarters"]),14)
        self.assertEqual(report["count"],112)
        self.assertEqual(report["companies"],8)


class Future(unittest.TestCase):
    def test_next_quarter(self):
        from cloud34.data import schedule
        t={"SPY":[["2026-09-21",1,0],["2026-12-18",1,0]]}
        self.assertEqual(schedule(t,"2026-12-21")[-1],"2026-12-21")
        with self.assertRaises(ValueError):
            schedule(t,"2027-03-22")
        with self.assertRaises(ValueError):
            schedule(t,"2026-12-22")

    def test_no_rewrite(self):
        from cloud34.ledger import record
        with TemporaryDirectory() as d:
            r=Path(d)
            record(r,"X",{"sales":1})
            record(r,"X",{"sales":1})
            with self.assertRaises(ValueError):
                record(r,"X",{"sales":2})
            self.assertEqual(len(list(r.glob("*.json"))),1)

    def test_derived(self):
        from cloud34.forward import latest
        x=latest()
        self.assertEqual(x["AVGO"]["sales"],35442000000)
        self.assertEqual(x["GOOG"]["cap"],51355000000)
        self.assertEqual(x["META"]["cap"],33942000000)

    def test_no_early_resolution(self):
        from cloud34.ledger import settle
        p=dict(day="2025-03-21",rows=[dict(symbol="A",end="2024-12-31",priorMargin=8,priorSales=1)])
        f=dict(A=[dict(end="2025-03-31",filed="2025-05-12",op=1,sales=2,acc="Z")])
        t={"SPY":[["2025-03-21",1,0],["2025-06-23",2,0]]}
        self.assertFalse(settle(p,f,t,"2025-05-12")["labels"])
        self.assertEqual(len(settle(p,f,t,"2025-05-13")["labels"]),1)
        self.assertFalse(settle(p,f,t,"2025-05-13")["prices"])


class Attribution(unittest.TestCase):
    def test_fixed_role(self):
        from cloud34.controls import controls
        p=dict(day="2024-02-01",rows=[dict(symbol=s,fin=[1],extra=dict(role=s,orders=i))
                                       for i,s in enumerate("ABCD")])
        a={j["arm"]:j["data"]["x0"] for j in controls(p)}
        self.assertEqual(a["role"][-1],dict(role="A"))
        self.assertEqual(a["shuffle"][-1],dict(role="A",orders=1))
        self.assertNotIn("role",a["hidden"][-1])
        self.assertEqual(a["hidden"][-1]["orders"],0)
        self.assertEqual(p["rows"][0]["extra"]["role"],"A")


class Platform(unittest.TestCase):
    def test_roll_preserves_forecast(self):
        from cloud34.cli import roll
        with TemporaryDirectory() as d:
            a=roll(Path(d),"2026-12-21")
            b=roll(Path(d),"2026-12-21")
            self.assertEqual(a,b)
            self.assertEqual(sum(x["complete"] for x in a),14)
            self.assertFalse(a[-1]["complete"])
            self.assertEqual(a[-1]["labels"],{})

    def test_refresh_guards(self):
        from cloud34.cli import extend_feed
        source={"fs":{"A":[dict(end="2026-03-31",filed="2026-05-01",sales=2)]},
                "tape":{"A":[["2025-01-01",1,0]]}}
        with self.assertRaises(ValueError):
            extend_feed(source,{"tape":{"A":[["2025-01-01",2,0]]}})
        with self.assertRaises(ValueError):
            extend_feed(source,{"fs":{"A":[dict(end="2026-03-31",filed="2026-05-01",sales=3)]}})
        x=extend_feed(source,{"tape":{"A":[["2025-01-02",3,1]]}})
        self.assertEqual(len(x["tape"]["A"]),2)

    def test_extra_evidence_gate(self):
        from cloud34.evidence import packet
        event=dict(issuer="VRT",type="orders",available="2027-01-01",value={"organicYoY":5})
        self.assertNotIn("organicYoY",packet("VRT","2027-01-01",{},[],[event])["orders"])
        self.assertEqual(packet("VRT","2027-02-01",{},[],[event])["orders"]["organicYoY"],5)

    def test_report(self):
        from cloud34.cli import audit
        z=audit()
        self.assertEqual(z["count"],112)

    def test_diagnostic(self):
        from cloud34.controls import analysis
        from cloud34.score import evaluate
        z=analysis(evaluate())
        self.assertEqual(set(z["controls"]),{"role","hidden","shuffle"})
        self.assertTrue(all(len(x["returns"])==14 for x in z["controls"].values()))

    def test_dashboard(self):
        from cloud34.dashboard import render
        from cloud34.score import evaluate
        with TemporaryDirectory() as d:
            page=render(evaluate(),Path(d)/"index.html").read_text()
            self.assertEqual(page.count("<details"),14)
            self.assertIn("2026-12-21",page)


class FollowThrough(unittest.TestCase):
    def test_new_feed_requires_full_history(self):
        from cloud34.cli import extend_feed
        from cloud34.cli import public
        with self.assertRaises(ValueError):
            extend_feed(public(),{"fs":{"NVDA":[dict(end="2027-04-30",filed="2027-05-26",acc="gap")]}})
        with self.assertRaises(ValueError):
            extend_feed(public(),{"fs":{"AMD":[dict(end="2026-12-31",filed="2027-02-14",acc="empty")]}})

    def test_future_verifies_control_ballots(self):
        from cloud34.cli import roll
        with TemporaryDirectory() as d:
            row=dict(end="2026-12-31",filed="2027-02-15",acc="fixture",op=1,sales=200000000)
            out=roll(Path(d),"2027-02-16",{"fs":{"AAOI":[row]}})
            x=out[-1]
            self.assertEqual(len(x["errors"]["AAOI"]),7)
            self.assertFalse(x["prices"])
            self.assertFalse(x["complete"])
            self.assertEqual(roll(Path(d),"2027-02-16"),out)


class Guidance(unittest.TestCase):
    def test_midpoint_growth(self):
        from cloud34.guidance import expectations
        r=expectations()
        self.assertAlmostEqual(r["NVDA"]["guidance"],90.82,delta=.02)
        self.assertEqual(r["AAOI"]["midpointMM"],402.5)
        self.assertGreater(r["AMD"]["gap"]*-1,20)

    def test_grade_guidance(self):
        from cloud34.cli import roll
        with TemporaryDirectory() as d:
            row=dict(end="2026-12-31",filed="2027-02-15",acc="fixture",op=1,sales=402500000)
            x=roll(Path(d),"2027-02-16",{"fs":{"AAOI":[row]}})[-1]
            self.assertAlmostEqual(x["guidance"]["AAOI"]["error"],0,places=4)
            self.assertLess(x["guidance"]["AAOI"]["gain"],0)


class Incomplete(unittest.TestCase):
    def test_partial_tape_does_not_stop_account_validation(self):
        from cloud34.ledger import settle
        p=dict(day="2025-03-21",rows=[dict(symbol="A",end="2024-12-31",priorMargin=8,priorSales=1)])
        f=dict(A=[dict(end="2025-03-31",filed="2025-05-12",op=1,sales=2,acc="Z")])
        t={"SPY":[["2025-03-21",1,0],["2025-06-23",2,0]],"A":[["2025-03-21",1,0]]}
        result=settle(p,f,t,"2025-06-24")
        self.assertEqual(list(result["labels"]),["A"])
        self.assertFalse(result["prices"])
        self.assertIsNone(result["stop"])


class Coverage(unittest.TestCase):
    def test_register_fixed_pool(self):
        from cloud34.cli import public
        from cloud34.forward import FIRST
        from cloud34.data import plan
        snap=public()
        snap['fs']['NVDA'].pop()
        with self.assertRaises(ValueError):
            plan(**snap,day=FIRST)
