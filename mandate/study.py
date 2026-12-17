"""Monthly walk-forward admission experiment. No network or model calls on replay."""
from pathlib import Path
from random import Random
from math import prod, isclose
from statistics import fmean
from factors.data import digest
from factors.study import seal
from frontier import data, policy, evaluate
from foundation.catalog import lock
from foundation.ingest import market, read
from portfolio import engine
from portfolio.report import periods
from research_export import table
from . import decision as model

RUN=market.BASE/"runs/mandate"
PUBLIC=Path(__file__).resolve().parents[1]/"docs/v16-snapshot.json"
YEARS=range(2016,2026)
DRAWS=199
SEED=16001


def signature():
    paths=[Path(m.__file__) for m in (model,engine,policy,data,evaluate)]
    return {str(p.parent.name+"/"+p.name):market.sha(p.read_bytes()) for p in paths}


def protocol(sha):
    return dict(inputs=sha,code=signature(),study=market.sha(Path(__file__).read_bytes()),
                arms=model.ARMS,years=list(YEARS),gate=evaluate.GATE,primary=["passive","always"],
                criterion="both contrasts must pass, plus within-year timing p <= .05",
                check="2026 rolling extension, separate capital",seed=SEED,draws=DRAWS,
                window=model.WINDOW,neighbors=model.K,cap=model.SLICE,fee=model.FEE)


def lock_choices(pl,years,chain,verify):
    plans={k:{} for k in model.ARMS}
    records=[]
    for y in years:
        key,base=model.reference(pl,y)
        batch=[]
        for i in pl.dates_for(pl.span(y,y)):
            d=pl.dates[i]
            info,w=model.decide(pl,i,base)
            if info["learn_end"]>info["cutoff"] or info["cutoff"]>=d:
                raise ValueError("lookahead")
            for k in model.ARMS:
                plans[k][i]=w[k]
            batch.append(dict(date=d,template=key,**info))
        if len(batch)!=12:
            raise ValueError("missing decision")
        chain=seal(RUN/f"{y}.json",dict(previous=chain,records=batch,
                   targets={k:[v[i] for i in pl.dates_for(pl.span(y,y))] for k,v in plans.items()}),verify)
        records.extend(batch)
        print(y,"sealed",chain,flush=True)
    return records,plans,chain


def placebo(p,span,plans,records,actual):
    # Ex post timing placebo. Same number of activations per calendar year.
    rng=Random(SEED)
    indices=sorted(plans["ai"])
    groups=[]
    for y in YEARS:
        slots=[i for i,r in zip(indices,records) if r["date"][:4]==str(y)]
        n=sum(r["active"] for r in records if r["date"][:4]==str(y))
        groups.append((slots,n))
    scores=[]
    for _ in range(DRAWS):
        selected={i for slots,n in groups for i in rng.sample(slots,n)}
        w={i:plans["always" if i in selected else "passive"][i] for i in indices}
        scores.append(engine.annual(engine.ledger(p,span,w)))
    scores.sort()
    return dict(median=scores[len(scores)//2],low=scores[4],high=scores[-5],
                p=(1+sum(v>=actual-1e-12 for v in scores))/(DRAWS+1),n=DRAWS)


def score(pl,years,chain,verify,scope):
    records,plans,chain=lock_choices(pl,years,chain,verify)
    span=pl.span(years[0],years[-1])
    paths={k:engine.ledger(pl.p,span,v,detail=True) for k,v in plans.items()}
    stats={}
    annual={k:periods(rows,4) for k,rows in paths.items()}
    monthly={k:periods(rows,7) for k,rows in paths.items()}
    for k,v in paths.items():
        m=engine.metrics(v,paths["passive"])
        for name,opt in (("stress",dict(bps=20)),("delay",dict(lag=1)),("no_yield",dict(cash_on=False))):
            m[name]=engine.annual(engine.ledger(pl.p,span,plans[k],**opt))
        stats[k]=m
    checks={}
    timing=None
    passed=None
    if scope=="main":
        checks={k:evaluate.compare(annual,monthly,stats,k) for k in model.ARMS if k!="ai"}
        timing=placebo(pl.p,span,plans,records,stats["ai"]["cagr"])
        passed=all(checks[k]["passed"] for k in ("passive","always")) and timing["p"]<=.05
    table(RUN/(scope+"-daily.csv"),[dict(arm=k,**r) for k,l in paths.items() for r in l])
    return dict(chain=chain,first=paths["ai"][0]["day"],last=paths["ai"][-1]["day"],
                stats=stats,annual=annual,monthly=monthly,checks=checks,timing=timing,
                ledger=digest(paths),passed=passed,records=records)


def export(result):
    for unit in ("annual","monthly"):
        table(RUN/(unit+".csv"),[dict(sample=s,period=d,**{k:m[d] for k,m in v[unit].items()})
              for s,v in result["samples"].items() for d in v[unit]["ai"]])
    table(RUN/"metrics.csv",[dict(sample=s,arm=k,**m) for s,v in result["samples"].items()
                             for k,m in v["stats"].items()])
    table(RUN/"decisions.csv",[dict(sample=s,**{k:v for k,v in r.items() if k!="flags"},**r["flags"])
          for s,v in result["samples"].items() for r in v["records"]])


def run(verify=False):
    with lock():
        p,_,sha=data.load()
        pl=policy.Planner(p)
        chain=seal(RUN/"protocol.json",protocol(sha),verify)
        main=score(pl,YEARS,chain,verify,"main")
        follow=score(pl,[2026],main["chain"],verify,"follow")
        result=dict(samples=dict(main=main,follow=follow),protocol=chain)
        key=seal(RUN/"result.json",result,verify)
        export(result)
        print("verified" if verify else "reported",key,"pass",main["passed"])


def snapshot(public=False):
    local=RUN/"result.json"
    path=PUBLIC if public or not local.exists() else local
    item=read(path)
    if digest(item["payload"])!=item["sha"]:
        raise ValueError("snapshot mismatch")
    return dict(signature=item["sha"],published=path==PUBLIC,**item["payload"])


def audit():
    v=snapshot(True)
    for name,s in v["samples"].items():
        if len(s["records"])!=(120 if name=="main" else 12):
            raise ValueError("decision count")
        for r in s["records"]:
            if not (r["learn_end"]<=r["cutoff"]<r["date"] and r["active"]==all(r["flags"].values())):
                raise ValueError("decision mismatch")
        for k,m in s["stats"].items():
            for y,v0 in s["annual"][k].items():
                val=prod(1+r for d,r in s["monthly"][k].items() if d[:4]==y)
                if not isclose(val,1+v0,abs_tol=1e-11):
                    raise ValueError("annual mismatch")
            nav=prod(1+x for x in s["annual"][k].values())
            if not (isclose(nav,1+m["total"]) and isclose(nav**(252/m["days"]),1+m["cagr"])):
                raise ValueError("cumulative mismatch")
    print("verified aggregates",v["signature"])
