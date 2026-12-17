from datetime import date,timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory

from foundation import ingest,monitor,catalog,evidence,research,paper,recall


def sample(n=310):
    return [[str(date(2024,1,1)+timedelta(days=i)),100+i,101+i,102+i,99+i,20.,101+i] for i in range(n)]


class Quality(unittest.TestCase):
    def test_consecutive(self):
        rows=sample()
        cal=[r[0] for r in rows]
        stats=catalog.assess(rows[:2]+rows[3:],cal)
        self.assertEqual(stats["missing"],1)
        self.assertTrue(stats["eligible"])
        self.assertFalse(catalog.assess(rows[:-1],cal)["eligible"])
        self.assertRaises(ValueError,catalog.assess,rows,cal[1:])

    def test_compare(self):
        r=sample()
        other={x[0]:x[-1] for x in r}
        self.assertEqual(evidence.compare("CN",r,other)["status"],"checked")
        other[r[-1][0]]*=1.01
        self.assertEqual(evidence.compare("US",r,other)["status"],"conflict")
        self.assertEqual(evidence.compare("SPOT",r,other)["status"],"checked")
        del other[r[-1][0]]
        self.assertEqual(evidence.compare("US",r,other)["status"],"partial")

    def test_reject(self):
        r=sample()
        ingest.validate(r,r[-1][0])
        self.assertRaises(ValueError,ingest.validate,r,r[-2][0])
        self.assertRaises(ValueError,ingest.validate,r+r,r[-1][0])
        r[-1][-1]=float("nan")
        self.assertRaises(ValueError,ingest.validate,r,r[-1][0])

    def test_bad_day_does_not_promote(self):
        with TemporaryDirectory() as d,patch.object(catalog,"RUN",Path(d)), \
             patch.object(monitor,"LOG",Path(d)/"monitor.json"),patch.object(monitor,"LATEST",Path(d)/"last.json"), \
             patch.object(monitor,"observations",side_effect=ValueError("missing")):
            ingest.save(monitor.LATEST,{"end":"2020-01-01"})
            self.assertRaises(ValueError,monitor.sync)
            self.assertEqual(ingest.read(monitor.LATEST)["end"],"2020-01-01")
            self.assertEqual(ingest.read(monitor.LOG)["status"],"failed")

    def test_macro_and_lag(self):
        r=sample()
        dates=[x[0] for x in r]
        v={d:[15] for d in dates}
        y={d:[2.,3.] for d in dates}
        start=dates[100]
        first=research.features(r,v,y,start)
        self.assertTrue(first[start]["both"])
        v[dates[99]]=[35]
        y[dates[99]]=[5,1]
        second=research.features(r,v,y,start)
        self.assertTrue(second[start]["both"])
        self.assertFalse(second[dates[101]]["both"])
        self.assertRaises(ValueError,research.asof,{},[],start)
        self.assertRaises(ValueError,research.asof,v,dates[:2],start)

    def test_close_not_seen(self):
        r=sample()
        dates=[x[0] for x in r]
        v={d:[18] for d in dates}
        y={d:[1,2] for d in dates}
        r[130][2]=1.
        signals=research.features(r,v,y,dates[100])
        self.assertTrue(signals[dates[130]]["trend"])
        self.assertFalse(signals[dates[131]]["trend"])

    def test_cost_and_last_mark(self):
        r=sample(3)
        a=research.account(r,[True,True,False],10)
        self.assertEqual(a["orders"],2)
        self.assertAlmostEqual(a["net"],1.02*.999**2-1)
        b=research.account(r,[False,False,True],10)
        self.assertEqual(b["orders"],1)
        self.assertAlmostEqual(b["net"],103/102*.999-1)

    def test_lookback(self):
        h={y:{a:{"edge":-.1} for a in research.FIXED} for y in range(2016,2021)}
        h[2019]["curve"]["edge"]=.01
        for y in range(2016,2019):
            h[y]["trend"]["edge"]=.03
        self.assertEqual(research.choice(h,2020,1),"curve")
        self.assertEqual(research.choice(h,2020,4),"trend")
        h[2020]["curve"]["edge"]=-1000
        self.assertEqual(research.choice(h,2020,1),"curve")

    def test_paper_boundary_and_replay(self):
        rows=sample()
        dates=[x[0] for x in rows]
        v={d:[15] for d in dates}
        y={d:[2.,3.] for d in dates}
        data={"US":dates,"US.SPY":rows,"vix":v,"2024":y}
        spec={"first":dates[-2],"symbols":["SPY"],"rules":["hold","trend"],"fee":10}
        days=paper.extend(spec,data,[])
        self.assertEqual(len(days),2)
        self.assertEqual(len(paper.extend(spec,data,days)),2)
        out=paper.summary(dict(spec=spec),days)
        self.assertAlmostEqual(out["returns"]["hold"],rows[-1][2]/rows[-2][1]-1)
        self.assertEqual(paper.extend(dict(spec,first="2099-01-01"),data,[]),[])
        self.assertRaises(ValueError,paper.extend,spec,dict(data,US=dates[:-1]),days)

    def test_recall_unique(self):
        r=[dict(id=str(i),batch=str(i%3),rule=dict(trigger=str(i%6)),fail=["净收益非正"]) for i in range(24)]
        selected=recall.retrieve(r+r,12)
        self.assertEqual(len({x["id"] for x in selected}),12)
        self.assertEqual(len({x["rule"]["trigger"] for x in selected}),6)
