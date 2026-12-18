"""Independent arithmetic and cohort reconstruction. No application imports."""
import hashlib
import json
from pathlib import Path
from statistics import fmean

DOC = Path(__file__).resolve().parents[1] / "docs"
PLAN = "f19041e664b8f419360153841b7005eb13a3011a5ac17f97e19e6d266c2814bb"
ARCHIVE = "092da073302b8b9375500f0758f201a10e3dbd43c0d24aa565648704bde18a3d"


def read(name):
    return json.loads((DOC / (name+".json")).read_bytes())


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def verify_plan():
    if not __debug__:
        raise RuntimeError("Run without -O")
    p = read("v24-plan")
    assert digest(p["payload"]) == p["sha"] == PLAN
    for name,h in p["payload"]["data"].items():
        assert hashlib.sha256((DOC/name).read_bytes()).hexdigest()==h
    years = p["payload"]["years"]
    pool = {x["acc"]:x for x in read("v22-training")}
    spec = read("v23-design")["rounds"]
    seen = set(read("v22-inputs")["sample"]["payload"]["ids"])
    seen.update(x["acc"] for g in spec.values() for x in g["rows"])
    withheld = {x["cik"] for x in pool.values()} - {pool[a]["cik"] for a in seen}
    assert len(withheld)==99
    # Compute ridge in normal equations with independent Gauss-Jordan elimination.
    def clip(x,m=3):
        return min(m,max(-m,x))
    scales = [.10,.03,.05]
    def features(r):
        v = [clip(z/s) for k in ["trend","typical"] for z,s in zip(r[k],scales)]
        sales,margin,cash = r["level"]
        return v+[clip(margin/.15),clip(cash/r["assets"]/.1),clip(sales/r["assets"])]
    def fit(year):
        train = [x for x in pool.values() if x["cik"] not in withheld and x["reported"] and x["filed"]<x["reported"]<year+"-01-01"]
        assert digest([r["acc"] for r in train]) == years[year]["training"]
        assert len(train)==years[year]["n"]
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

    used = set()
    for y in ["2014","2015","2016","2017","2018","2023","2020","2021","2022"]:
        base = fit(y)
        if y<"2020":
            ids = [x["acc"] for x in spec[y]["rows"]]
        else:
            rows = [x for x in pool.values() if str(x["year"])==y and x["cik"] in withheld-used]
            order = sorted({x["cik"] for x in rows},
                           key=lambda c:hashlib.sha256(f"feasibility:{y}:{c}".encode()).digest())[:10]
            ids = [min((x["filed"],x["acc"]) for x in rows if x["cik"]==c)[1] for c in order]
            used.update(order)
        assert ids==[x["acc"] for x in years[y]["cases"]]
        for row in years[y]["cases"]:
            fact = pool[row["acc"]]
            assert row["filed"]==fact["filed"] and row["cik"]==fact["cik"]
            assert base(fact)==row["base"]["baseline"]
    assert len(used)==40
    return years


def replay():
    years = verify_plan()
    data = read("v24-archive")
    assert digest(data["payload"])==data["sha"]==ARCHIVE
    result,records = (data["payload"][k] for k in ("result","records"))
    facts = {r["acc"]:r for r in read("v22-training")}
    def score(y,key=None,before=None):
        rows = records[key]["reply"]["rows"] if key else [dict(id=i+1,ds=0,dm=0,df=0) for i in range(10)]
        assert len(rows)==10
        errors = []
        for i,r in enumerate(rows):
            x = years[str(y)]["cases"][i]
            f = facts[x["acc"]]
            assert r["id"]==i+1
            if not f["reported"] or (before and f["reported"]>=before):
                continue
            assert f["reported"]>f["filed"]
            errors.append([abs(b+r[k]-a*10000) for b,k,a in
                           zip(x["base"]["baseline"],("ds","dm","df"),f["actual"])])
        mae = list(map(fmean,zip(*errors)))
        return fmean(e/s for e,s in zip(mae,(1000,300,500))),mae,len(errors)

    parent = dict(C=[],D=[],E=[])
    trace = result["trace"]
    assert len(trace)==9
    for i,t in enumerate(trace):
        y,a = 2016+i//3,"CDE"[i%3]
        assert (t["year"],t["arm"],t["parent"])==(y,a,parent[a])
        losses = {}
        for j in range(3):
            key = f"dev-{y}-{a}-{j}"
            if key not in records:
                assert j and t["loss"][j] is None
                continue
            v,_,n = score(y,key,str(y+2)+"-01-01")
            assert n==t["n"] and abs(v-t["loss"][j])<1e-10
            losses[j]=v
        best = min(losses,key=losses.get)
        assert best==t["selected"]
        if best:
            options = records[f"proposal-{y}-{a}"]["reply"]
            parent[a].append(options[("first","second")[best-1]]["instruction"])
        assert t["next"]==parent[a]
    assert result["policies"]==parent
    scores = {a:[] for a in "ABCDE"}
    metrics = {a:[] for a in scores}
    count = 0
    for i,y in enumerate(range(2020,2024)):
        fold = result["folds"][i]
        count += score(y)[2]
        for a in scores:
            rep = []
            for j in (1,2,3):
                key = None if a=="A" else f"test-{y}-{a}-{j}"
                v,mae,n = score(y,key)
                if key:
                    rules = parent.get(a,[])
                    assert records[key]["binding"]==digest(["gpt-6.3-astra",key,rules,years[str(y)]["blind"]])
                assert n==fold["n"] and abs(v-fold["repeats"][a][j-1])<1e-10
                rep.append(v)
                metrics[a].append(mae)
            assert abs(fmean(rep)-fold["loss"][a])<1e-10
            scores[a].append(fmean(rep))
    means = {a:fmean(s) for a,s in scores.items()}
    for a,v in means.items():
        assert abs(v-result["loss"][a])<1e-10
        assert all(abs(fmean(x)-z)<1e-8 for x,z in zip(zip(*metrics[a]),result["mae"][a]))
    wins = sum(d+1e-12<c for d,c in zip(scores["D"],scores["C"]))
    a,b,c,d,e = (means[k] for k in "ABCDE")
    targets = all(fmean(x)<=1.05*fmean(z) for x,z in zip(zip(*metrics["D"]),zip(*metrics["B"])))
    assert result["gates"]==dict(coverage=count>=38,search=d<=.97*c,direct=d<=.97*b,
                                  placebo=d<e,financial=d<a,years=wins>=3,targets=targets)
    assert count==result["n"] and wins==result["wins"] and abs(d-c-result["delta"])<1e-10
    assert all(result["gates"].values())==result["stat_pass"]
    print("Independent replay OK · 9 selections · 20 annual losses · 7 gates",means)
    return means


if __name__=="__main__":
    replay()
