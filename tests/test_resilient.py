import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from mandate import feed,paper,providers as p,resilient as r


class Transport(TestCase):
    def setUp(self):
        dates=["2026-12-17"]
        while len(dates)<39:
            dates.insert(0,feed.adjacent(dates[0],-1))
        self.dates=dates
        self.bars=[[d,100.,101.,102.,99.,10,101.] for d in dates]
        self.checks={d:101. for d in dates}

    def test_no_self_confirmation(self):
        with self.assertRaises(ValueError):
            r.verify_spy(self.bars,"Eastmoney",dict(Eastmoney=self.checks),{})
        _,receipt=r.verify_spy(self.bars,"Eastmoney",dict(Eastmoney=self.checks,Sina=self.checks),{})
        self.assertEqual(receipt["selected"],"Sina")

    def test_conflicts_cannot_be_outvoted(self):
        disagree={**self.checks,self.dates[-1]:105}
        with self.assertRaisesRegex(ValueError,"conflict"):
            r.verify_spy(self.bars,"query1",dict(Tencent=self.checks,Sina=disagree),{})

    def test_stale_and_duplicate(self):
        stale=dict(list(self.checks.items())[:-1])
        with self.assertRaises(ValueError):
            r.verify_spy(self.bars,"query1",dict(Tencent=stale),{})
        with self.assertRaises(ValueError):
            p.unique([("a",1),("a",2)])

    def test_no_interpolated_interest(self):
        ds=self.dates[-4:]
        with self.assertRaises(ValueError):
            r.cash_series(ds,{"NYFed":{ds[0]:.04}}, {})
        rates,c=r.cash_series(ds,{"NYFed":{ds[0]:.04}}, {ds[1]:.04})
        self.assertEqual(set(rates),set(ds[:2]))
        self.assertEqual(c,{"NYFed":1,"sealed":1})
        with self.assertRaises(ValueError):
            r.cash_series(ds,{"NYFed":{ds[0]:.06}},rates)

    def test_ex_dividend_scale(self):
        updated=[ [d,o*.99,c*.99,h*.99,l*.99,v,raw] for d,o,c,h,l,v,raw in self.bars]
        r.consistent(updated,self.bars)
        updated[-3][2]*=.95
        with self.assertRaises(ValueError):
            r.consistent(updated,self.bars)

    def test_whole_vendor_outage(self):
        ds=self.dates
        prev=dict(calendar=ds[:-1],rates={d:.04 for d in ds[:-2]},
                  quotes={k:self.bars[:-1] for k in feed.data.ETF})
        book=SimpleNamespace(history=lambda:({"payload":{"source":"reg"}},[],None),source=lambda _:prev)
        def check(name,*args):
            if name=="Sina":
                return self.checks
            raise OSError()
        with patch.object(p,"yahoo",side_effect=OSError()),patch.object(p,"east_bars",return_value=self.bars),patch.object(p,"secondary",side_effect=check),patch.object(p,"rates",side_effect=OSError()):
            x=r.download(book,ds[-1],False)
        self.assertEqual(x["providers"]["calendar"],"sealed+NYSE")
        self.assertEqual(x["providers"]["spy"]["selected"],"Sina")
        self.assertEqual(feed.validate(x,ds[-1],False)["paired"],20)
        self.assertEqual(feed.panel(x)["dates"],ds)

    def test_incomplete_prices(self):
        with patch.object(p,"yahoo",return_value=self.bars[:-1]),patch.object(p,"east_bars",side_effect=OSError()),patch.object(p,"stock_bars",return_value=self.bars):
            args=("SPY",self.dates[0],self.dates[-1],self.dates,self.bars[:-1])
            self.assertEqual(r.quote(*args)[1],"StockAnalysis")
            with patch.object(p,"stock_bars",return_value=self.bars[1:]):
                with self.assertRaises(ValueError):
                    r.quote(*args)

    def test_east_raw_close(self):
        with patch.object(p,"east",side_effect=[{"d":[100,101,102,99,1000]},{"d":[90,91,92,89,500]}]):
            self.assertEqual(p.east_bars("SPY","d","d"),[["d",90,91,92,89,1000,101]])

    def test_bad_identity(self):
        with patch.object(p,"get",return_value=json.dumps({"data":{"symbol":"QQQ"}}).encode()):
            with self.assertRaises(ValueError):
                p.secondary("Nasdaq",self.dates[0],self.dates[-1])

    def test_restores_download_after_failure(self):
        original=feed.download
        with patch.object(paper,"run",side_effect=ValueError()):
            with self.assertRaises(ValueError):
                r.run(paper,"tick")
        self.assertIs(feed.download,original)
