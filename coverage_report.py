"""Read-only feed checks and fixed equity controls, always excluded from the library."""
from itertools import groupby
import json
import csv
import io
import audit
import engine
import market
import screening


def equity_control(venue,symbol,bars,fast,slow):
    def cond(op):
        return dict(indicator="sma_gap",period=fast,other=slow,value=0,op=op)
    rule = dict(market=venue,symbol=symbol,interval="1d",side="long",size=1.,hold=0,
                start="2021-01-01",end="2026-11-30",proof=dict(costs=["初始资金 100 万元"]),
                setup=[],entry_hours=[],exit_mode="all",exit_bars=1,rebound_pct=0,
                entry=[cond(">" if fast==1 else "cross_up")],
                exit=[cond("<" if fast==1 else "cross_down")])
    screening.coverage(rule,bars)
    signals = engine.prepare(bars, rule,engine.aggregate(bars,1))
    left = next(i for i,b in enumerate(bars) if b.time[:10]>=rule["start"])
    stats,_,_ = engine.simulate(bars,rule,start=left,end=len(bars),bps=10,
                                first_signal=True,mark_end=True,funding_on=False,**signals)
    return stats


def crosscheck(hours, daily):
    by_day = {b.time[:10]:b for b in daily}
    mismatches, partial = [],[]
    compared = 0
    for day, group in groupby(hours,key=lambda b:b.time[:10]):
        h = list(group)
        if [x.time[11:] for x in h]!=[f"{i:02}:00:00" for i in range(24)]:
            partial.append(day)
            continue
        b = by_day[day]
        compared += 1
        if (h[0].open,h[-1].close,max(r.high for r in h),min(r.low for r in h))!=(b.open,b.close,b.high,b.low):
            mismatches.append(day)
    return dict(compared=compared,mismatches=mismatches,partial=partial)


def collect():
    feeds, controls = [],[]
    for venue,symbols in (("现货日线",market.CRYPTO),("永续小时",market.CRYPTO),
                          ("美股",market.US),("A 股",market.CN)):
        for symbol in symbols:
            key = {"现货日线":symbol+"_daily","永续小时":symbol+"_extended",
                   "美股":"us_"+symbol,"A 股":"cn_"+symbol}[venue]
            row=dict(venue=venue,symbol=symbol,key=key)
            feeds.append(row)
            try:
                bars,digest=market.load(key)
                row.update(start=bars[0].time[:10],end=bars[-1].time[:10],count=len(bars),sha256=digest)
                if venue=="现货日线":
                    hours,_=market.load(symbol+"_spot")
                    row.update(gaps=market.HOURS-len(hours),**crosscheck(hours,bars))
                elif venue=="永续小时":
                    row.update(funding=sum(b.rate is not None for b in bars))
                else:
                    for fast,slow in ((20,50),(1,200)):
                        item = dict(venue=venue,symbol=symbol,rule="SMA 20/50" if fast==20 else "SMA 200")
                        try:
                            item.update(equity_control(key[:2],symbol,bars,fast,slow))
                        except ValueError as exc:
                            item.update(error=str(exc))
                        controls.append(item)
            except FileNotFoundError:
                row.update(error="未安装快照")
            except (ValueError,KeyError,OSError,EOFError,csv.Error,IndexError) as exc:
                row.update(error="校验失败 "+type(exc).__name__)
    return dict(feeds=feeds,controls=controls)


def export():
    data = collect()
    audit.RUNS.mkdir(exist_ok=True)
    audit.dump(audit.RUNS/"coverage.json",data)
    for key in data:
        out=io.StringIO()
        writer=csv.DictWriter(out,fieldnames=list(dict.fromkeys(k for r in data[key] for k in r)))
        writer.writeheader()
        writer.writerows(data[key])
        market.atomic_save(audit.RUNS/(key+".csv"),out.getvalue().encode("utf-8-sig"))
    return data


if __name__=="__main__":
    d = export()
    for r in d["feeds"]:
        print(r["key"],r.get("count"),r.get("error",""),r.get("compared",""),len(r.get("mismatches",[])))
    print(len(d["controls"]),"controls")
    for r in d["controls"]:
        if r.get("error"):
            print(r["symbol"],r["rule"],r["error"])
