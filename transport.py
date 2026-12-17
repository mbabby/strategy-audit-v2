"""Fixed research protocol. These experiments never publish reports to the strategy library."""
from decimal import Decimal as D
import json
import math
from random import Random

import engine
import market
import screening

PROTOCOL = {
    "v":1, "basket":[["us","SPY"],["us","QQQ"],["cn","510300"],["spot","BTCUSDT"],["spot","ETHUSDT"]],
    "start":"2021-01-01","split":"2025-01-01","end":"2026-11-30",
    "cost_bps":[10,20],"cn_capital":1000000,"block":20,"samples":2000,
    "execution":"daily close signal, next open, long/cash, reset at split, mark last close"
}


def digest(obj):
    return market.sha(json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False).encode())


def label(spec):
    if spec["kind"].startswith("rsi"):
        return f"{spec['kind']} {spec['fast']} · {spec['lower']}/{spec['upper']}"
    return f"{spec['kind']} {spec['fast']}/{spec['slow']}"


def rule(spec,venue,symbol):
    kind=spec["kind"]
    rsi=kind.startswith("rsi")
    indicator=({"rsi_simple":"rsi","rsi_wilder":"wilder"}.get(kind) or kind[:3]+"_gap")
    def condition(op,value):
        return [dict(indicator=indicator,period=spec["fast"],other=spec["slow"],op=op,value=value)]
    enter,exit=(("<",">") if rsi else ("cross_up","cross_down") if kind.endswith("cross") else (">","<="))
    return dict(market=venue,symbol=symbol,interval="1d",side="long",size=1.,hold=0,exit_mode="all",
                entry=condition(enter,spec["lower"]),exit=condition(exit,spec["upper"]),
                setup=[],entry_hours=[],exit_bars=1,rebound_pct=0,
                proof=dict(costs=["初始资金 "+str(PROTOCOL["cn_capital"])+" 元"]),
                start=PROTOCOL["start"],end=PROTOCOL["end"])


def check_sma(bars,spec,signals,left,right):
    """Direct window sums check the fast indicator implementation independently."""
    if not spec["kind"].startswith("sma"):
        return
    a,b=spec["fast"],spec["slow"]
    prices=[x.close for x in bars]
    previous=None
    for i in range(max(b-1,left-2),right):
        diff=round((math.fsum(prices[i-a+1:i+1])/a)/(math.fsum(prices[i-b+1:i+1])/b)-1,12)
        if previous is not None and i>=left-1:
            pair=(previous<=0<diff,previous>=0>diff) if spec["kind"]=="sma_cross" else (diff>0,diff<=0)
            if pair!=(signals["entries"][i],signals["exits"][i]):
                raise ValueError("均线直接求和与增量信号不一致")
        previous=diff


def check_ledger(bars,signals,start,end,bps,cn,stats,trades):
    """Decimal cash-flow reconstruction using signals, independent of engine fills."""
    fee=D(bps)/10000
    initial=D(PROTOCOL["cn_capital"] if cn else 1)
    nav=initial
    entry=None
    expected=[]
    for i in range(start,end):
        b=bars[i]
        if entry is not None and signals["exits"][i-1]:
            nav+=amount*(D(str(b.open))/price*(1-fee)-1-fee)
            expected.append((entry,b.time,"signal",nav))
            entry=None
        if entry is None and signals["entries"][i-1]:
            price=D(str(b.open))
            lot=D(str(b.raw_open))*100
            amount=(nav//(lot*(1+fee)))*lot if cn else nav
            entry=b.time
    if entry is not None:
        nav+=amount*(D(str(bars[end-1].close))/price-1-fee)
        expected.append((entry,bars[end-1].time,"mark",nav))
    if (len(expected)!=len(trades) or abs(float(nav/initial)-1-stats["total"])>1e-9
        or stats["trades"]!=sum(reason!="mark" for _,_,reason,_ in expected)):
        raise ValueError("独立账户计算不一致")
    for (a,b,reason,cash),trade in zip(expected,trades):
        if (a,b,reason)!=(trade["entry"],trade["exit"],trade["reason"]) or abs(float(cash/initial)-trade["equity"])>1e-9:
            raise ValueError("独立成交核对失败")


def bootstrap(points,seed):
    """One-sided, centered circular block bootstrap on paired log-return differences."""
    differences=[]
    last=0.
    for _,nav,hold in points:
        ratio=math.log(nav/hold)
        differences.append(ratio-last)
        last=ratio
    n=len(differences)
    size=PROTOCOL["block"]
    if n<3*size:
        raise ValueError("留后期太短")
    rng=Random(seed)
    prefix=[0.]
    for value in differences+differences[:size]:
        prefix.append(prefix[-1]+value)
    count=0
    observed=prefix[n]
    for _ in range(PROTOCOL["samples"]):
        sample=0.
        for offset in range(0,n,size):
            i=rng.randrange(n)
            sample+=prefix[i+min(size,n-offset)]-prefix[i]
        count+=sample-observed>=observed-1e-12
    return (count+1)/(PROTOCOL["samples"]+1)


def trial(spec,venue,symbol,data):
    r=rule(spec,venue,symbol)
    key=market.dataset(r)
    if key not in data:
        data[key]=market.load(key)
    bars,sha=data[key]
    screening.coverage(r,bars)
    left,cut,end=[next(i for i,b in enumerate(bars) if b.time[:10]>=day)
                  for day in (r["start"],PROTOCOL["split"],r["end"])]
    end+=1
    if left<=max(spec["fast"],spec["slow"])+1 or not left<cut<end:
        raise ValueError("历史预热或分段不足")
    prepared=engine.prepare(bars,r,engine.aggregate(bars,1))
    check_sma(bars,spec,prepared,left,end)
    results=dict(snapshot=sha,dataset=key,trades=[],symbol=symbol,venue=venue)
    for split,i,j,bps in [("early",left,cut,10),("test",cut,end,10),("stress",cut,end,20)]:
        metrics,ledger,curve=engine.simulate(bars,r,start=i,end=j,bps=bps,funding_on=False,
                                        mark_end=True,first_signal=True,**prepared)
        check_ledger(bars,prepared,i,j,bps,venue=="cn",metrics,ledger)
        results[split]=metrics
        results["trades"].extend(dict(split=split,**t) for t in ledger)
        if split=="test":
            results["p"]=bootstrap(curve,digest([PROTOCOL,spec,venue,symbol]))
            results["edge"]=metrics["total"]-metrics["benchmark"]
    return results


def experiments(specs):
    """Each unique signal is tested on every market. Include failed slots in multiplicity."""
    data={}
    items=[]
    count=len(specs)*len(PROTOCOL["basket"])
    for key,spec in sorted(specs.items()):
        for venue,symbol in PROTOCOL["basket"]:
            result=dict(id=key,symbol=symbol,venue=venue)
            try:
                result.update(trial(spec,venue,symbol,data))
                result["adjusted"]=min(1.,count*result["p"])
            except (ValueError,KeyError,OSError,EOFError,StopIteration) as exc:
                result["error"]=str(exc)[:150] if isinstance(exc,ValueError) else "行情缺失或无法校验"
            items.append(result)
    return items
