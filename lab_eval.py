"""Sealed evaluator. No model calls or adaptive thresholds in this module."""
from itertools import groupby
import math
from random import Random
from statistics import fmean, median

import engine
import lab_data as data
import lab_rules
from transport import bootstrap, check_ledger, digest, PROTOCOL as BASE

PLAN=dict(version=9,dev=list(data.DEV),test=list(data.BLIND),start=BASE["start"],split=BASE["split"],
          end=BASE["end"],arms="ABC",rounds=3,slots=4,attempts=36,fee=10,stress=20,
          min_trades=5,alpha=.05,block=BASE["block"],samples=BASE["samples"],
          model=lab_rules.MODEL,h01_draws=1999)


def bounds(b,test):
    left=PLAN["split"] if test else PLAN["start"]
    right=PLAN["end"] if test else "2024-12-31"
    rows=[i for i,x in enumerate(b) if left<=x.time[:10]<=right]
    if not rows or b[rows[0]].time[:7]!=left[:7] or b[rows[-1]].time[:7]!=right[:7]:
        raise ValueError("行情未覆盖实验区间")
    return rows[0],rows[-1]+1


def account(s,b,l,u,signals,fee):
    venue=data.venue(s)
    rule=dict(symbol=s,market=venue,interval="1d",side="long",hold=0,size=1.,
              proof=dict(costs=["初始资金100万元"]))
    stats,trades,curve=engine.simulate(b,rule,start=l,end=u,bps=fee,mark_end=True,
                                      first_signal=True,funding_on=False,**signals)
    check_ledger(b,signals,l,u,fee,venue=="cn",stats,trades)
    return stats,trades,curve


def reasons(m):
    failed=[]
    if m["net"]<=0:
        failed.append("净收益非正")
    if m["edge"]<=0:
        failed.append("未跑赢持有")
    if m["wins"]<=m["markets"]//2:
        failed.append("跑赢市场未过半")
    if m["stress"]<=max(0,m["benchmark"]):
        failed.append("双倍成本下优势不足")
    if m["delay"]<=max(0,m["benchmark"]):
        failed.append("延迟一日后优势不足")
    if m["min_trades"]<PLAN["min_trades"]:
        failed.append("至少一处不足5笔平仓")
    if m["without_best"]<=0:
        failed.append("各去掉最佳一笔后不盈利")
    return failed


def evaluate(rule,panel,test):
    universe=PLAN["test" if test else "dev"]
    details,paths={},[]
    for s in universe:
        b=panel[s]
        l,u=bounds(b,test)
        signals=lab_rules.schedule(b,l,u,rule)
        delayed=lab_rules.schedule(b,l,u,rule,1)
        try:
            stats,trades,path=account(s,b,l,u,signals,PLAN["fee"])
            stress=account(s,b,l,u,signals,PLAN["stress"])[0]
            delay=account(s,b,l,u,delayed,PLAN["fee"])[0]
        except ValueError as e:
            if str(e).startswith(("A 股开盘","资金不足")):
                return dict(fail=[str(e)],metrics=None,details={})
            raise
        paths.append(path)
        best=max([0.]+[t["net"] for t in trades])
        details[s]=dict(stats,stress=stress["total"],delay=delay["total"],
                        without_best=(1+stats["total"])/(1+best)-1,ledger=trades)
    rows=list(details.values())
    m={k:fmean(x[k] for x in rows) for k in ("total","stress","delay","benchmark","without_best")}
    m.update(net=m.pop("total"),markets=len(rows),min_trades=min(x["trades"] for x in rows),
             wins=sum(x["total"]>x["benchmark"] for x in rows),
             worst_drawdown=min(x["drawdown"] for x in rows))
    m["edge"]=m["net"]-m["benchmark"]
    fail=reasons(m)
    if test:
        if len({tuple(x[0] for x in path) for path in paths})!=1:
            raise ValueError("验证交易日不匹配")
        paired=[(day[0][0],fmean(x[1] for x in day),fmean(x[2] for x in day)) for day in zip(*paths)]
        m["p"]=bootstrap(paired,digest([PLAN,rule]))
        m["adjusted"]=min(1.,m["p"]*PLAN["attempts"])
        if m["adjusted"]>PLAN["alpha"]:
            fail.append("36次校正后证据不足")
    return dict(metrics=m,fail=fail,details=details)


def state(b,l,u,delay=0):
    return [b[i].close>fmean(x.close for x in b[i-19:i+1]) for i in range(l-1-delay,u-1-delay)]


def shuffle_mask(mask,rng):
    blocks=[(flag,len(list(items))) for flag,items in groupby(mask)]
    lengths={flag:[n for t,n in blocks if t==flag] for flag in (False,True)}
    for pool in lengths.values():
        rng.shuffle(pool)
    return [v for flag,_ in blocks for v in [flag]*lengths[flag].pop()]


def replay(b,l,u,mask,fee):
    signals=dict(entries=[False]*len(b),exits=[False]*len(b))
    for i,v in enumerate(mask):
        if v!=(mask[i-1] if i else False):
            signals["entries" if v else "exits"][l+i-1]=True
    return engine.simulate(b,dict(market="spot",hold=0,side="long"),start=l,end=u,bps=fee,
                           first_signal=True,mark_end=True,funding_on=False,**signals)


def mask_return(prices,mask,bps):
    fee=bps/10000
    nav=1.
    start=None
    cash_move=0.
    for i,flag in enumerate(mask):
        if flag and start is None:
            start=prices[i]
        if not flag:
            if start is not None:
                nav*=prices[i]/start*(1-fee)-fee
                start=None
            cash_move+=math.log(prices[i+1]/prices[i])
    if start is not None:
        nav*=prices[-1]/start-fee
    return nav-1,cash_move


def h01(panel):
    """Exploratory V8-period control. Keep complete runs, including the boundaries."""
    results={}
    draws=PLAN["h01_draws"]
    for s in ("BTCUSDT","ETHUSDT"):
        b=panel[s]
        l,u=bounds(b,True)
        exposure=fmean(state(b,*bounds(b,False)))
        prices=[x.open for x in b[l:u]]+[b[u-1].close]
        mask=state(b,l,u)
        stats,trades,_=replay(b,l,u,mask,10)
        stressed=replay(b,l,u,mask,20)[0]["total"]
        delayed=replay(b,l,u,state(b,l,u,1),10)[0]["total"]
        actual,missed=mask_return(prices,mask,10)
        if abs(actual-stats["total"])>1e-9:
            raise ValueError("持仓段复算失败")
        rng=Random(digest([s,PLAN,"H01"]))
        unique=set()
        sims=[]
        for _ in range(draws):
            other=shuffle_mask(mask,rng)
            unique.add(bytes(other))
            base,cash=mask_return(prices,other,10)
            sims.append((base,mask_return(prices,other,20)[0],cash))
        best=max([0.]+[t["net"] for t in trades])
        results[s]=dict(stats,stress=stressed,delay=delayed,exposure=fmean(mask),
                        fixed=exposure*stats["benchmark"],train_exposure=exposure,
                        distinct=len(unique),cash_log_move=missed,random_cash_log=median(x[2] for x in sims),
                        without_best=(1+actual)/(1+best)-1,simulations=sims)
    rows=list(results.values())
    paired=list(zip(*(r.pop("simulations") for r in rows)))
    med,stress_med=[median(math.log1p(fmean(x[i] for x in pair)) for pair in paired) for i in (0,1)]
    net=fmean(r["total"] for r in rows)
    edge=math.log1p(net)-med
    stress_edge=math.log1p(fmean(r["stress"] for r in rows))-stress_med
    trimmed=math.log1p(fmean(r["without_best"] for r in rows))-med
    verdict="排列不足" if min(r["distinct"] for r in rows)<1000 else (
        "不支持择时" if edge<=0 else "压力或集中度未通过" if min(stress_edge,trimmed)<=0 else "仅供后续验证")
    return dict(details=results,net=net,random=math.expm1(med),edge_log=edge,stress_log=stress_edge,
                trimmed_log=trimmed,verdict=verdict,cash_return=0,draws=draws)
