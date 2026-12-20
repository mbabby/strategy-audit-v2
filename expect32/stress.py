"""Post-hoc diagnostics only. Outcomes here must never generate investable orders."""
from random import Random
from statistics import fmean
from .evaluate import (DOC,PLAN,panel,read,apply,TAPE,RIGHTS,ordered,predictions,
                       payout,performance)

EXTRA=DOC/"v32-stress.json"


def retained(pool,tape,h):
    return [x for x in pool if payout(tape[str(x["cik"])])<max(2,h)]


def interval(groups):
    # Paired difference in absolute error, resampling annual cohorts.
    rng=Random(3221)
    draws=[]
    for _ in range(10000):
        sample=rng.choices(groups,k=len(groups))
        draws.append(sum(v for v,n in sample)/sum(n for v,n in sample))
    draws.sort()
    return [draws[249],draws[9749]]


def compute_stress(z):
    ps=panel()
    apply(ps,read(RIGHTS))
    apply(ps,read(TAPE)["changes"])
    rounds=read(PLAN)["rounds"]
    by=predictions(rounds)
    out={}
    for h in (1,3,5):
        rows=[]
        trims=[]
        for r,p in zip(rounds,ps):
            if str(h) not in p["outcomes"]:
                continue
            t=p["outcomes"][str(h)]
            keep=retained(r["pool"],t["rows"],h)
            cut=[x["s"] for x in r["pool"] if x not in keep]
            trims+=cut
            orders=ordered(keep,by)
            orders["equal"]=[x["cik"] for x in keep]
            rows.append(performance(p,r,h,orders))
        stats={}
        for key in rows[0]["arms"]:
            diff=[r["arms"][key]["hold"]-r["spy"] for r in rows]
            stats[key]=dict(vsSpy=fmean(diff),wins=sum(v>0 for v in diff),
                            vsRule=fmean(r["arms"][key]["hold"]-r["arms"]["mechanical"]["hold"] for r in rows))
        out[str(h)]=dict(cut=trims,stats=stats)
    decisions=z["decisions"]
    # Screen never exposed to V31's GPT. V31's case selection used outcomes,
    # so no investable returns are inferred from that retrospective subset.
    groups=[]
    for r in rounds:
        sample=[x for x in decisions if x["year"]==r["year"] and x["actual"] is not None]
        groups.append((sum(abs(x["actual"]-x["price"])-abs(x["actual"]-1) for x in sample),len(sample)))
    out["pairedMAE"]=interval(groups)
    out["qualityBrier"]={}
    for k in ("cash","sector","price"):
        data=[(by[v["cik"]][k]["quality"]/100,v["durable"]) for v in decisions if v["durable"] is not None]
        out["qualityBrier"][k]=fmean((prob-actual)**2 for prob,actual in data)
    out["investmentBrier"]=fmean((v["invested"]/100-(v["pay"]>v["spy"]))**2 for v in decisions)
    out["technical"]={}
    for field in ("innovation","language"):
        for flag in (True,False):
            idx=1 if field=="innovation" else 8
            ids={x["cik"] for r in rounds for x in r["pool"] if (x["context"][idx] is not None)==flag}
            sample=[x for x in decisions if x["cik"] in ids and x["actual"] is not None]
            out["technical"][field+str(flag)]=dict(n=len(sample),
                improvement=fmean(abs(x["cash"]-x["actual"])-abs(x["sector"]-x["actual"]) for x in sample))
    return out
