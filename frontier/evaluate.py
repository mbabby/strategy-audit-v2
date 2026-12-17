"""Paired comparisons and an exact decomposition for locked annual portfolios."""
from math import log, prod, comb, isclose
from statistics import fmean
from random import Random
from portfolio import engine
from portfolio.report import periods
from .policy import Planner, SKILLS, feasible
from .study import GATE

BASES=("front","matched","random","anchor","6040","spy","cash","exposure")
ARMS=("ai",*BASES)


def interval(gaps):
    rng=Random(GATE["seed"])
    n=len(gaps)
    samples=[]
    for _ in range(GATE["draws"]):
        batch=[]
        while len(batch)<n:
            j=rng.randrange(n)
            batch.extend(gaps[(j+i)%n] for i in range(GATE["block_months"]))
        samples.append(fmean(batch[:n]))
    samples.sort()
    cut=int(len(samples)*.025)
    return dict(mean=fmean(gaps),low=samples[cut],high=samples[-1-cut])


def shapley(values):
    if set(values)!=set(range(16)):
        raise ValueError("all 16 combinations required")
    out={}
    for i,name in enumerate(SKILLS):
        bit=1<<i
        out[name]=sum((values[m|bit]-values[m])/(4*comb(3,bin(m).count("1")))
                      for m in range(16) if not m&bit)
    if not isclose(sum(out.values()),values[15]-values[0],abs_tol=1e-12):
        raise ArithmeticError("attribution gap")
    return out


def attribution(streams,ref):
    # A log contribution is additive across time and across the four switches.
    annual={m:periods(v,4) for m,v in streams.items()}
    benchmark=periods(ref,4)
    def explain(values,base):
        skills=shapley(values)
        return dict(**skills,anchor_gap=values[0]-base,total=values[15]-base)
    years={y:explain({m:log(1+v[y]) for m,v in annual.items()},log(1+r))
           for y,r in benchmark.items()}
    factor=252/len(ref)
    rate=explain({m:log(v[-1]["nav"])*factor for m,v in streams.items()},log(ref[-1]["nav"])*factor)
    return dict(annual=years,rate=rate)


def plans(p,rounds,final):
    pl=Planner(p)
    years=[(2026,rounds[-1])] if final else [(r["year"],r) for r in rounds]
    span=pl.span(years[0][0],years[-1][0])
    switches={m:{} for m in range(16)}
    schedules={"front":{},"matched":{},"random":{},"6040":pl.passive("6040-100",span),
               "spy":pl.plan("hold",span),"cash":pl.passive("cash",span)}
    for year,r in years:
        single=pl.span(year,year)
        if r["train_end"]>=pl.dates[single[0]]:
            raise ValueError("future training")
        for m,plan in switches.items():
            plan.update(pl.manager(r["ai"]["rule"],single,m))
        for name in ("front","matched"):
            schedules[name].update(pl.passive(r[name],single))
        schedules["random"].update(pl.manager(r["random"]["rule"],single))
    schedules.update(ai=switches[15],anchor=switches[0])
    schedules["exposure"]={i:[sum(w)]+[0.]*(len(w)-1) for i,w in schedules["ai"].items()}
    return span,schedules,switches


def compare(annual,monthly,stats,key):
    a,b=annual["ai"],annual[key]
    years=sorted(a)
    ma,mb=monthly["ai"],monthly[key]
    if len(years)!=10 or len(ma)!=120 or ma.keys()!=mb.keys():
        raise ValueError("need ten complete years")
    gaps=[ma[d]-mb[d] for d in sorted(ma)]
    ci=interval(gaps)
    wins=sum(a[y]>b[y] for y in years)
    halves=[prod(1+a[y] for y in h)-prod(1+b[y] for y in h) for h in (years[:5],years[5:])]
    deltas={k:stats["ai"][k]-stats[key][k] for k in ("cagr","stress","delay","no_yield")}
    checks=dict(growth=deltas["cagr"]>0,years=wins>=GATE["min_win_years"],halves=min(halves)>0,
                confidence=ci["low"]>0,double_cost=deltas["stress"]>0,delay=deltas["delay"]>0,
                risk=feasible(stats["ai"]))
    return dict(wins=wins,halves=halves,monthly=ci,deltas=deltas,checks=checks,passed=all(checks.values()))


def run(p,rounds,final=False):
    span,plans_by_name,switches=plans(p,rounds,final)
    paths={k:engine.ledger(p,span,plans_by_name[k],detail=True) for k in ARMS}
    streams={m:engine.ledger(p,span,plan) for m,plan in switches.items() if m not in (0,15)}
    streams.update({0:paths["anchor"],15:paths["ai"]})
    stats={}
    for k,v in paths.items():
        s=engine.metrics(v,paths["front"])
        for tag,opts in (("stress",dict(bps=20)),("delay",dict(lag=1)),("no_yield",dict(cash_on=False))):
            s[tag]=engine.annual(engine.ledger(p,span,plans_by_name[k],**opts))
        stats[k]=s
    annual={k:periods(v,4) for k,v in paths.items()}
    monthly={k:periods(v,7) for k,v in paths.items()}
    checks={} if final else {k:compare(annual,monthly,stats,k) for k in BASES}
    result=dict(stats=stats,annual=annual,monthly=monthly,checks=checks,
                attribution=attribution(streams,paths["front"]),
                first=paths["ai"][0]["day"],last=paths["ai"][-1]["day"],
                passed=None if final else all(checks[k]["passed"] for k in GATE["comparisons"]))
    return result,paths
