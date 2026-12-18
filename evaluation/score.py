"""Equal-weight filing years. Negative paired loss differences favour the left arm."""
from collections import Counter
from statistics import fmean
from math import isfinite

from cognition.evaluate import paired
from .design import (DOC, LOCK, MODELS, METHODS, YEARS, N, RUN, LIMIT, FILES, SCHEMA,
                     batches, checksum, digest, read, require)
from .infer import jobs, validate

DESIGN = "d5631f9423d2846d027c6668dcfd825e51dfcd1cf301268a59aaf6b69dbe5a65"
ARMS = ["numeric"] + [m[4:7] + "-" + k for m in MODELS for k in METHODS]
PRIMARY = ARMS[2]
TARGETS = ["sales", "margin", "fcf"]


def load_outputs():
    return [read(RUN / ("-".join(key) + ".json")) for key, _ in jobs()]


def checked(outputs):
    lock = read(LOCK)
    require(digest(lock) == DESIGN and digest(SCHEMA) == lock["schema"], "protocol changed")
    require(all(checksum(DOC / f) == lock["files"][f] for f in FILES), "source changed")
    expected = list(jobs())
    require(len(outputs) == len(expected), "missing batches")
    index = {}
    for ((y, model, method), item), out in zip(expected, outputs):
        require((out["year"],out["model"],out["method"]) == (y,model,method), "batch identity")
        require(out["prompt"] == item["prompts"][method], "prompt provenance")
        validate(out["reply"], item["rows"])
        index[int(y), model[4:7]+"-"+method] = out["reply"]["rows"]
    return lock, index


def compare(base, point, actual):
    if actual is None:
        return dict(reason="unresolved", loss=None)
    require(len(actual) == 3 and all(isfinite(a) for a in actual), "bad outcomes")
    error = [abs(p-a) for p,a in zip(point,actual)]
    gain = [(abs(b-a)-e)/s for b,a,e,s in zip(base,actual,error,LIMIT)]
    tags = []
    for p,b,a,g in zip(point,base,actual,gain):
        if p == b:
            tags.append("unchanged")
        elif g > 1e-12:
            tags.append("helped")
        elif abs(g) <= 1e-12:
            tags.append("tie")
        elif (p-b)*(a-b) < 0:
            tags.append("wrong_way")
        else:
            tags.append("overshoot")
    return dict(error=error, loss=fmean(e/s for e,s in zip(error,LIMIT)), gain=gain,
                reasons=tags, reason=tags[gain.index(min(gain))] if min(gain)<-1e-12 else "no_harm")


def cases(outputs):
    lock, index = checked(outputs)
    records = []
    for r, inputs, fit in batches():
        year, i = r["year"], inputs["id"]-1
        group = lock["rounds"][str(year)]
        card = group["rows"][i]
        require(card["acc"] == r["acc"] and group["last"] == fit["last"]
                and group["train"] == fit["n"], "cohort mismatch")
        require((r["actual"] is None and r["reported"] is None) or
                (r["actual"] is not None and r["reported"] > r["filed"]), "settlement date")
        actual = None if r["actual"] is None else [a*10000 for a in r["actual"]]
        base = inputs["baseline"]
        arms = {}
        for k in ARMS:
            detail = {}
            point = base
            if k != "numeric":
                row = index[year,k][i]
                point = [b + row[j] for b,j in zip(base,("ds","dm","df"))]
                detail = dict(driver=row["driver"], **{t:card[t][row[t]-1] for t in ("pos","neg")})
            arms[k] = dict(**detail, point=point, **compare(base,point,actual))
        records.append(dict(acc=r["acc"], name=card["name"], cik=r["cik"], industry=card["sic"],
                            year=year, filed=r["filed"], reported=r["reported"], actual=actual, arms=arms))
    require(len(records) == len({r["cik"] for r in records}) == N*len(YEARS), "duplicate")
    return records


def effects(x):
    b, d, c, d2, c2 = (x[k] for k in ARMS)
    return dict(model=((c-c2)+(d-d2))/2, method=((c-d)+(c2-d2))/2,
                interaction=(c-d)-(c2-d2), method63=c-d, method62=c2-d2,
                model_direct=d-d2, model_challenge=c-c2, **{k:x[k]-b for k in ARMS[1:]})


def summarize(rows):
    rounds = []
    for year in YEARS:
        ready = [r for r in rows if r["year"] == year and r["actual"] is not None]
        require(ready, "empty year")
        losses = {k:fmean(r["arms"][k]["loss"] for r in ready) for k in ARMS}
        mae = {k:[fmean(r["arms"][k]["error"][j] for r in ready) for j in range(3)] for k in ARMS}
        rounds.append(dict(year=year, n=len(ready), losses=losses, mae=mae, effects=effects(losses)))
    tests = {}
    for k in rounds[0]["effects"]:
        values = [r["effects"][k] for r in rounds]
        leave = [fmean(values[:i]+values[i+1:]) for i in range(len(values))]
        tests[k] = dict(**paired(values), without_first=leave[0], loo=[min(leave),max(leave)])
    scores = {}
    for k in ARMS:
        mae = [fmean(r["mae"][k][j] for r in rounds) for j in range(3)]
        scores[k] = dict(loss=fmean(r["losses"][k] for r in rounds), mae=mae)
    n = sum(r["n"] for r in rounds)
    t = tests[PRIMARY]
    gates = dict(coverage=n>=.95*len(rows), wins=t["wins"]>=7, interval=t["high"]<0,
                 targets=all(a<b for a,b in zip(scores[PRIMARY]["mae"],scores["numeric"]["mae"])))
    errors = {}
    for k in ARMS[1:]:
        errors[k] = {}
        for j, target in enumerate(TARGETS):
            points = [r["arms"][k] for r in rows if r["actual"] is not None]
            errors[k][target] = dict(Counter(p["reasons"][j] for p in points))
    return dict(primary=PRIMARY, n=n, rounds=rounds, tests=tests, scores=scores, gates=gates,
                passed=all(gates.values()), errors=errors)
