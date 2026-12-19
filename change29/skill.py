"""Independent operating endpoint, with an expanding as-of mechanical reference."""
from collections import defaultdict
from statistics import fmean
from datetime import date
from value.engine import cashflow
from .settle import label
from .rules import preceding,need


def bucket(v):
    if v is None:
        return -1
    return sum(v>=k for k in (.75,1.,1.25,1.75))


def prior(sample,cutoff,k):
    # Fixed shrinkage to 35% (20 pseudo observations) for early sparse years.
    ys=[r["event"] for r in sample if r["bucket"]==k and r["known"]<cutoff]
    return (7+sum(ys))/(20+len(ys))


def background(annual,plan):
    # No issuer ever used in the portfolio or reserved issuer test contributes labels.
    excluded={x["cik"] for m in plan["months"] for x in m["pool"]}
    excluded.update(r["cik"] for r in plan["cases"].values())
    history=defaultdict(list)
    for f in annual:
        if f["cik"] not in excluded:
            history[f["cik"]].append(f)
    sample=[]
    issuers=set()
    for cik,rows in history.items():
        for f in rows:
            b=preceding(f,rows)
            if not b:
                continue
            x=cashflow(f["years"][0])
            y=cashflow(b["years"][0])
            if x is None or x<=0:
                continue
            result=label(f,rows,f["filed"])
            if result:
                sample.append(dict(known=result["filed"],bucket=bucket(round(x/y,5) if y and y>0 else None),
                                   event=result["event"]))
                issuers.add(cik)
    # Release only date/bucket counts. No individual training facts required for replay.
    by=defaultdict(lambda:[0,0])
    for row in sample:
        cell=by[row["known"],row["bucket"]]
        cell[0]+=1
        cell[1]+=row["event"]
    return dict(n=len(sample),issuers=len(issuers),
                counts=[[day,k,n,m] for (day,k),(n,m) in sorted(by.items())])


def auc(pairs):
    pos=[p for y,p in pairs if y]
    neg=[p for y,p in pairs if not y]
    if not pos or not neg:
        return None
    return fmean((a>b)+.5*(a==b) for a in pos for b in neg)


def metrics(rows):
    if not rows:
        return dict(n=0)
    def model(k):
        return dict(brier=fmean((x[k]-x["y"])**2 for x in rows),
                    auc=auc([(x["y"],x[k]) for x in rows]),mean=fmean(x[k] for x in rows))
    return dict(n=len(rows),events=sum(x["y"] for x in rows),
                issuers=len({x["cik"] for x in rows}),grounded=sum(x["verified"] for x in rows),
                **{k:model(k) for k in ("mechanical","gpt","blend","text")})


def evaluate(plan,answers,tape):
    raw=tape["background"]
    sample=[]
    for day,b,n,m in raw["counts"]:
        need(0<=m<=n,"training count")
        sample.extend(dict(known=day,bucket=b,event=j<m) for j in range(n))
    need(len(sample)==raw["n"],"training size")
    report=dict(training=raw["n"],training_issuers=raw["issuers"])
    for outside,name in [(False,"trade"),(True,"reserved")]:
        rows=[]
        missing=0
        for a,x in plan["cases"].items():
            if x["outside"]!=outside:
                continue
            r=tape["actual"][a]
            if not r:
                missing+=1
                continue
            cutoff,v=answers[a]["E"]
            need(x["filed"]<cutoff<r["filed"] and
                 350<=(date.fromisoformat(r["end"])-date.fromisoformat(x["end"])).days<=380,"label clock")
            base=prior(sample,cutoff,bucket(x["fcf_ratio"]))
            pred=v["p"]/100 if v["grounded"] else base
            text=.25 if x["delta"]>=1 else .45 if x["delta"]<=-1 else .35
            rows.append(dict(y=r["event"],cik=x["cik"],verified=v["grounded"],mechanical=base,
                             gpt=pred,blend=(base+pred)/2,text=text))
        report[name]=dict(**metrics(rows),unknown=missing)
    return report
