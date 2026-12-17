"""A cohort is one unit of capital. Waiting sleeves can be filled only at later opens."""
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache
from math import isclose
from statistics import fmean
from . import deals
from .engine import K,FLOOR
from .panel import REVIEW
from .library import CARDS

ARMS=("spy","universe","yield","quality","fixed","learned")
LEVELS={"full":None,"zero":0.,"15":.15,"25":FLOOR,"40":.40}
REQUIRED={"quality":"profit","capital":"capital","limits":"durable"}
FEE=.001


def eligible(x):
    # The source cards specify which test represents each investment principle.
    if not x["check"]["equity"] or not x["check"]["conversion"]:
        return False
    return all(x["check"][r["field"]] for r in CARDS if r["id"] in REQUIRED)


def rank_month(m):
    pool=m["stocks"]
    if any(c["year"]>int(m["signal"][:4]) for c in CARDS if c["field"]!="review"):
        raise ValueError("late source")
    if {c["id"]:c["field"] for c in CARDS if c["id"] in REQUIRED}!=REQUIRED:
        raise ValueError("incomplete library")
    good=[s for s,x in pool.items() if eligible(x) and x["margin"] is not None]
    if len(good)<K:
        raise ValueError("thin quality set")
    return dict(universe=sorted(pool),
                cheap=sorted(pool,key=lambda s:(-pool[s]["yield_fcf"],s))[:K],
                good=sorted(good,key=lambda s:(-pool[s]["margin"],s)))


def pick(months,ranks,start,horizon,threshold,review=True):
    tickets=[]
    seen=set()
    for j in range(min(horizon,REVIEW) if review else 1):
        idx=start+j
        for s in ranks[idx]["good"]:
            x=months[idx]["stocks"][s]
            if threshold is not None and x["margin"]<threshold:
                break
            if x["cik"] in seen:
                continue
            seen.add(x["cik"])
            tickets.append((idx,s,1/K))
            if len(tickets)==K:
                return tickets
    return tickets


def neutral(tickets,ranks):
    # Match the exact invested dollar slots and dates. Spread each batch over the quality top 20.
    budgets=defaultdict(float)
    for idx,s,w in tickets:
        budgets[idx]+=w
    return [(idx,s,amount/K) for idx,amount in sorted(budgets.items()) for s in ranks[idx]["good"][:K]]


def common(ranks,i):
    r=ranks[i]
    return dict(spy=[(i,"SPY",1.)],universe=[(i,s,1/len(r["universe"])) for s in r["universe"]],
                **{"yield":[(i,s,1/K) for s in r["cheap"]]})


def gross(p,dates,s,buy,sell):
    q=p["quotes"][s]
    if buy not in q:
        return None,"unfilled"
    entry=q[buy][0]
    if sell in q:
        return q[sell][0]/entry,"traded"
    last=dates[s][bisect_left(dates[s],sell)-1]
    if last<buy:
        raise ValueError("missing mark")
    if s in p.get("rights",{}):
        effective,amount=p["rights"][s]
        if last<=effective<=sell:
            from datetime import date
            if (date.fromisoformat(effective)-date.fromisoformat(last)).days<=7:
                _,adj,raw,_=q[last]
                return amount*adj/raw/entry*p["cash"][sell]/p["cash"][effective],"merger"
    return q[last][1]/entry,"unresolved"


class Scorer:
    def __init__(self,p):
        self.p=p
        self.dates={s:sorted(q) for s,q in p["quotes"].items()}
        self.gross=lru_cache(None)(lambda s,b,e:gross(self.p,self.dates,s,b,e))

    def settle(self,i,h,tickets):
        months=self.p["months"]
        cash=self.p["cash"]
        planned=sum(w for j,s,w in tickets)
        if planned>1+1e-10:
            raise ValueError("leverage")
        totals={}
        for clock in ("entry","delay"):
            day=months[i][clock]
            end=months[i+h][clock]
            idle=cash[end]/cash[day]
            net=stress=loss=(1-planned)*idle
            exposure=late=uncertain=0.
            count=miss=deals=bad=0
            for j,s,w in tickets:
                if not i<=j<i+h or w<=0:
                    raise ValueError("invalid ticket")
                buy=months[j][clock]
                factor,status=self.gross(s,buy,end)
                if factor is None:
                    miss+=1
                    net+=w*idle
                    stress+=w*idle
                    loss+=w*idle
                    continue
                amount=w*cash[buy]/cash[day]*factor
                value=amount*(1-FEE)/(1+FEE)
                net+=value
                stress+=amount*(1-2*FEE)/(1+2*FEE)
                if status!="unresolved":
                    loss+=value
                else:
                    bad+=1
                    uncertain+=w
                deals+=status=="merger"
                count+=1
                exposure+=w
                late+=w*(j>i)
            if clock=="entry":
                totals.update(net=net-1,stress=stress-1,loss=loss-1,cash=idle-1,entry=day,exit=end,
                              invested=exposure,late=late,uncertain=uncertain,count=count,missing=miss,
                              mergers=deals,unresolved=bad)
            else:
                totals["delay"]=net-1
        return totals
