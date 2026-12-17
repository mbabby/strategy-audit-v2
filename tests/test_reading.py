import unittest
from datetime import date
from unittest.mock import patch
from reading import index,language,research,study,report,context


class Reading(unittest.TestCase):
    def test_period_match_requires_unique(self):
        end=index.period("### For the quarterly period ended September 26, 2020")
        self.assertEqual(end,date(2020,9,26))
        a=dict(end="2020-09-30",filed="2020-10-21")
        self.assertEqual(index.link([a],end=end),a)
        self.assertIsNone(index.link([a,a],end=end))
        self.assertIsNone(index.link([a],end=date(2020,8,31)))

    def test_evidence_scope(self):
        parts=[("7","We saw strong demand from our enterprise customers in the quarter."),
               ("1a","Our products could become obsolete in the face of technological change.")]
        x=language.extract(parts,"10-K")
        self.assertEqual(x["evidence"]["demand"]["section"],"7")
        self.assertTrue(x["evidence"]["replace"]["conditional"])
        self.assertGreater(x["topics"]["demand"],0)
        self.assertEqual(x["topics"],language.extract(parts+parts,"10-K")["topics"])
        y=language.extract([("7","We did not experience strong demand from customers in that quarter.")],"10-K")
        self.assertFalse(y["topics"]["demand"])

    def test_quarter_boundary(self):
        a=dict(filed="2022-02-20",end="2021-12-31")
        q=dict(filed="2022-05-05",end="2022-03-31")
        self.assertIsNone(research.latest_q([q],a,"2022-05-05"))
        self.assertEqual(research.latest_q([q],a,"2022-05-06"),q)
        self.assertIsNone(research.latest_q([q],a,"2022-12-30"))
        self.assertEqual(research.prior([dict(a,end="2020-12-31",filed="2021-02-20"),q],a)["end"],"2020-12-31")

    def test_maturity(self):
        history=[dict(filed="2017-01-01",vector=[i%2,1],target=.02*(i%2)) for i in range(130)]
        self.assertEqual(research.fit(history,"2017-01-01")["mode"],"rules")
        history.append(dict(filed="2017-02-01",vector=[1,1],target=-1))
        fit=research.fit(history,"2017-02-01")
        self.assertEqual(fit["n"],130)
        self.assertGreater(fit["beta"][0],0)

    def test_neutral_missing_and_rotation(self):
        keys=list("ABCDEFGHIJKLMNOPQRST")
        rows={s:dict(scores={k:i-4 for k in research.STAGES}) for i,s in enumerate(keys[:10])}
        orders=study.plan(keys,rows)
        for arms in orders.values():
            self.assertAlmostEqual(sum(w for _,w in arms),1)
        self.assertEqual(dict(orders["learned"])["S"],.05)
        self.assertEqual(sorted(w for _,w in orders["learned"]),sorted(w for _,w in orders["rotated"]))
        self.assertEqual(orders["legacy"],[(k,.05) for k in keys])
        self.assertEqual(study.weights(keys,{},"learned"),orders["legacy"])

    def test_peer_matching(self):
        pool={s:dict(cik=i,sic=sic,acc=s) for s,i,sic in [("a",1,"1234"),("b",2,"1230"),("c",1,"1232"),("d",3,"5000")]}
        docs={s:dict(terms={"cloud":.9},topics={k:0 for k in language.TOPICS},filed="2020-03-10") for s in pool}
        peers=research.peer_group("a",pool,docs,{s:{} for s in pool})
        self.assertEqual([x["ticker"] for x in peers],["b"])

    def test_direct_competition_context(self):
        raw=[("1","We compete with Acme and a wide range of competing products. New technologies may displace our current products globally.")]
        other=dict(cik=2,acc="a",finance={})
        with patch("reading.context.primary",return_value=raw):
            out=context.detail(dict(cik=1),{"ABC":other},{"a":"ACME CORP"})
        self.assertEqual(out["mentions"][0]["ticker"],"ABC")
        self.assertTrue(out["substitution"])

    def test_no_quote_publication(self):
        x=dict(source=dict(section="1",quote="confidential"),against=None,rival=None)
        self.assertNotIn("quote",study.public_case(x)["source"])
        self.assertIn("quote",x["source"])

    def test_public(self):
        report.audit()
