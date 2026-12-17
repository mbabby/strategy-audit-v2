"""Independent release check from CSVs. No model or project imports."""
from collections import defaultdict
from pathlib import Path
import csv,hashlib,json,math
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]/"docs"


def require(ok):
    if not ok:
        raise ValueError("V22 independent replay failed")


def rows(name):
    with (ROOT/("v22-"+name+".csv")).open() as f:
        yield from csv.DictReader(f)


def close(a,b):
    require(math.isclose(a,b,abs_tol=1e-11))


def replay():
    d=json.loads((ROOT/"v22-snapshot.json").read_bytes())["payload"]
    errors=defaultdict(list)
    hit=defaultdict(list)
    cover=defaultdict(list)
    brier=defaultdict(list)
    seen=set()
    labels={}
    den={"sales":.1,"margin":.03,"cash":.05}
    for x in rows("predictions"):
        arm,t,acc=x["arm"],x["metric"],x["acc"]
        k=arm,t,acc
        require(k not in seen and x["filed"][:4]==x["year"])
        seen.add(k)
        value=x["actual"],x["target"],x["reported"]
        require(labels.setdefault((acc,t),value)==value)
        if not x["actual"]:
            require(not x["target"] and not x["reported"])
            continue
        require(x["reported"]>x["filed"] and x["target"]!=acc)
        actual,point=float(x["actual"]),float(x["forecast"])
        errors[x["year"],arm,t].append(abs(actual-point))
        hit[arm,t].append((actual>0)==(point>0))
        if x["low"]:
            cover[arm,t].append(float(x["low"])<=actual<=float(x["high"]))
            brier[arm,t].append((float(x["probability"])-(actual>0))**2)
    require(len(seen)==5760 and len(labels)==720)
    totals=defaultdict(list)
    for x in rows("rounds"):
        for arm in d["results"]["arms"]:
            es=[errors[x["year"],arm,t] for t in den]
            require(all(len(v)==int(x["n"]) for v in es))
            value=mean(mean(v)/s for v,s in zip(es,den.values()))
            close(value,float(x[arm]))
            totals[arm].append(value)
    for arm,z in d["results"]["arms"].items():
        require(len(totals[arm])==10)
        close(mean(totals[arm]),z["year_loss"])
        for t,item in zip(den,z["metrics"]):
            close(mean(hit[arm,t]),item["hit"])
            close(mean(cover[arm,t]),item["coverage"])
            close(mean(brier[arm,t]),item["brier"])
            close(mean(v for (y,a,m),values in errors.items() if a==arm and m==t for v in values),item["mae"])
    for x in rows("tests"):
        a,b=x["pair"].split("_")
        deltas=[u-v for u,v in zip(totals[a],totals[b])]
        close(mean(deltas),float(x["delta"]))
        require(sum(v< -1e-12 for v in deltas)==int(x["wins"]))
    matched=[x for x in rows("guidance") if x["status"]=="resolved"]
    require(len(matched)==d["guidance"]["counts"]["resolved"])
    require(sum(.9*float(x["low"])<=float(x["actual"])<=1.1*float(x["high"]) for x in matched)==d["guidance"]["near"])
    print("Independent V22 replay OK",len(seen),"predictions",len(matched),"settlements")


if __name__=="__main__":
    replay()
