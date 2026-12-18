"""Standalone V25 arithmetic check. Only Python's standard library and docs/."""
import json
from hashlib import sha256
from math import comb, isclose
from statistics import fmean
from pathlib import Path

DOC=Path(__file__).resolve().parents[1]/"docs"
PLAN="55e70f2a864fa7980ef28d9622baefeff667790570833024f54f2ba94aa5748c"
ARCHIVE="6c43bb3b0e0d0463488cb93ad8e1ce366d943791c61fc4c197545a5330ba5579"
SCALES=(1000,300,500)
FIELDS=("sales","margin","fcf")


def read(name,expected):
    if not __debug__:
        raise RuntimeError("Run without -O")
    p=json.loads((DOC/f"v25-{name}.json").read_bytes())
    digest=sha256(json.dumps(p["payload"],sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())
    assert digest.hexdigest()==p["sha"]==expected
    return p["payload"]


def close(a,b):
    assert isclose(a,b,abs_tol=1e-8,rel_tol=1e-11),(a,b)


def reconcile(x):
    if not x["after"]:
        assert x["actual"] is None and x["bridge"] is None
        return
    assert x["filed"]<x["reported"]
    s,p,o,k=x["before"]
    t,q,u,j=x["after"]
    a=x["assets"]
    actual=[(t-s)/s,q/t-p/s,(u-j-o+k)/a]
    for left,right in zip(actual,x["actual"]):
        close(left*10000,right)
    bridge=[(s-p)*(t-s)/(s*t),(s-p-t+q)/t,(u-o)/a,(k-j)/a]
    for left,right in zip(bridge,x["bridge"]):
        close(left*10000,right)


def inputs():
    rows=read("plan",PLAN)["rows"]
    old=json.loads((DOC/"v22-training.json").read_bytes())
    assert len(rows)==len({r["cik"] for r in rows})==480
    assert not {r["cik"] for r in rows}&{x["cik"] for x in old}
    for i,x in enumerate(rows):
        assert divmod(i,48)==(x["stage"],x["slot"])
        reconcile(x)
    return rows


def applies(f,name):
    a,b,c=f["prior"]
    return {"all":True,"profit":f["margin"]>=0,"loss":f["margin"]<0,"rapid":a>1000,
            "sales_down":a<0,"sales_up":a>0,"slump":a<0,"erosion":b<0,"expansion":b>0,
            "fcf_rise":c>0,"fcf_fall":c<0,"cash_rise":f["ocf_change"]>0,"cash_fall":f["ocf_change"]<0,
            "investment":f["spend"]>=500,"burn":f["cash"]<f["spend"],
            "release":f["capex_effect"]>0,"squeeze":f["capex_effect"]<0}[name]


def scores(x,policies):
    f=x["features"]
    out=[]
    for d in x["raw"]:
        vals=list(d)
        for rule in policies:
            if not applies(f,rule["when"]):
                continue
            j=FIELDS.index(rule["metric"])
            limit=SCALES[j]
            mul,shift={"half":(.5,0),"amplify":(1.5,0),"reverse":(-1,0),"zero":(0,0),
                       "up":(1,.25),"down":(1,-.25)}[rule["action"]]
            vals[j]=round(max(-limit,min(limit,vals[j]*mul+shift*limit)))
        out.append(fmean(abs(b+v-a)/s for b,v,a,s in zip(f["base"],vals,x["actual"],SCALES)))
    return out


def diff(rows,parent,child):
    return [[a-b for a,b in zip(scores(r,parent),scores(r,child))] for r in rows]


def mean(values):
    return fmean(fmean(row) for row in values)


def replay():
    rows=inputs()
    data=read("archive",ARCHIVE)
    assert data["plan"]==PLAN
    r=data["result"]
    replies=data["records"]
    assert len(replies)==126
    for i,x in enumerate(rows):
        task="dev" if i<240 else "exam"
        batch,slot=divmod(i%240,16)
        x["raw"]=[]
        for rep in range(3):
            z=replies[f"{task}-{batch}-{rep}"]["reply"][f"r{slot}"]
            x["raw"].append([s//10*z[k] for s,k in zip(SCALES,FIELDS)])
    parents={a+str(j):[] for a in "CDE" for j in (1,2,3)}
    test=[[x for x in rows if x["stage"]==k and x["actual"]] for k in range(5,10)]
    assert len(r["trace"])==36
    for i,t in enumerate(r["trace"]):
        path,k=t["path"],t["round"]
        assert (path,k)==(list(parents)[i%9],i//9+1)
        before=["","2015-10-01","2017-01-01","2018-05-01","2020-01-01"][k]
        dev=[x for x in rows if x["stage"]==k and x["actual"] and x["reported"]<before]
        a=[x for x in dev if x["slot"]<24]
        b=[x for x in dev if x["slot"]>=24]
        parent=parents[path]
        assert parent==t["parent"] and [len(a),len(b)]==t["n"]
        pair=replies[f"p{k}-{path}"]["reply"]
        assert [pair["first"],pair["second"]]==t["options"]
        valid={}
        for j,option in enumerate(t["options"]):
            if t["screen_scores"][j] is not None:
                valid[j]=mean(diff(a,parent,parent+[option]))
                close(valid[j],t["screen_scores"][j])
        chosen=max(valid,key=valid.get) if valid else None
        assert chosen==t["chosen"]
        candidate=parent+[t["options"][chosen]] if chosen is not None else parent
        assert candidate==t["child"]
        ok=True
        for key,group in (("screen",a),("confirm",b)):
            changes=diff(group,parent,candidate)
            signs=[fmean(z) for z in changes if abs(fmean(z))>1e-12]
            n,w=len(signs),sum(z>0 for z in signs)
            p=sum(comb(n,j) for j in range(n-w+1))/(2**n)
            close(mean(changes),t[key]["mean"])
            close(p,t[key]["p"])
            assert (n,w)==(t[key]["n"],t[key]["wins"])
            ok=ok and n>=5 and all(sum(v)>0 for v in zip(*changes))
            if key=="screen":
                ok=ok and mean(changes)>.005*mean([scores(x,parent) for x in a])
            else:
                ok=ok and p<=.05/36
        assert ok==t["accept"]
        if ok:
            parents[path]=candidate
        assert parents[path]==t["retained"]
        for name,policy in (("shadow",candidate),("accepted",parents[path])):
            v=fmean(mean(diff(g,[],policy)) for g in test)
            close(v,r[name][path][k-1])
    for path,g in r["shadow"].items():
        close((g[2]+g[3]-g[0]-g[1])/2,r["speed"][path])
    years=[]
    for batch,fold in zip(test,r["folds"]):
        assert len(batch)==fold["n"]
        result={"A":fmean(abs(a-b)/s for x in batch for a,b,s in zip(x["actual"],x["features"]["base"],SCALES)),
                "B":mean([scores(x,[]) for x in batch])}
        for key in "CDE":
            result[key]=fmean(mean([scores(x,rules) for x in batch]) for p,rules in parents.items() if p[0]==key)
        for key,value in result.items():
            close(value,fold["loss"][key])
        years.append(result)
    m={a:fmean(y[a] for y in years) for a in "ABCDE"}
    for key in m:
        close(m[key],r["loss"][key])
    assert r["n"]==sum(map(len,test))
    gates=dict(coverage=r["n"]>=204,years=sum(y["D"]+1e-12<y["C"] for y in years)>=4,
               errors=m["D"]<=.98*m["C"],direct=m["D"]<=.98*m["B"],placebo=m["D"]<m["E"],
               numeric=m["D"]<m["A"],all_paths=all(r["accepted"][p][-1]>0 for p in ("D1","D2","D3")),
               faster=all(r["speed"][p]>0 for p in ("D1","D2","D3")))
    assert gates==r["gates"] and all(gates.values())==r["passed"]
    print("V25 independent replay OK",r["n"],"resolved, 36 choices, 25 annual scores, 8 gates",m)
    return m


if __name__=="__main__":
    replay()
