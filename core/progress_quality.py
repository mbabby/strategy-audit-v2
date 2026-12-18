"""Separate, post-reveal quality report. Never updates the V25 plan or predictions."""
from statistics import median,fmean
from earning import accounts
from progress25.data import DOC, PLAN, SOURCE, need, digest
from progress25.study import load,lock

REPORT=DOC/"v25-quality.json"


def conflicts(years):
    flags={}
    for i,y in enumerate(years):
        selected={k:y[k] for k in ("contracts","sales","revenue") if k in y}
        if len(set(selected.values()))>1:
            flags[str(i)]=selected
    return flags


def require_clear(years):
    need(not conflicts(years),"conflicting revenue definitions; reconcile before use")


def scan(rows):
    annual,meta=accounts.load("annual")
    need(meta["sha"]==SOURCE,"changed source")
    by={f["acc"]:f for f in annual}
    flags={}
    for x in rows:
        years=by[x["acc"]]["years"]+[by[x["target"]]["years"][0] if x["target"] else {}]
        bad=conflicts(years)
        if bad:
            flags[x["acc"]]=bad
    return flags


def sensitivity(rows,cases,flags):
    stages={x["acc"]:x["stage"] for x in rows if x["stage"]>=5 and x["actual"]}
    need(len(cases)==len(stages) and {x["acc"] for x in cases}==set(stages),"quality population")
    def score(exclude):
        selected=[c for c in cases if c["acc"] not in exclude]
        means={k:fmean(fmean(c["loss"][k] for c in selected if stages[c["acc"]]==s)
                      for s in range(5,10)) for k in "AB"}
        return dict(n=len(selected),**means)
    top=max(cases,key=lambda c:c["loss"]["A"])
    key=top["acc"]
    return dict(max_case=key,original=score(set()),drop_max=score({key}),clear=score(set(flags)),
                median={k:median(c["loss"][k] for c in cases) for k in "AB"})


def review(bundle,rebuild=False):
    rows,_,data=bundle
    records=data["result"]["cases"]
    flags=scan(rows) if rebuild else load(REPORT)["payload"]["flags"]
    dev={x["acc"] for x in rows if x["stage"]<5}
    result=dict(plan=data["plan"],flags=flags,dev_conflicts=len(dev&flags.keys()),
                test_conflicts=len(flags.keys()-dev),**sensitivity(rows,records,flags))
    if rebuild:
        lock(REPORT,result)
    else:
        need(digest(result)==load(REPORT)["sha"],"changed diagnostic")
    return result
