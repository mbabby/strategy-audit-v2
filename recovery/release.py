"""Exploratory counterfactual. Never imported by a registered account."""
from pathlib import Path
from statistics import fmean
from portfolio import engine
from frontier import data,policy
from factors.study import seal
from research_export import table
from . import paper,study,risk


def release(legacy,previous,x):
    # Remove only the trailing drawdown veto after the short trend turns.
    if x["above10"] and x["r5"]>0:
        return risk.review(legacy,previous,x,brake=False)
    return risk.review(legacy,previous,x)


def run():
    base=study.snapshot()
    panel,_,sha=data.load()
    design=paper.load(study.RUN/"protocol.json")
    if design["payload"]["input"]!=sha or base["protocol"]!=design["sha"]:
        raise ValueError("different price archive")
    chain=design["sha"]
    output=[]
    for sample,years in [("main",range(2016,2026)),("follow",[2026])]:
        targets={}
        last=None
        rows=[]
        for y in years:
            record=paper.load(study.RUN/(str(y)+".json"))
            r=record["payload"]
            if r["previous"]!=chain:
                raise ValueError("broken plan chain")
            chain=record["sha"]
            for x in r["rows"]:
                i=panel["dates"].index(x["day"])
                refresh=str(i) in r["targets"]["v16"]
                if refresh:
                    mix=policy.scale(r["targets"]["v16"][str(i)],1/x["v16"])
                level=release(x["v16"],x["v16"] if last is None else last,x)
                if refresh or level!=last:
                    targets[i]=policy.scale(mix,level)
                last=level
                rows.append(dict(day=x["day"],release=level))
        if chain!=base["samples"][sample]["chain"]:
            raise ValueError("changed schedule")
        span=policy.Planner(panel).span(years[0],years[-1])
        path=engine.ledger(panel,span,targets)
        stats=engine.metrics(path,path)
        events=study.event_scores(panel["close"][0][slice(*span)],{"release":path},rows)
        rebounds=[e["arms"]["release"]["bounce"] for e in events if "bounce" in e]
        output.append(dict(sample=sample,**{k:stats[k] for k in ("cagr","drawdown","total","tail","turnover")},
            stress=engine.annual(engine.ledger(panel,span,targets,bps=20)),
            delay=engine.annual(engine.ledger(panel,span,targets,lag=1)),
            mean_rebound=fmean(rebounds) if rebounds else None))
    key=seal(study.RUN/"release.json",dict(parent=base["signature"],stats=output,
        code=study.market.sha(Path(__file__).read_bytes())),False)
    table(study.RUN/"release.csv",output)
    print("post hoc",key)
