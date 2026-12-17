"""Prequential discount selection with fully matured outcomes. No cross-horizon training."""
from collections import Counter
from math import sqrt,isclose
from pathlib import Path
from random import Random
from statistics import fmean,pstdev,median
from evolution import financials
from factors.data import digest
from factors.study import seal
from foundation.catalog import lock
from foundation.ingest import market,read,save
from research_export import table
from recovery.paper import load as checked
from . import accounts,engine,panel,portfolio as pf,library
from .accounts import RUN,DOC

PRIOR="25"
WINDOW=60
GATE=dict(years=7,comparisons=["quality","spy"],draws=4999,seed=19001)
AUX=("matched","once","fixed_matched","fixed_once","zero")
NAMES=pf.ARMS+AUX


def choose(memory,signal,horizon):
    history=[v for v in memory if v["exit"]<signal][-WINDOW:]
    out=dict(cutoff=signal,n=len(history),end=history[-1]["exit"] if history else None,scores={})
    if len(history)<12:
        return dict(out,chosen=PRIOR)
    for level in pf.LEVELS:
        diff=[v[level]-v["full"] for v in history]
        out["scores"][level]=fmean(diff)-.5*pstdev(diff)/sqrt(max(1,len(diff)/horizon))
    return dict(out,chosen=max(out["scores"],key=out["scores"].get))


def paired(a,b,h):
    diff=[x["net"]-y["net"] for x,y in zip(a,b)]
    annual=[fmean(diff[i:i+12]) for i in range(0,len(diff),12)]
    rng=Random(GATE["seed"]+h)
    size=max(12,h)
    sample=[]
    for _ in range(GATE["draws"]):
        batch=[]
        while len(batch)<len(diff):
            i=rng.randrange(len(diff))
            batch.extend(diff[(i+j)%len(diff)] for j in range(size))
        sample.append(fmean(batch[:len(diff)]))
    sample.sort()
    q=int(.025*len(sample))
    return dict(gap=fmean(diff),low=sample[q],high=sample[-1-q],wins=sum(x>1e-10 for x in annual),
                ties=sum(abs(x)<=1e-10 for x in annual))


def summary(values):
    r=[v["net"] for v in values]
    return dict(**{k:fmean(v[k] for v in values) for k in
              ("net","stress","delay","loss","cash","invested","late","uncertain","count")},
              **{k:sum(v[k] for v in values) for k in ("missing","mergers","unresolved")},
              worst=min(r),median=median(r),positive=sum(v>0 for v in r))


def analysis(records,h):
    groups={k:[x for x in records if x["arm"]==k] for k in NAMES}
    if any(len(x)!=panel.N for x in groups.values()):
        raise ValueError("cohort coverage")
    stats={k:summary(v) for k,v in groups.items()}
    tests={k:paired(groups["learned"],groups[k],h) for k in (*GATE["comparisons"],"fixed","matched","once")}
    tests["fixed_vs_matched"]=paired(groups["fixed"],groups["fixed_matched"],h)
    tests["fixed_vs_once"]=paired(groups["fixed"],groups["fixed_once"],h)
    f=stats["learned"]
    passed=all(tests[k]["wins"]>=GATE["years"] and tests[k]["low"]>0 and
               all(f[field]>stats[k][field] for field in ("net","stress","delay","loss"))
               for k in GATE["comparisons"]) and f["missing"]==0 and f["unresolved"]==0
    return dict(stats=stats,tests=tests,passed=passed)


def coverage(months):
    rows=[]
    for m in months[:panel.N]:
        x=m["stocks"]
        candidates=[s for s,v in x.items() if v["quality"] and v["margin"]>=engine.FLOOR]
        rows.append(dict(day=m["signal"],members=m["members"],covered=len(x),
            positive=sum(v["value"] is not None for v in x.values()),quality=sum(v["quality"] for v in x.values()),
            opportunities=len(candidates),**m["skips"]))
    return rows


def plan(m,ranks,i,h,chosen):
    fixed=pf.pick(m,ranks,i,h,engine.FLOOR)
    learned=pf.pick(m,ranks,i,h,pf.LEVELS[chosen])
    return dict(**pf.common(ranks,i),fixed=fixed,learned=learned,matched=pf.neutral(learned,ranks),
            fixed_matched=pf.neutral(fixed,ranks),fixed_once=[x for x in fixed if x[0]==i],
            once=[x for x in learned if x[0]==i])


def run(verify=False):
    with lock():
        p,sha=panel.load()
        m=p["months"]
        p["rights"]=pf.deals.rights()
        files=[Path(module.__file__) for module in (accounts,panel,pf,engine,financials,library,pf.deals)]+[Path(__file__)]
        protocol=dict(panel=sha,code={f.name:market.sha(f.read_bytes()) for f in files},
            sources=digest(library.CARDS),thresholds=pf.LEVELS,n=panel.N,review=panel.REVIEW,
            window=WINDOW,prior=PRIOR,horizons=panel.HORIZONS,capacity=engine.K,arms=NAMES,
            cost=pf.FEE,gate=GATE,events=p["rights"],terms=pf.deals.TERMS)
        start=chain=seal(RUN/"protocol.json",protocol,verify)
        ranks=[pf.rank_month(x) for x in m if "stocks" in x]
        score=pf.Scorer(p)
        memory={h:[] for h in panel.HORIZONS}
        rows=[]
        choices=[]
        years=[]
        for y in range(10):
            first=y*12
            targets=[]
            batch=[]
            for h in panel.HORIZONS:
                decision=choose(memory[h],m[first]["signal"],h)
                choices.append(dict(round=y+1,h=h,**decision))
                for i in range(first,first+12):
                    paths=plan(m,ranks,i,h,decision["chosen"])
                    alt={k:pf.pick(m,ranks,i,h,v) for k,v in pf.LEVELS.items()}
                    paths.update(quality=alt["full"],zero=alt["zero"])
                    targets.append(dict(h=h,i=i,paths=paths,candidates=alt))
            # The decision is fixed for all twelve launches. Later reviews see only their own cutoff.
            chain=seal(RUN/f"batch-{y+1:02}.json",dict(previous=chain,choices=choices[-4:],targets=targets),verify)
            for t in targets:
                i,h=t["i"],t["h"]
                trial={k:score.settle(i,h,w)["net"] for k,w in t["candidates"].items()}
                memory[h].append(dict(exit=m[i+h]["entry"],**trial))
                for k,tickets in t["paths"].items():
                    batch.append(dict(round=y+1,h=h,arm=k,i=i,**score.settle(i,h,tickets)))
            rows.extend(batch)
            for h in panel.HORIZONS:
                years.append(dict(round=y+1,h=h,first=m[first]["entry"],last=m[first+11]["entry"],
                    **{k:fmean(r["net"] for r in batch if r["h"]==h and r["arm"]==k) for k in NAMES}))
            print(y+1,chain[:12],flush=True)
        by_h={str(h):analysis([r for r in rows if r["h"]==h],h) for h in panel.HORIZONS}
        inventory=coverage(m)
        pool=[x for d in m[:panel.N] for x in d["stocks"].values()]
        examples=[]
        for i in (0,23,59,80,81,96,107,119):
            for s in sorted(set(ranks[i]["good"][:3]+["AAPL","MSFT","NVDA"])):
                if s in m[i]["stocks"]:
                    examples.append(library.explain(s,m[i],m[i]["stocks"][s]))
        result=dict(protocol=start,head=chain,ledger=digest(rows),choices=choices,years=years,samples=by_h,
            cards=library.CARDS,coverage=inventory,issuers=len(set(v["cik"] for v in pool)),
            reports=len(set(v["accession"] for v in pool)),first=m[0]["entry"],last=m[panel.N-1]["entry"],
            end=m[-1]["entry"],examples=examples)
        key=seal(RUN/"result.json",result,verify)
        table(RUN/"cohorts.csv",rows)
        table(RUN/"choices.csv",choices)
        table(RUN/"rounds.csv",years)
        table(RUN/"coverage.csv",inventory)
        table(RUN/"metrics.csv",[dict(h=h,arm=k,**v) for h,r in by_h.items() for k,v in r["stats"].items()])
        table(RUN/"comparisons.csv",[dict(h=h,comparison=k,**v) for h,r in by_h.items() for k,v in r["tests"].items()])
        print("verified" if verify else "reported",key)
