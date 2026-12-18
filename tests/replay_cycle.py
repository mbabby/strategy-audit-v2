"""Independent standard-library V26 reconstruction. No application imports or model calls."""
import json
from math import comb,isclose
from statistics import fmean
from hashlib import sha256
from datetime import date
from pathlib import Path

DOC=Path(__file__).resolve().parents[1]/"docs"
SAMPLE="ac544e6111aaa08389e982541b6dcff92202c7cc2104007083e24f8584ca75e5"
PLAN="3e0a08d57b49938c4f7a9ecdbfbeeb3404e0f3c33974fbd02d30db061528816d"
ARCHIVE="96d8e3f4fbea1548b5255dcc7fa181cf6f1132f3df93f2baedd34d94280616d6"


def read(file,expected):
    if not __debug__:
        raise RuntimeError("Do not use -O")
    x=json.loads((DOC/file).read_bytes())
    assert sha256(json.dumps(x["payload"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()==x["sha"]==expected
    return x["payload"]


def verify_row(x):
    before=x["before"]
    def difference(z):
        return [round((v-b)*10000/before[0]) for v,b in zip(z,before)]
    f=x["features"]
    assert difference(x["now"])==[f["g"],f["d"]]
    assert f["g"]<=-500 or f["d"]<=-200
    assert x["peers"]>=8
    votes=[]
    for i,t in enumerate(x["follow"]):
        if t["reason"]:
            assert not x["outcomes"][i]
            continue
        assert x["filed"]<t["filed"]<str(int(x["filed"][:4])+4)
        assert abs((date.fromisoformat(t["end"])-date.fromisoformat(x["end"])).days-(i+2)*365)<=38
        g,p=difference(t["values"])
        assert t["n"]>=5 and x["outcomes"][i]==[g,p,t["median"]]
        votes.append("R" if g>=-1000 and p>=-200 else
                     "P" if p<=min(-300,t["median"]-200) else "M")
    actual=None if len(votes)<2 else votes[0] if votes[0]==votes[1] else "M"
    assert x["label"]==actual


def sample():
    rows=read("v26-sample.json",SAMPLE)["rows"]
    older={x["cik"] for x in json.loads((DOC/"v22-training.json").read_bytes())}
    older.update(x["cik"] for x in json.loads((DOC/"v25-plan.json").read_bytes())["payload"]["rows"])
    assert len({r["cik"] for r in rows}-older)==len(rows)==880
    for x in rows:
        verify_row(x)
    return rows


def match(f,rule):
    if not rule:
        return False
    g,d,c=f["g"],f["d"],f["ocf"]
    both=g+500<f["peer_g"] and d+200<f["peer_d"]
    return {"all":True,"sales_fall":g<=-500,"profit_drop":d<=-200,"prior_profit":f["prior"]>0,
            "prior_weak":f["prior"]<=500,"prior_strong":f["prior"]>500,
            "peer_pressure":min(f["peer_g"],f["peer_d"])<0,"peer_resilient":min(f["peer_g"],f["peer_d"])>=0,
            "cash_positive":c is not None and c>0,"cash_weak":c is not None and c<=500,
            "investing":f["capex"] is not None and f["capex"]>=400,"earnings_lag":d+200<f["peer_d"],
            "volume_lag":g+500<f["peer_g"],"both_lag":both,"not_both":not both,
            "growth_squeeze":g>=0 and d<0,"severe":g<=-1500 or d<=-600,"r_and_d":(f["rd"] or 0)>0}[rule[:-2]]


def loss(p,y):
    return sum((v-int(c==y))**2 for c,v in zip("RMP",p))


def adjust(x,rule):
    p=x["C"]
    return [.85*v+.15*(c==rule[-1]) for v,c in zip(p,"RMP")] if match(x["features"],rule) else p


def close(v,w):
    assert isclose(v,w,abs_tol=1e-10),(v,w)


def replay():
    rows=sample()
    plan=read("v26-plan.json",PLAN)
    data=read("v26-archive.json",ARCHIVE)
    assert plan["sample"]==SAMPLE and data["plan"]==PLAN and len(data["records"])==92
    policy,result,records=data["policy"],data["result"],data["records"]
    for x in rows:
        test=x["role"]=="test"
        n=25 if test else 20
        i=x["slot"]
        for arm in ("BC" if test else "C"):
            key="-".join(["exam" if test else "discovery",x["group"],str(i//n*n),arm])
            reply=records[key]["reply"][f"r{i%n}"]
            w=[reply[k] for k in "RMP"]
            assert min(w)>0
            x[arm]=[v/sum(w) for v in w]
    learn,confirm,test=([x for x in rows if x["role"]==role and x["label"]] for role in ("learn","confirm","test"))
    groups=sorted({x["group"] for x in test})
    assert len(groups)==8
    def gains(group,rule):
        return [loss(x["C"],x["label"])-loss(adjust(x,rule),x["label"]) for x in group]
    paths=plan["paths"]
    accepted={}
    for path in paths:
        seen=set()
        trials=[]
        for k in range(1,5):
            pair=records[f"g{k}-{path}"]["reply"]
            names=[pair[s]["rule"] for s in ("first","second")]
            for name in names:
                assert name not in seen
                seen.add(name)
                assert sum(match(x["features"],name) for x in rows if x["role"]=="confirm")>=50
            scores=[fmean(gains(learn,n)) for n in names]
            j=int(scores[1]>scores[0])
            rule=names[j]
            trials.append((scores[j],rule))
            trial=next(t for t in policy["trace"] if t["path"]==path and t["round"]==k)
            assert trial["rule"]==rule
            for a,b in zip(trial["scores"],scores):
                close(a,b)
            delta=fmean(fmean(gains([x for x in test if x["group"]==g],rule)) for g in groups)
            close(delta,result["curves"][path][k-1])
        best,code=max(trials,key=lambda t:t[0])
        assert code==policy["finalists"][path]
        v=gains(confirm,code)
        n=sum(abs(g)>1e-12 for g in v)
        w=sum(g>1e-12 for g in v)
        p=sum(comb(n,i) for i in range(n-w+1))/2**n
        close(p,policy["checks"][code]["p"])
        ok=best>0 and n>=24 and p<=.05/9 and fmean(v)>=.005
        accepted[path]=code if ok else None
    assert accepted==policy["accepted"]
    scores={}
    ranking={a:[] for a in "ABCDEF"}
    for g in groups:
        local=[x for x in learn if x["group"]==g]
        base=[(sum(x["label"]==c for x in local)+12*(sum(x["label"]==c for x in learn)+1)/(len(learn)+3))
              /(len(local)+12) for c in "RMP"]
        losses={a:[] for a in ranking}
        for x in test:
            if x["group"]!=g:
                continue
            p={"A":base,"B":x["B"],"C":x["C"]}
            for a in "DEF":
                p[a]=list(map(fmean,zip(*(adjust(x,accepted[a+str(j)]) for j in (1,2,3)))))
            for a,z in p.items():
                losses[a].append(loss(z,x["label"]))
                ranking[a].append((x["label"],z[2]/(z[0]+z[2])))
        scores[g]={a:fmean(v) for a,v in losses.items()}
        for a,w in scores[g].items():
            close(w,result["sectors"][g][a])
    for a,z in ranking.items():
        close(fmean(s[a] for s in scores.values()),result["loss"][a])
        auc=fmean(float(p>q)+.5*float(p==q) for c,p in z for d,q in z if c=="P" and d=="R")
        close(auc,result["auc"][a])
    print("V26 replay OK, 880 issuers,",len(test),"test outcomes, 36 selections, 9 confirmations, 48 sector scores and 6 AUCs")
    return result["loss"]


if __name__=="__main__":
    replay()
