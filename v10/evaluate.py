"""All positions use past observations. The matched reference is retrospective only."""
from collections import Counter, defaultdict
from math import sqrt, prod
from statistics import fmean, median, pstdev
from random import Random

import engine
import lab_rules
from transport import check_ledger, digest
from . import feeds

PLAN=dict(batches=["US","CN","SPOT"],rounds=3,slots=4,arms="ABC",attempts=108,
          dev=feeds.DEV,test=feeds.TEST,split="2025-01-01",start="2021-01-01",end=feeds.CUTOFF,
          fee=10,stress=20,risk=.12,bin=.05,vol_days=20,trend=120,block=20,draws=4999,
          min_closed=5,min_markets=2,alpha=.05,model=lab_rules.MODEL)
GROUPS=("US","CN","SPOT")
STATES=("up","down")


def features(b,i,scale):
    # i is the execution open. Every close used below precedes i.
    sigma=pstdev(b[j].close/b[j-1].close-1 for j in range(i-PLAN["vol_days"],i))*sqrt(scale)
    band=int(sigma/PLAN["bin"])+1
    weight=min(1.,PLAN["risk"]/(band*PLAN["bin"]))
    state="up" if b[i-1].close>fmean(x.close for x in b[i-PLAN["trend"]:i]) else "down"
    return (b[i].time[:4],state,band),weight


def panel(symbols,test):
    out={}
    for s in symbols:
        venue=next(v for v in GROUPS if s in feeds.ALL[v])
        b=feeds.load(s)
        if not test:
            b=[x for x in b if x.time[:10]<PLAN["split"]]
        start=PLAN["split"] if test else PLAN["start"]
        l=next(i for i,x in enumerate(b) if x.time[:10]>=start)
        if l<122:
            raise ValueError("预热不足")
        scale=365 if venue=="SPOT" else 252
        cells=[features(b,i,scale) for i in range(l,len(b))]
        returns=[(b[i+1].open if i+1<len(b) else b[i].close)/b[i].open-1 for i in range(l,len(b))]
        out[s]=(b,l,venue,cells,returns,scale)
    return out


def mask(signals,l,n):
    live=False
    flags=[]
    for i in range(l-1,n-1):
        if signals["exits"][i]:
            live=False
        if signals["entries"][i]:
            live=True
        flags.append(live)
    return flags


def matched(flags,cells,returns,fee):
    """Each calendar year x prior trend x vol band has identical assigned capital-days."""
    total=Counter(key for key,w in cells)
    used=Counter(key for on,(key,w) in zip(flags,cells) if on)
    allocation=[w*on for on,(_,w) in zip(flags,cells)]
    reference=[w*used[key]/total[key] for key,w in cells]
    prev=0.
    diff=[]
    risk_net=[]
    for a,ref,r in zip(allocation,reference,returns):
        cost=abs(a-prev)*fee/10000
        ret=a*r-cost
        diff.append(ret-ref*r)
        risk_net.append(ret)
        prev=a*(1+r)/(1+ret)
    return diff,allocation,reference,risk_net


def ledger(s,b,l,venue,sig,bps):
    rule=dict(symbol=s,market={"CN":"cn","US":"us","SPOT":"spot"}[venue],
              interval="1d",side="long",hold=0,size=1.,proof=dict(costs=["初始资金100万元"]))
    stats,trades,_=engine.simulate(b,rule,start=l,end=len(b),bps=bps,mark_end=True,
                                  first_signal=True,funding_on=False,**sig)
    check_ledger(b,sig,l,len(b),bps,venue=="CN",stats,trades)
    return stats,trades


def trial(s,inputs,r):
    b,l,venue,cells,returns,scale=inputs
    sig=lab_rules.schedule(b,l,len(b),r)
    delayed=lab_rules.schedule(b,l,len(b),r,1)
    flags=mask(sig,l,len(b))
    diff,a,ref,risk=matched(flags,cells,returns,PLAN["fee"])
    stressed=matched(flags,cells,returns,PLAN["stress"])[0]
    lag=matched(mask(delayed,l,len(b)),cells,returns,PLAN["fee"])[0]
    base,trades=ledger(s,b,l,venue,sig,PLAN["fee"])
    stress=ledger(s,b,l,venue,sig,PLAN["stress"])[0]
    delay=ledger(s,b,l,venue,delayed,PLAN["fee"])[0]
    def subset(label):
        values=[v for v,((year,state,_),_) in zip(diff,cells) if label in (year,state)]
        return fmean(values)*scale if values else None
    groups={k:subset(k) for k in (*STATES,*sorted({key[0] for key,w in cells}))}
    return dict(venue=venue,net=base["total"],benchmark=base["benchmark"],closed=base["trades"],
                dd=base["drawdown"],stress=stress["total"],delay=delay["total"],exposure=fmean(flags),
                risk_net=prod(1+x for x in risk)-1,allocated=fmean(a),control=fmean(ref),
                edge=fmean(diff)*scale,stress_edge=fmean(stressed)*scale,lag_edge=fmean(lag)*scale,
                groups=groups,trades=trades),{bar.time[:10]:v*scale/len(diff) for bar,v in zip(b[l:],diff)}


def adjusted(paths):
    # Common calendar blocks keep cross-market co-movement. A closed venue contributes zero.
    days=sorted(set().union(*paths))
    xs=[fmean(p.get(d,0.) for p in paths) for d in days]
    n=len(xs)
    prefix=[0.]
    for x in xs+xs[:PLAN["block"]]:
        prefix.append(prefix[-1]+x)
    observed=prefix[n]
    if observed<=0:
        return 1.
    rng=Random(20261217)
    count=0
    for _ in range(PLAN["draws"]):
        sample=0.
        for j in range(0,n,PLAN["block"]):
            i=rng.randrange(n)
            sample+=prefix[i+min(PLAN["block"],n-j)]-prefix[i]
        count+=sample-observed>=observed-1e-12
    return min(1.,PLAN["attempts"]*(count+1)/(PLAN["draws"]+1))


def evaluate(r,universe,test):
    details={}
    paths=[]
    for s,frame in universe.items():
        try:
            details[s],path=trial(s,frame,r)
            paths.append(path)
        except ValueError as exc:
            if not str(exc).startswith(("A 股开盘","资金不足")):
                raise
            return dict(metrics=None,fail=[str(exc)],assets={})
    rows=list(details.values())
    m={k:fmean(x[k] for x in rows) for k in ("net","benchmark","stress","delay","exposure","allocated",
                                             "control","edge","stress_edge","lag_edge","risk_net")}
    m["min_closed"]=min(x["closed"] for x in rows)
    m["venues"]={v:fmean(x["edge"] for x in rows if x["venue"]==v)
                 for v in GROUPS if any(x["venue"]==v for x in rows)}
    m["states"]={}
    for k in rows[0]["groups"]:
        values=[x["groups"][k] for x in rows if x["groups"][k] is not None]
        if values:
            m["states"][k]=fmean(values)
    fail=[]
    for k,label in (("net","净收益非正"),("edge","匹配后无优势"),("stress_edge","成本翻倍后匹配优势消失"),
                    ("lag_edge","延迟后匹配优势消失")):
        if m[k]<=0:
            fail.append(label)
    if m["min_closed"]<PLAN["min_closed"]:
        fail.append("至少一处不足5笔平仓")
    if any(m["states"].get(k,0)<=0 for k in STATES):
        fail.append("趋势环境不稳定")
    if test:
        if sum(x>0 for x in m["venues"].values())<PLAN["min_markets"]:
            fail.append("跨市场未过半")
        if min(m["states"].get(k,0) for k in ("2025","2026"))<=0:
            fail.append("跨年不稳定")
        if min(m["net"],m["stress"],m["delay"])<=max(0,m["benchmark"]):
            fail.append("未持续跑赢持有")
        m["adjusted"]=adjusted(paths)
        if m["adjusted"]>PLAN["alpha"]:
            fail.append("多重比较未通过")
    return dict(metrics=m,fail=fail,assets=details)
