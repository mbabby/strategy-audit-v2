"""Only disclosed development errors enter memory. Exam repeats share one issuer weight."""
from statistics import fmean, pstdev
from collections import Counter
from evaluation.score import compare
from .design import pool, TEST, LIMIT, REPEATS, require

GROUPS="ABCDE"


def point(case, row):
    base = case["base"]["baseline"]
    return [x+row[k] for x,k in zip(base,("ds","dm","df"))] if row else base


def actual(r):
    require((r["actual"] is None and r["reported"] is None) or
            (r["actual"] is not None and r["reported"]>r["filed"]),"invalid label")
    return [x*10000 for x in r["actual"]] if r["actual"] is not None else None


def grade(year, plan, answers, before, index):
    require(year<2020 and before<="2020-01-01","exam cannot enter memory")
    loss, history = [], []
    for case,row in zip(plan["cases"],answers):
        r = index[case["acc"]]
        if not r["reported"] or r["reported"]>=before:
            continue
        x = case["base"]
        pred = point(case,row)
        item = compare(x["baseline"],pred,actual(r))
        history.append(dict(year=year,reported=r["reported"],id=row["id"],prior=x["prior"],
                            baseline=x["baseline"],revision=[row[k] for k in ("ds","dm","df")],
                            premise=row["driver"],outcome=item["reasons"]))
        loss.append(item["loss"])
    require(len(loss)>=2,"insufficient mature observations")
    return fmean(loss),history


def gates(m,n,wins,d,b):
    return dict(coverage=n>=38, search=m["D"]<=.97*m["C"], direct=m["D"]<=.97*m["B"],
                placebo=m["D"]<m["E"], financial=m["D"]<m["A"], years=wins>=3,
                targets=all(x<=1.05*y for x,y in zip(d,b)))


def aggregate(plans, replies):
    expected = {f"test-{y}-{a}-{j}" for y in TEST for a in GROUPS[1:] for j in range(1,REPEATS+1)}
    require(set(replies)==expected,"incomplete exam")
    idx = {r["acc"]:r for r in pool()}
    folds, detail = [], []
    for year in TEST:
        records = []
        for i,case in enumerate(plans[str(year)]["cases"]):
            r = idx[case["acc"]]
            target = actual(r)
            points, errors = {}, {}
            for a in GROUPS:
                points[a] = [point(case,None if a=="A" else replies[f"test-{year}-{a}-{j}"][i])
                             for j in range(1,REPEATS+1)]
                if target is not None:
                    errors[a] = [[abs(x-y) for x,y in zip(p,target)] for p in points[a]]
            if target is not None:
                records.append(errors)
            detail.append(dict(year=year,acc=case["acc"],name=case["name"],reported=r["reported"],
                               actual=target,points=points))
        require(records,"empty year")
        mae, reps = {}, {}
        for a in GROUPS:
            mae[a] = [fmean(rep[h] for e in records for rep in e[a]) for h in range(3)]
            reps[a] = [fmean(x/s for e in records for x,s in zip(e[a][j],LIMIT)) for j in range(REPEATS)]
        folds.append(dict(year=year,n=len(records),mae=mae,repeats=reps,
                          loss={a:fmean(reps[a]) for a in GROUPS}))
    m = {a:fmean(f["loss"][a] for f in folds) for a in GROUPS}
    metrics = {a:[fmean(f["mae"][a][j] for f in folds) for j in range(3)] for a in GROUPS}
    repeat = {a:[fmean(f["repeats"][a][j] for f in folds) for j in range(REPEATS)] for a in GROUPS}
    diff = [f["loss"]["D"]-f["loss"]["C"] for f in folds]
    n = sum(f["n"] for f in folds)
    wins = sum(x < -1e-12 for x in diff)
    tests = gates(m,n,wins,metrics["D"],metrics["B"])
    # For missing targets each contrast is piecewise linear and constant beyond the forecasts.
    limits = []
    for row in detail:
        for j,s in enumerate(LIMIT):
            values = {a:[p[j] for p in row["points"][a]] for a in "CD"}
            ys = [row["actual"][j]] if row["actual"] else values["C"]+values["D"]
            losses = [fmean(abs(x-y) for x in values["D"])/s -
                      fmean(abs(x-y) for x in values["C"])/s for y in ys]
            limits.append((min(losses),max(losses)))
    return dict(n=n,loss=m,mae=metrics,folds=folds,repeats=repeat,sd={a:pstdev(repeat[a]) for a in GROUPS},
                delta=fmean(diff),wins=wins,gates=tests,stat_pass=all(tests.values()),
                leave_year_out=[fmean(diff[:i]+diff[i+1:]) for i in range(len(diff))],
                missing_bounds=list(map(fmean,zip(*limits))),cases=detail)
