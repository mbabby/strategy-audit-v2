import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import coverage_report
import discovery
import engine
import library
import market
import replay
import screening
import sources
import validation


class MarketsTest(unittest.TestCase):
    def test_daily_overlap_and_native_period(self):
        for symbol in market.CRYPTO:
            rule = dict(symbol=symbol,market="spot",interval="1d",start="2021-01-01",end="2025-01-01")
            daily,_ = market.load(market.dataset(rule))
            self.assertEqual(len(daily),3378)
            screening.coverage(rule,daily)
            with self.assertRaises(screening.Skip):
                screening.coverage(rule,[b for b in daily if not b.time.startswith("2022-03-03")])
            rule["interval"]="1h"
            hours,_ = market.load(market.dataset(rule))
            with self.assertRaises(screening.Skip):
                screening.coverage(rule,hours)
            with self.assertRaises(screening.Skip):
                screening.coverage(rule,daily)
            comparison = coverage_report.crosscheck(hours,daily)
            self.assertEqual(comparison["compared"],2334)
            self.assertFalse(comparison["mismatches"])

    def test_futures_extension(self):
        for symbol in market.CRYPTO:
            rule = dict(symbol=symbol,market="perp",interval="1h",start="2020-01-01")
            long,_ = market.load(market.dataset(rule))
            old,_ = market.load(market.dataset(dict(rule,start="2020-07-01")))
            self.assertEqual(long[4368:],old)
            self.assertEqual(sum(b.rate is not None for b in long),7578)

    def test_calendar_and_daily_integrity(self):
        fields="session,open,close,high,low,volume,raw_open,raw_close\n"
        prices=",9,10,11,9,100,10,11\n"
        a,b="2026-11-27","2026-11-30"
        with patch.dict(market.CALENDARS,us=market.sha((a+","+b).encode())):
            valid=fields+a+prices+b+prices
            self.assertEqual(len(market.parse_daily(valid.encode(),"us_SPY")),2)
            for bad in [valid.replace(a,b),valid.replace(",100,",",0,"),
                        valid.replace(",11,",",nan,"),fields+b+prices,fields+a+prices]:
                with self.assertRaises(ValueError):
                    market.parse_daily(bad.encode(),"us_SPY")
        with tempfile.TemporaryDirectory() as tmp,patch.object(market,"BASE",Path(tmp)):
            path=Path(tmp)/"snapshots/us_SPY.csv.gz"
            market.atomic_save(path,gzip.compress(valid.encode()))
            market.atomic_save(path.with_suffix(".sha256"),b"bad")
            with self.assertRaisesRegex(ValueError,"哈希"):
                market.load("us_SPY")

    def test_daily_execution(self):
        bars = [market.DailyBar("2026-11-"+str(i)+" 00:00:00",9.,9.,None,9.,9.,100.,10.,10.)
                for i in (24,25,26,27)]
        rule = dict(side="long",market="cn",symbol="600519",interval="1d",hold=1,
                    proof=dict(costs=["初始资金 1 万元"]))
        def execute():
            return engine.simulate(bars,rule,[True,False,False,False],[False]*4,0,4,10)[1][0]
        trade = execute()
        self.assertEqual((trade["entry"],trade["exit"]),(bars[1].time,bars[2].time))
        self.assertAlmostEqual(trade["size"],.9)
        self.assertAlmostEqual(trade["net"],-.0018)
        bars[2]=bars[2]._replace(raw_open=9.)
        with self.assertRaisesRegex(ValueError,"交易限制"):
            execute()
        bars[1]=bars[1]._replace(raw_open=11.)
        with self.assertRaisesRegex(ValueError,"交易限制"):
            execute()
        with self.assertRaises(ValueError):
            market.capital(dict(proof=dict(costs=["单边 0.1%"])))

    def test_market_discovery(self):
        for u,s in [("cn","600519"),("us","SPY")]:
            article = s+" 日线 2021-01-01 至 2024-12-30 平仓 10 笔 收益 8%"
            self.assertFalse(sources.evidence(article,u)[0])
            self.assertTrue(sources.evidence(article,"crypto")[0])
            self.assertTrue(sources.evidence(article,"cn" if u=="us" else "us")[0])
        with self.assertRaises(ValueError):
            discovery.run(1,1,1,"unknown")
        with patch("audit.extract",return_value={"rules":[{"market":"us"}]}),patch("audit.publish") as publish:
            row={}
            discovery.process(row,"example","cn")
            self.assertEqual(row["phase"],"market")
            publish.assert_not_called()

    def test_stock_evidence_and_venue(self):
        rule = json.loads((market.BASE/"examples/demo.json").read_text())["rules"][0]
        rule.update(market="cn",symbol="000001",interval="1d",side="long",funding="exclude")
        rule["proof"].update(costs=["初始资金 100 万元 单边 10 bp"],market=["000001 前复权日线"])
        with self.assertRaises(screening.Skip):
            screening.eligibility(rule)
        rule["proof"]["market"]=["平安银行 000001 前复权日线"]
        screening.eligibility(rule)
        self.assertEqual(market.dataset(rule),"cn_000001")
        original=library.identity(rule)
        self.assertEqual(original,library.identity(dict(rule,exit_mode="any")))
        rule["proof"]["costs"]=["初始资金 10 万元 单边 10 bp"]
        self.assertNotEqual(original,library.identity(rule))
        self.assertEqual(validation.peer_symbol(rule),"510300")
        rule.update(market="us",symbol="SPY")
        rule["proof"]["market"]=["SPY daily unadjusted"]
        with self.assertRaises(screening.Skip):
            screening.eligibility(rule)
        rule["proof"]["market"]=["SPY daily adjusted"]
        screening.eligibility(rule)
        self.assertEqual(validation.peer_symbol(rule),"QQQ")

    def test_data_replay_key(self):
        r = json.loads((market.BASE/"examples/demo.json").read_text())["rules"][0]
        self.assertEqual(discovery.rule_digest(r), discovery.rule_digest(dict(r,name="renamed")))
        self.assertNotEqual(discovery.rule_digest(r), discovery.rule_digest(dict(r,fee_bps=11)))
        self.assertNotEqual(discovery.rule_digest(r), discovery.rule_digest(dict(r,start="2023-12-31")))

    def test_original_checks(self):
        rule=dict(claim_pct=2,claim_trades=5,
                  claim_evidence=["Total Trades 5 (2 won, 3 lost) Total Return 2%"])
        screening.primary_claim(rule)
        rule["claim_evidence"]=["Total Trades 5 (2 won, 4 lost) Total Return 2%"]
        with self.assertRaises(screening.Skip):
            screening.primary_claim(rule)
        with self.assertRaisesRegex(ValueError,"指纹"):
            replay.replay(dict(original=dict(fingerprint="different"),article="new"))
        with self.assertRaisesRegex(ValueError,"总数"):
            replay.replay(dict(original=dict(fingerprint=market.sha(b"new"),rules=1),
                               article="new",plan=dict(rules=[],issues=[])))
