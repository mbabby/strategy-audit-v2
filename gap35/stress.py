"""Exploratory checks only. No feedback from these diagnostics to locked forecasts."""
from random import Random
from statistics import fmean,median
from .score import group,average,payoff,loss,summary,BASES
from .panel import load,PLAN
from .database import sources


def matched(rows,draws=10000):
    # Hold the number of active events fixed within each period.
    rng=Random(35)
    groups=[]
    for sub in group(rows,"round").values():
        counts=sum(r["invest"]["full"] for r in sub)
        values=[r["post"]["holding"]/len(sub) for r in sub]
        groups.append((values,counts))
    actual=sum(r["post"]["holding"]*r["invest"]["full"]/len(sub)
               for sub in group(rows,"round").values() for r in sub)
    return sum(sum(sum(rng.sample(seq,n)) for seq,n in groups)>=actual-1e-10
               for _ in range(draws))/draws


def check(z):
    rows=z["events"]
    cases=load(PLAN)["payload"]["cases"]
    src=sources()
    by={(s,p):[] for s,p,*_ in src["guidance"]}
    for s,p,d,_,v,_,_ in src["consensus"]:
        by[s,p].append((d,v))
    latest=[]
    by_date=[]
    for r,x in zip(rows,cases):
        values=by[r["symbol"],r["truth"]["end"]]
        d,v=max((d,v) for d,v in values if d<x["entry"])
        latest.append(loss(v,r["truth"]["actual"]))
        if d!=next(k[2] for k in src["consensus"] if k[0]==r["symbol"] and k[1]==r["truth"]["end"] and k[6]):
            by_date.append(r["key"])
    def test(rule):
        return average(rows,lambda r:payoff(*r["truth"]["holding"],rule(r)))
    def eval_brier(key):
        def forecast(r):
            if key=="beat":
                return r["post"]["surprise"]>0
            return r["post"]["holding"]>0
        seen=[]
        errs=[]
        for sub in group(rows,"round").values():
            prior=(1+sum(seen))/(2+len(seen))
            errs.extend((prior-forecast(r))**2 for r in sub)
            seen.extend(forecast(r) for r in sub)
        return fmean(errs)
    return dict(latestMape=fmean(latest),updated=by_date,matched=matched(rows),
                rollingBrier={k:eval_brier(k) for k in ("beat","up")},
                both=sum(r["error"]["full"]<min(r["error"]["market"],r["error"]["guide"]) for r in rows),
                robustBeat=sum(r["post"]["surprise"]>=1 for r in rows),
                neverMiss=sum(r["post"]["surprise"]>0 for r in rows)/len(rows),
                fullGapOnly=test(lambda r:r["predictions"]["full"]>=r["truth"]["market"]*1.01),
                upOnly=test(lambda r:r["votes"]["full"]["up"]>=55),
                hindsightBeat=test(lambda r:r["post"]["surprise"]>0),
                medianDays=median(x["daysOld"] for x in cases),
                zacks=summary([r for r in rows if any(k[0]==r["symbol"] and k[1]==r["truth"]["end"]
                               and k[3]=="Zacks" and k[6] for k in src["consensus"])]),
                revenueWins={k:sum(r["error"]["full"]<r["error"][k] for r in rows)
                             for k in [*BASES,"anchors"]})
