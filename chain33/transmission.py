"""Evidence against a proposed channel. Only settled labels may enter a history."""
from math import sqrt
from statistics import fmean,median
from random import Random
from .report import DOC,read,LABELS,PLAN,NAMES,payout,FRICTION,POLICY

CHECKS=DOC/"v33-checks.json"


def correlation(a,b):
    if len(a)!=len(b) or len(a)<3:
        return None
    x=[v-fmean(a) for v in a]
    y=[v-fmean(b) for v in b]
    den=sqrt(sum(v*v for v in x)*sum(v*v for v in y))
    return sum(i*j for i,j in zip(x,y))/den if den else None


def check_dates(p):
    for drivers in p["sources"].values():
        for d in drivers:
            if not d["end"]<d["filed"]<p["signal"]:
                raise ValueError("driver timing")
            old=d["lag"]
            if old and not old["end"]<old["filed"]<d["filed"]:
                raise ValueError("lag timing")


def channels():
    out={k:[] for k in NAMES}
    for p,t in zip(read(PLAN)["rounds"],read(LABELS)):
        check_dates(p)
        for k,pool in p["sets"].items():
            paired=[(x,t["actual"][str(x["cik"])]["future"]) for x in pool]
            valid=[(x,y) for x,y in paired if y]
            out[k].append(dict(year=p["year"],capex=median(x["chain"][0] for x in pool),
                 lag=median(x["chain"][3] for x in pool),wrong=median(x["wrong"][0] for x in pool),
                 sales=median(y["growth"] for x,y in valid),margin=median(y["margin"] for x,y in valid),
                 acceleration=median(y["growth"]-x["fin"][0] for x,y in valid),n=len(valid)))
    result={}
    for k,rows in out.items():
        result[k]=dict(points=rows)
        for field in ("sales","margin","acceleration"):
            result[k][field]={feature:correlation([x[feature] for x in rows],[x[field] for x in rows])
                              for feature in ("capex","lag","wrong")}
    return result


def sensitivity(report):
    rng=Random(3329)
    groups=[]
    yearly=[]
    for p,t,r in zip(read(PLAN)["rounds"],read(LABELS),report["years"]):
        book={int(k):payout(v["pay"]) for k,v in t["actual"].items()}
        groups.extend([[book[x["cik"]] for x in pool] for pool in p["sets"].values()])
        spy=t["spy"]*FRICTION
        state={}
        for k in ("chain","plain","base","dual"):
            picks=r["portfolios"]["all"][k]["ids"]
            candidates=[(book[i]-spy)/8 for i in picks]
            state[k]=dict(contribution={str(i):v for i,v in zip(picks,candidates)},
                          net=fmean(book[i] for i in picks)-spy-POLICY["annual"])
        yearly.append(state)
    ns=[fmean(fmean(rng.sample(group,2)) for group in groups)-1-POLICY["annual"] for _ in range(10000)]
    results={}
    for k in yearly[0]:
        stats=report["returns"]["all"][k]
        ids={i for row in yearly for i in row[k]["contribution"]}
        effects={i:fmean(row[k]["contribution"].get(i,0.) for row in yearly) for i in ids}
        best=max(sorted(ids),key=effects.get)
        results[k]=dict(best=best,without=stats["excess"]-effects[best],
                        randomAtLeast=sum(x>=stats["mean"] for x in ns))
    return dict(channels=channels(),sensitivity=results)
