import unittest
from copy import deepcopy
from unittest.mock import patch
from evaluation import report, score, stress, design, infer


class Manager(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = report.load(report.OUTPUT)["payload"]
        cls.result, cls.rows, cls.pairs, cls.memory = report.audit()

    def test_blind_fields(self):
        for r, base, fit in design.batches():
            self.assertEqual(set(base), {"id","baseline","prior","margin","fcf_assets"})
            if fit["last"]:
                self.assertLess(fit["last"],r["filed"])
            self.assertNotIn(r["acc"],design.prompt("direct",[base]))

    def test_no_local_model(self):
        self.assertEqual(design.MODELS, ("gpt-6.3-astra","gpt-6.2-astra"))
        self.assertEqual(len(list(infer.jobs())),40)

    def test_bad_response_blocks_all(self):
        for key,value in (("id",2),("dm",301),("df",True),("pos",0),("neg",10)):
            changed = deepcopy(self.out)
            changed[0]["reply"]["rows"][0][key] = value
            with self.assertRaises(ValueError):
                score.checked(changed)
        with self.assertRaises(ValueError):
            score.checked(self.out[:-1])
        with self.assertRaises(ValueError):
            score.checked(self.out[::-1])

    def test_tampering(self):
        with patch.object(score,"checksum",return_value="wrong"):
            with self.assertRaises(ValueError):
                score.checked(self.out)

    def test_attribution(self):
        result = score.compare([0]*3,[-1,3,1],[1,1,1])
        self.assertEqual(result["reasons"],["wrong_way","overshoot","helped"])
        self.assertIsNone(score.compare([0]*3,[0]*3,None)["loss"])
        self.assertEqual(len(self.pairs),480)
        self.assertAlmostEqual(self.result["portfolio"]["horizons"]["36"]["v19"],.474340968286529)

    def test_factorial(self):
        x = score.effects(dict(zip(score.ARMS,[10,2,3,4,7])))
        self.assertEqual((x["model"],x["method"],x["interaction"]),(-3,2,-2))
        self.assertEqual(len(self.result["rounds"]),10)

    def test_missing_bounds(self):
        d = stress.diagnostics(self.rows)
        self.assertEqual(len(d["gaps"]),8)
        self.assertGreater(d["bounds"]["method"][0],0)
        self.assertLess(d["bounds"]["model"][1],0)
        known = [x for x in self.rows if x["actual"]]
        for lo,hi in stress.bounds(known).values():
            self.assertAlmostEqual(lo,hi)

    def test_as_of(self):
        self.assertFalse(report.available(self.memory,"2014-01-01"))
        rows = report.available(self.memory,"2020-01-01")
        self.assertTrue(rows)
        self.assertTrue(all(x["available"]<"2020-01-01" and x["code"]!="unresolved" for x in rows))

    def test_gate(self):
        self.assertFalse(self.result["passed"])
        self.assertFalse(self.result["gates"]["coverage"])
        self.assertFalse(self.result["splits"]["eligible_for_promotion"])
        self.assertEqual(self.result["n"],92)
        self.assertEqual(len({r["cik"] for r in self.rows}),100)
        self.assertIsNone(self.result["total"])
        self.assertEqual(sum(self.result["weights"].values()),100)
