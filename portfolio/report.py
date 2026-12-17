"""Evaluate locked schedules. Historical diagnostics do not feed back into search."""
from collections import defaultdict
from math import prod
from pathlib import Path
from random import Random
from statistics import fmean

from factors.data import digest
from factors.study import seal
from foundation.ingest import read, market
from foundation.catalog import lock
from research_export import table
from . import engine as eng, data, study
from .search import ARMS, YEARS, SIZE

RUN=data.RUN
RESULT=RUN/"results.json"
GROUPS=("A","B","C","D","E")
NAMES=(*GROUPS,"no_sizing","no_elite","no_memory","risk_match","cash","equal")


def plans(pl,rounds,final):
    span=pl.span(2026,2026) if final else pl.span(YEARS[0],YEARS[-1])
    schedules={"A":pl.plan("hold",span),"B":pl.plan([eng.FIXED],span),
               "cash":pl.plan([eng.CASH],span),"equal":pl.plan([dict(eng.FIXED,count="9")],span)}
    for name in study.VARIANTS:
        plan={}
        for year,choice in ([(2026,rounds[-1])] if final else zip(YEARS,rounds)):
            rules=list(choice[name]["selected"].values())
            plan.update(pl.plan(rules,pl.span(year,year)))
        schedules[name]=plan
    schedules["risk_match"]={i:[sum(w)]+[0.]*(len(w)-1) for i,w in schedules["E"].items()}
    return schedules,span


def periods(rows,n):
    parts=defaultdict(list)
    for r in rows:
        parts[r["day"][:n]].append(1+r["r"])
    return {k:prod(v)-1 for k,v in parts.items()}


def interval(values):
    rng=Random(14001)
    means=[]
    n=len(values)
    for _ in range(4999):
        batch=[]
        while len(batch)<n:
            i=rng.randrange(n)
            batch.extend(values[(i+j)%n] for j in range(6))
        means.append(fmean(batch[:n]))
    means.sort()
    return dict(months=n,mean=fmean(values),low=means[124],high=means[-125])


def compare(paths):
    monthly={a:periods(rows,7) for a,rows in paths.items()}
    annual={a:periods(rows,4) for a,rows in paths.items()}
    labels={d:("up" if r>.02 else "down" if r<-.02 else "flat") for d,r in monthly["A"].items()}
    regimes=[]
    for state in ("down","flat","up"):
        dates=[d for d,v in labels.items() if v==state]
        if dates:
            regimes.append(dict(state=state,months=len(dates),
                **{a:fmean(monthly[a][d] for d in dates) for a in GROUPS}))
    effects={}
    if len(monthly["A"])>=60:
        for a,b in [("E","A"),("E","B"),("D","C"),("E","D"),("E","risk_match"),
                    ("E","no_elite"),("E","no_sizing"),("E","no_memory")]:
            effects[a+"-"+b]=interval([v-monthly[b][k] for k,v in monthly[a].items()])
    return dict(annual=annual,regimes=regimes,effects=effects,monthly=monthly)


def evaluate(p,pl,rounds,final,scope):
    schedule,span=plans(pl,rounds,final)
    paths={a:eng.ledger(p,span,schedule[a],detail=True) for a in NAMES}
    stats={}
    for a,rows in paths.items():
        s=eng.metrics(rows,paths["A"])
        for tag,opts in [("stress",{"bps":20}),("delay",{"lag":1}),("no_yield",{"cash_on":False})]:
            other=eng.ledger(p,span,schedule[a],**opts)
            s[tag]=eng.annual(other)
        stats[a]=s
    result=dict(stats=stats,first=paths["A"][0]["day"],last=paths["A"][-1]["day"],
                ledger=digest(paths),**compare(paths))
    table(RUN/(scope+"-daily.csv"),[dict(arm=a,**r) for a in NAMES for r in paths[a]])
    return result


def trials(pl,rounds):
    """Same 2026 window for every vintage. Ex post frontier is diagnostic only."""
    span=pl.span(2026,2026)
    memo={}
    points=[]
    for year,choice in zip(YEARS,rounds):
        for arm in ARMS:
            group=choice[arm]
            for key,r in sorted(group["fresh"].items()):
                uid=digest(r)
                if uid not in memo:
                    plan=pl.plan([r],span)
                    rows=eng.ledger(pl.p,span,plan)
                    s=eng.risk(rows)
                    s["exposure"]=fmean(v["exposure"] for v in rows)
                    s["total"]=rows[-1]["nav"]-1
                    memo[uid]=s
                points.append(dict(id=key,arm=arm,year=year,selected=key in group["selected"],
                       training_front=key in group["front"],forward=group["forward"][key],**memo[uid]))
    if len(points)!=SIZE*len(YEARS)*len(ARMS):
        raise ValueError("proposal count")
    ids=study.front({p["id"]:p for p in points})
    for p in points:
        p["front"]=p["id"] in ids
    return points,len(memo)


def run_report(verify=False):
    frozen=read(study.FROZEN)
    seal(study.FROZEN,frozen["payload"],True)
    rounds=frozen["payload"]["rounds"]
    samples={}
    for name in data.SETS:
        p=data.load(name)
        pl=eng.Planner(p)
        if name=="main":
            if digest(study.protocol(p))!=digest(frozen["payload"]["design"]):
                raise ValueError("protocol changed")
            points,unique=trials(pl,rounds)
        for final in (False,True):
            scope=name+("_final" if final else "")
            samples[scope]=evaluate(p,pl,rounds,final,scope)
    results=dict(samples=samples,points=points,unique=unique,frozen=frozen["sha"],
                 implementation=market.sha(Path(__file__).read_bytes()))
    sha=seal(RESULT,results,verify)
    table(RUN/"metrics.csv",[dict(sample=sample,arm=a,**s) for sample,r in samples.items()
                              for a,s in r["stats"].items()])
    table(RUN/"candidates.csv",points)
    table(RUN/"annual.csv",[dict(sample=k,year=y,**{a:v[y] for a,v in group["annual"].items()})
          for k,group in samples.items() for y in group["annual"]["A"]])
    print("verified" if verify else "reported",sha,len(points),unique,flush=True)
    for sample,r in samples.items():
        print(sample,[(a,round(r["stats"][a]["total"],4),round(r["stats"][a]["drawdown"],4))
                      for a in GROUPS])


def view():
    if not RESULT.exists():
        return {}
    obj=read(RESULT)
    result=obj["payload"]
    if digest(result)!=obj["sha"] or seal(study.FROZEN,read(study.FROZEN)["payload"],True)!=result["frozen"]:
        raise ValueError("invalid portfolio archive")
    return dict(signature=obj["sha"],**result)


def run(action):
    with lock():
        if action=="build":
            data.build()
            return
        if action=="run" and not study.FROZEN.exists():
            study.evolve()
        if action=="verify":
            study.evolve(True)
        run_report(action=="verify")
