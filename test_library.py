import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit
import library


def checks(points):
    return dict(points=points, items=[dict(points=int(i < (points or 0))) for i in range(5)])


def entry(key, points=2, trades=10, drawdown=-.1, total=.1, end="2025-01-01", start="2024-01-01"):
    return dict(id=key, checks=checks(points), pool=library.classify(checks(points), trades),
                evidence=dict(end=end, start=start, created=end, run="id", number=1),
                test=dict(trades=trades, drawdown=drawdown, total=total))


class LibraryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = patch.object(audit, "RUNS", Path(tmp.name))
        runs.start()
        self.addCleanup(runs.stop)
        self.article = (audit.BASE / "examples/demo.txt").read_text()
        self.plan = json.loads((audit.BASE / "examples/demo.json").read_text())

    def test_gate(self):
        self.assertEqual(library.classify(checks(5), 100), "quality")
        self.assertEqual(library.classify(checks(5), 99), "watch")
        self.assertEqual(library.classify(checks(4), 150), "watch")
        self.assertEqual(library.classify(checks(0), 1), "watch")
        self.assertEqual(library.classify(checks(None), 0), "unrated")
        malformed = checks(5)
        malformed["items"].pop()
        self.assertEqual(library.classify(malformed, 150), "watch")

    def test_rank_and_ties(self):
        rows = [entry("a", 5, 111), entry("b", trades=30), entry("c", total=.4),
                entry("d"), entry("e"), entry("f", drawdown=-.15, total=.8),
                entry("g", 0), entry("h", None, 0)]
        ranked = library.rank(rows[::-1])
        self.assertEqual("".join(r["id"] for r in ranked), "abcdefgh")
        self.assertIsNone(ranked[-1]["rank"])
        self.assertEqual(ranked[-2]["rank"], 7)

    def test_no_best_run_selection(self):
        rows = [entry("a", 5, 150, end="2024-12-01"), entry("a", 4, start="2024-02-01"), entry("a", 1)]
        ranked = library.rank(rows)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(len(ranked[0]["history"]), 3)
        self.assertEqual(ranked[0]["checks"]["points"], 1)

    def test_identity_and_family(self):
        r = self.plan["rules"][0]
        alt = copy.deepcopy(dict(r, name="其他名字", start="2022-01-01", size=1.0, fee_bps=20))
        self.assertEqual(library.identity(alt), library.identity(r))
        alt["entry"][0]["period"] += 1
        self.assertNotEqual(library.identity(alt), library.identity(r))
        self.assertEqual(library.identity(alt, True), library.identity(r, True))
        for key, value in [("market", "spot"), ("symbol", "ETHUSDT"), ("side", "long")]:
            self.assertNotEqual(library.identity(dict(alt, **{key:value}), True), library.identity(r, True))

    def test_demo_and_skips_excluded(self):
        audit.demo()
        audit.publish(self.article.strip(), "text", self.plan, "测试")
        audit.publish(self.article, "text", dict(rules=[], issues=["无法复现"]), "测试")
        self.assertEqual(library.collect(), {"items": [], "rejected": []})

    def publish(self):
        return audit.publish("测试样本\n" + self.article.split("\n", 1)[1], "text", self.plan, "测试")

    def test_recheck_after_csv_or_zip_change(self):
        folder = self.publish()
        self.assertEqual(len(library.collect()["items"]), 1)
        with patch("audit.verify") as verify:
            self.assertEqual(len(library.collect()["items"]), 1)
            verify.assert_not_called()
        for name in ["equity-1.csv", "review.zip"]:
            with self.subTest(name=name):
                path = folder / name
                original = path.read_bytes()
                path.write_bytes(b'X' * len(original))
                data = library.collect()
                self.assertFalse(data["items"])
                self.assertEqual(data["rejected"][0]["run"], folder.name)
                path.write_bytes(original)

    def test_corrupt_neighbor_and_duplicate_import(self):
        folder = self.publish()
        broken = folder.parent / "20250101-000000-abcdef00"
        broken.mkdir()
        (broken / "manifest.json").write_text("{")
        data = library.collect()
        self.assertEqual(len(data["rejected"]), 1)
        self.assertEqual(len(data["items"]), 1)
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, "RUNS", Path(tmp)):
            library.migrate(folder.parent)
            library.migrate(folder.parent)
            self.assertEqual(len(library.collect()["items"]), 1)
            self.assertEqual(list(Path(tmp).iterdir()), [Path(tmp) / folder.name])
