"""Paired year blocks. Gates compare point errors, not a portfolio P&L."""
from statistics import fmean
from random import Random
from .forecast import ARMS,CONTROLS,TASKS,SCALE

DRAWS=4999
SEED=22001


def avg(xs):
    return fmean(xs) if xs else None


def metrics(rows,arm):
    scores=[]
    for j in range(3):
        pts=[r["points"][arm][j] for r in rows]
        labels=[r["actual"][j] for r in rows]
        hist=[(r["intervals"][arm][j],r["actual"][j]) for r in rows if r["intervals"][arm][j]]
        scores.append(dict(mae=fmean(abs(a-b) for a,b in zip(pts,labels)),
            hit=fmean((a>0)==(b>0) for a,b in zip(pts,labels)),
            up=fmean(b>0 for b in labels),n_interval=len(hist),
            brier=avg([(p["probability"]-(y>0))**2 for p,y in hist]),
            coverage=avg([p["low"]<=y<=p["high"] for p,y in hist]),
            width=avg([p["high"]-p["low"] for p,y in hist])))
    return dict(n=len(rows),metrics=scores,loss=fmean(x["mae"]/s for x,s in zip(scores,SCALE)))


def paired(values):
    rng=Random(SEED)
    n=len(values)
    # Resample 2-year circular blocks to preserve adjacent-year dependence.
    draws=[]
    for _ in range(DRAWS):
        starts=[rng.randrange(n) for _ in range(n//2)]
        draws.append(fmean(values[(i+j)%n] for i in starts for j in range(2)))
    draws.sort()
    q=int(DRAWS*.025)
    return dict(delta=fmean(values),low=draws[q],high=draws[-1-q],
                wins=sum(x< -1e-12 for x in values),ties=sum(abs(x)<=1e-12 for x in values))


def summary(records):
    ok=[r for r in records if r["actual"] is not None]
    by_year=[]
    for year in sorted({x["year"] for x in records}):
        fold=[r for r in ok if r["year"]==year]
        by_year.append(dict(year=year,n=len(fold),arms={k:metrics(fold,k) for k in ARMS}))
    if len(by_year)!=10:
        raise ValueError("expected ten annual rounds")
    stats={k:metrics(ok,k) for k in ARMS}
    for k in ARMS:
        stats[k]["year_loss"]=fmean(x["arms"][k]["loss"] for x in by_year)
    tests={}
    for a,b in [("adaptive",k) for k in ARMS[:-1]]+[("debate","analyst"),("analyst","guidance"),("guidance","numeric")]:
        tests[a+"_"+b]=paired([x["arms"][a]["loss"]-x["arms"][b]["loss"] for x in by_year])
    passed=len(ok)>=.95*len(records) and all(
        tests["adaptive_"+k]["wins"]>=7 and tests["adaptive_"+k]["high"]<0
        and all(a["mae"]<b["mae"] for a,b in zip(stats["adaptive"]["metrics"],stats[k]["metrics"]))
        for k in CONTROLS)
    agreement=[(r["signals"]["main"][j]>0)==(r["signals"]["bear"][j]>0) for r in records for j in range(3)]
    return dict(n=len(records),issuers=len({r["cik"] for r in records}),resolved=len(ok),
                agreement=fmean(agreement),rounds=by_year,arms=stats,tests=tests,passed=passed)
