"""Independent V23 replay using just stdlib, published responses and V22 training data."""
import hashlib
import json
from pathlib import Path
from statistics import fmean

DOC = Path(__file__).resolve().parents[1] / "docs"


def read(name):
    return json.loads((DOC / (name+".json")).read_bytes())


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def replay():
    if not __debug__:
        raise RuntimeError("Run without -O to enforce assertions")
    spec = read("v23-design")
    assert digest(spec) == "d5631f9423d2846d027c6668dcfd825e51dfcd1cf301268a59aaf6b69dbe5a65"
    out = read("v23-responses")
    snap = read("v23-snapshot")
    assert digest(out["payload"]) == out["sha"] == snap["payload"]["hashes"]["outputs"]
    assert digest(snap["payload"]) == snap["sha"]
    pool = {x["acc"]:x for x in read("v22-training")}
    excluded = {pool[a]["cik"] for a in read("v22-inputs")["sample"]["payload"]["ids"]}
    replies = {(r["year"],r["model"][4:7]+"-"+r["method"]):r for r in out["payload"]}
    assert len(replies) == len(out["payload"]) == 40
    # Compute ridge in normal equations with independent Gauss-Jordan elimination.
    def clip(x,m=3):
        return min(m,max(-m,x))
    scales = [.10,.03,.05]
    def features(r):
        v = [clip(z/s) for k in ["trend","typical"] for z,s in zip(r[k],scales)]
        sales,margin,cash = r["level"]
        return v+[clip(margin/.15),clip(cash/r["assets"]/.1),clip(sales/r["assets"])]
    def fit(year):
        train = [x for x in pool.values() if x["reported"] and x["filed"]<x["reported"]<year+"-01-01"]
        if len(train)<40:
            return lambda r:[0]*3
        xs = [features(x) for x in train]
        ys = [[clip(v/s) for v,s in zip(x["actual"],scales)] for x in train]
        mu = list(map(fmean,zip(*xs)))
        z = [[1]+[a-b for a,b in zip(x,mu)] for x in xs]
        cols = list(zip(*(x+y for x,y in zip(z,ys))))
        mat = [[sum(a*b for a,b in zip(left,right))+(.15*len(z) if i==j and i else 0)
                for j,right in enumerate(cols)] for i,left in enumerate(cols[:10])]
        for j in range(10):
            mat[j] = [x/mat[j][j] for x in mat[j]]
            for i in range(10):
                if i != j:
                    mat[i] = [a-mat[i][j]*b for a,b in zip(mat[i],mat[j])]
        def base(r):
            x = [1]+[a-b for a,b in zip(features(r),mu)]
            return [round(clip(sum(row[10+j]*v for row,v in zip(mat,x)),2)*s*10000)
                    for j,s in enumerate(scales)]
        return base

    totals = []
    for y, group in sorted(spec["rounds"].items()):
        base = fit(y)
        candidates = sorted((r for r in pool.values() if str(r["year"])==y),
                            key=lambda r:digest([spec["seed"],r["acc"]]))
        ids = []
        for r in candidates:
            if r["cik"] not in excluded:
                ids.append(r["acc"])
                excluded.add(r["cik"])
                if len(ids)==10:
                    break
        assert ids == [r["acc"] for r in group["rows"]]
        loss = {}
        for k in ("numeric","6.3-direct","6.3-challenge","6.2-direct","6.2-challenge"):
            errors = []
            for i,a in enumerate(ids):
                r = pool[a]
                if r["actual"] is None:
                    continue
                p = base(r)
                if k!="numeric":
                    reply = replies[y,k]
                    assert reply["prompt"] == group["prompts"][reply["method"]]
                    row = reply["reply"]["rows"][i]
                    assert row["id"] == i+1
                    p = [v+row[t] for v,t in zip(p,["ds","dm","df"])]
                errors.extend(abs(b/10000-v)/s for b,v,s in zip(p,r["actual"],scales))
            loss[k] = fmean(errors)
            assert abs(loss[k]-snap["payload"]["rounds"][len(totals)]["losses"][k])<1e-10
        a,b,c,d = [loss[k] for k in ("6.3-direct","6.3-challenge","6.2-direct","6.2-challenge")]
        totals.append([(a+b-c-d)/2,(b+d-a-c)/2,b-a-d+c])
    for k,col in zip(("model","method","interaction"),zip(*totals)):
        assert abs(fmean(col)-snap["payload"]["tests"][k]["delta"])<1e-10
        print(k,round(fmean(col),7))
    print("50 annual losses independently verified")


if __name__ == "__main__":
    replay()
