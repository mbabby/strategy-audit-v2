"""Independent standard-library reconstruction of V29 selection and net returns."""
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import fmean
from collections import defaultdict

DOC=Path(__file__).resolve().parents[1]/"docs"
PINS={
    "plan": "2a5aaf2869f21daf9674211daba1c868b76b99a81eb5360e6809a879bce38f10",
    "reviews": "fa724d4da9a35e1d0f0e75c88b8692f833fc5ac517d5b4965f78cbfeab83a0d0",
    "tape": "da73a1425665c5802df948b894d6340d42a3498b65840d6bfde23606a95864a0",
    "report": "3a884a01404a86a38fa7cb988d10fd5e05a310e5e8b55e3a8247700667fdea9c"
}

def read(name):
    rec=json.loads((DOC/("v29-"+name+".json")).read_bytes())
    raw=json.dumps(rec["payload"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    assert hashlib.sha256(raw).hexdigest()==rec["sha"]==PINS[name]
    return rec["payload"]


def risk(x):
    a,b,*more=x["history"]
    return round(.4*(1-min(1.5,a/b))+.2*(1-min(1.5,a/(more[0] if more else b)))+
                 .25*(1-min(1,x["roc"]/.25))+.15*(1-min(1,x["equity"]/.6)),8)


def votes(plan,replies):
    out=defaultdict(dict)
    for p,r in zip(plan["pins"],replies["records"]):
        assert p["binding"]==r["binding"]
        for k,a in p["ids"].items():
            assert plan["cases"][a]["filed"]<p["cutoff"]
            out[a][p["arm"]]=p["cutoff"],r["votes"][k]
    assert set(out)==set(plan["cases"])
    return out


def apply(i,m,cases,by):
    pool=m["pool"]
    pairs=[]
    for j in sorted(range(20),key=lambda k:-risk(pool[k])):
        x=pool[j]
        if x["vol"] is None or len(x["ids"])<2:
            continue
        eligible=[(y["sic"][:2]!=x["sic"][:2],k) for k,y in enumerate(pool) if k>=20
                  and y["sector"]==x["sector"] and y["vol"] is not None and abs(y["vol"]-x["vol"])<=.1
                  and len(y["ids"])>=2 and risk(x)-risk(y)>=.05 and not any(k==v for _,v in pairs)]
        if eligible:
            pairs.append([j,min(eligible)[1]])
        if len(pairs)==8:
            break
    assert pairs==m["pairs"]
    adjustments={k:{} for k in "BCDEFGH"}
    for j in sum(pairs,[]):
        x=pool[j]
        a=x["acc"]
        if a not in by or by[a]["E"][0]>m["signal"]:
            continue
        t=cases[a]["delta"]
        adjustments["C"][j]=.1 if t>=1 else -.1 if t<=-1 else 0
        d=by[a].get("D")
        if d and d[0]<=m["signal"] and d[1]["grounded"]:
            adjustments["D"][j]=-.1
        v=by[a]["E"][1]
        e=max(-.10,min(.10,(35-v["p"])/500)) if v["grounded"] else 0
        adjustments["E"][j]=e
        rates=x["implied"]
        for r,g in zip([.08,.10,.12],rates):
            if g is not None:
                q=(1+g)/(1+r)
                assert abs(sum(q**n for n in range(1,6))+q**5*1.02/(r-.02)-x["multiple"])<1e-6
        def gap(growth):
            if None in rates:
                return 0
            return .1 if growth>max(rates) else -.1 if growth<min(rates) else 0
        adjustments["H"][j]=gap(x["growth"])
        adjustments["F"][j]=e+(gap(v["growth"]/100) if v["grounded"] else 0)
    order=sorted(adjustments["E"])
    target=order[:]
    Random(2911+i).shuffle(target)
    adjustments["G"]={k:adjustments["E"][j] for k,j in zip(order,target)}
    held={"A":list(range(20))}
    for arm,adj in adjustments.items():
        priority=[(round(n*.03+adj.get(j,0)-adj.get(k,0),9),n,j,k) for n,(j,k) in enumerate(pairs)]
        held[arm]=held["A"].copy()
        for _,_,j,k in sorted(priority)[:4]:
            held[arm][j]=k
    return held


def replay():
    if not __debug__:
        raise ValueError("run without -O")
    p,r,t,s=map(read,["plan","reviews","tape","report"])
    by=votes(p,r)
    fees=dict(A=21600,B=22800,C=22800,D=24000,E=24000,F=24000,G=24000,H=22800)
    trades=[apply(i,m,p["cases"],by) for i,m in enumerate(p["months"])]
    assert trades==[x["held"] for x in s["annual"]]
    for h,steps in t["periods"].items():
        data=defaultdict(list)
        for i,row in enumerate(steps):
            for k,idx in trades[i].items():
                net=fmean(row["legs"][j]["net"] for j in idx)-fees[k]*int(h)/12000000
                data[k].append(net)
                if h=="12":
                    assert abs(net-s["annual"][i]["stats"][k]["net"])<1e-12
        for k,d in data.items():
            assert abs(fmean(d)-s["periods"][h]["all"]["arms"][k]["net"])<1e-12
        print(h,len(steps),"F-B",fmean(data["F"])-fmean(data["B"]))
    print("V29 independent replay OK",len(by),"filings",len(trades),"starts")


def diagnostics():
    """Post hoc sensitivity checks, separate from the locked portfolio experiment."""
    p,r,t,s=map(read,["plan","reviews","tape","report"])
    by=votes(p,r)
    errors=[]
    for a,x in p["cases"].items():
        outcome=t["actual"][a]
        if not x["outside"] or not outcome:
            continue
        day,v=by[a]["E"]
        b=sum(x["fcf_ratio"]>=z for z in [.75,1.,1.25,1.75])
        sample=[row for row in t["background"]["counts"] if row[0]<day and row[1]==b]
        base=(7+sum(row[3] for row in sample))/(20+sum(row[2] for row in sample))
        y=outcome["event"]
        q=v["p"]/100 if v["grounded"] else base
        errors.append(((q-y)**2,(base-y)**2,(.35-y)**2))
    test=s["skill"]["reserved"]
    assert len(errors)==test["issuers"]==test["n"]
    assert abs(fmean(a for a,b,c in errors)-test["gpt"]["brier"])<1e-10
    rng=Random(2905)
    for j in (1,2):
        d=[row[0]-row[j] for row in errors]
        vals=sorted(fmean(rng.choices(d,k=len(d))) for _ in range(5000))
        print("GPT minus",["","mechanical","constant 35%"][j],"Brier",fmean(d),vals[124],vals[4874])
    d=[x["stats"]["F"]["net"]-x["stats"]["B"]["net"] for x in s["annual"][131:]]
    print("Later period excluding worst start",fmean(sorted(d)[1:]))
    print("Later period excluding worst two",fmean(sorted(d)[2:]))


if __name__=="__main__":
    replay()
    diagnostics()
