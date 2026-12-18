"""Exploratory, computed after unblinding. Never changes the registered score."""
from statistics import fmean
from .design import (DOC, LIMIT, YEARS, accounts, panel, batches, read, require)
from .score import ARMS, effects
from factors.study import seal
from recovery.paper import load

GAPS = DOC / "v23-gaps.json"


def diagnose(verify=False):
    annual, meta = accounts.load("annual")
    require(meta["sha"] == read(DOC/"v22-inputs.json")["sample"]["payload"]["source"], "annual data")
    lookup = panel.future(annual)
    gaps = {}
    for r, _, _ in batches():
        f = lookup.get(r["acc"])
        require(panel.resolve(r,f)["actual"] == r["actual"], "label mismatch")
        if r["actual"] is not None:
            continue
        if f is None:
            gaps[r["acc"]] = dict(reason=["no_next_filing"], target=None)
            continue
        x = f["years"][0]
        missing = [k for k, value in (
            ("sales",panel.model.first(x,"contracts","sales","revenue")),
            ("operating",x.get("operating")), ("cashflow",panel.cashflow(x))) if value is None]
        gaps[r["acc"]] = dict(reason=missing or ["invalid_level"], target=f["acc"])
    seal(GAPS, gaps, verify)


def bounds(rows):
    # Each contrast is piecewise linear in y, constant outside the prediction range.
    # Per metric it suffices to try every forecast as the common unknown outcome.
    buckets = {}
    for row in rows:
        for j, scale in enumerate(LIMIT):
            points = {k:row["arms"][k]["point"][j] for k in ARMS}
            outcomes = [row["actual"][j]] if row["actual"] is not None else set(points.values())
            values = [effects({k:abs(y-p)/scale for k,p in points.items()}) for y in outcomes]
            for k in values[0]:
                xs = [v[k] for v in values]
                buckets.setdefault(k,[]).append((min(xs),max(xs)))
    return {k:list(map(fmean,zip(*v))) for k,v in buckets.items()}


def diagnostics(rows):
    manifest = load(GAPS)
    require(manifest["sha"] == "61e435bc68857c4b90ccf4a71b15245c4a55c3b554ed3fb5689d00bf80a9527c", "gap archive")
    gaps = manifest["payload"]
    require(set(gaps) == {r["acc"] for r in rows if r["actual"] is None}, "gap ids")
    pool = {r["acc"]:r for r in read(DOC/"v22-training.json")}
    ready = [r for r in rows if r["actual"] is not None]
    sizes = {k:[fmean(abs(r["arms"][k]["point"][j]-r["arms"]["numeric"]["point"][j])
                      for r in ready) for j in range(3)] for k in ARMS[1:]}
    def loss(r, name):
        if name in ARMS:
            return r["arms"][name]["loss"]
        point = [0]*3 if name == "flat" else [v*10000 for v in pool[r["acc"]]["trend"]]
        return fmean(abs(y-p)/s for p,y,s in zip(point,r["actual"],LIMIT))
    def by_year(k, subset):
        return fmean(fmean(loss(r,k) for r in subset if r["year"] == y) for y in YEARS)
    extreme = max(ready,key=lambda r:abs(r["actual"][1]))
    rest = [r for r in ready if r != extreme]
    return dict(gaps=gaps, bounds=bounds(rows), sizes=sizes, extreme=extreme["acc"],
                naive={k:by_year(k,ready) for k in ("flat","trend")},
                without_extreme={k:by_year(k,rest) for k in ARMS})
