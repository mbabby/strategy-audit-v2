"""Standalone reconstruction of priced GPT choices, stress portfolios and MAE."""
import gzip
import hashlib
import json
from statistics import fmean
from pathlib import Path

DOC=Path(__file__).resolve().parents[1]/"docs"


def read(name,pin=None):
    raw=(DOC/name).read_bytes()
    z=json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)
    data=z["payload"]
    code=hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if z["sha"]!=code or pin and pin!=code:
        raise ValueError(name)
    return data


def same(a,b):
    if not abs(a-b)<1e-10:
        raise ValueError((a,b))


def main():
    report=read("v32-report.json","a4795e722293bb85c2386af3c683d88f746024ed7e731ed1350058da4379b82e")
    extra=read("v32-stress.json","b98538b72611eb409f75480992b206da8e8eddd8c8894b4b3bdcbab52cce65d9")
    design,votes,tape=[read("v32-"+f,p) for f,p in zip(
        ["design.json.gz","predictions.json","outcomes.json.gz"],report["inputs"])]
    panels={p["year"]:p for p in read("v31-panel.json.gz")["panels"]}
    for e in read("v31-rights.json.gz")+tape["changes"]:
        t=panels[e["year"]]["outcomes"][e["h"]]["rows"]
        if t[e["key"]]["state"]!="unknown":
            raise ValueError("duplicate exit")
        t[e["key"]]=e["value"]
    scores={}
    err=[]
    cost=.999/1.001
    for d in design["rounds"]:
        for i,x in enumerate(d["pool"]):
            key=x["cik"]
            if key in scores or key==1045810 or x["filed"]>=d["signal"]:
                raise ValueError("identity")
            v=votes["answers"][f'{d["year"]}-price-{i//16*16}']["reply"][f'p{i%16:02d}']
            scores[key]=v["investment"]
            realized=tape["actual"][str(key)]
            if realized is not None:
                err.append(abs(v["fcf"]/100-realized["path"][2]))
    same(fmean(err),report["cash"]["all"]["price"]["mae"])
    for h,t in report["returns"].items():
        original=[]
        trim=[]
        single=[]
        spy=[]
        for r in t["rounds"]:
            p=panels[r["year"]]["outcomes"][h]
            ref=p["spy"]*cost
            spy.append(ref-1)
            candidates=next(d for d in design["rounds"] if d["year"]==r["year"])["pool"]
            ordered=sorted(candidates,key=lambda x:(-scores[x["cik"]],x["cik"]))
            def pay(i):
                row=p["rows"][str(i)]
                if row["state"]=="unknown":
                    raise ValueError("unresolved candidate")
                return 1. if row["state"]=="cash" else row["gross"]*cost
            for cut in (False,True):
                ids=[]
                for small in (True,False):
                    ids+=[x["cik"] for x in ordered if (x["cap"]<10000)==small and
                          (not cut or pay(x["cik"])<max(2,int(h)))][:4]
                total=fmean(pay(i) for i in ids)-1-.0228*int(h)
                if cut:
                    trim.append(total-ref+1)
                else:
                    if ids!=r["arms"]["direct"]["ids"]:
                        raise ValueError("ballot mismatch")
                    same(total,r["arms"]["direct"]["hold"])
                    original.append(total)
                    single.extend((pay(i)-ref)/8 for i in ids)
        stats=t["stats"]["direct"]
        same(fmean(spy),t["spy"])
        same(fmean(original),stats["net"])
        same(fmean(original)-fmean(spy)-max(single)/len(original),stats["withoutBest"])
        same(fmean(trim),extra[h]["stats"]["direct"]["vsSpy"])
        print(h,f"GPT {fmean(original):.2%} SPY {fmean(spy):.2%} trimmed excess {fmean(trim):.2%}")
    print("V32 independent replay OK",len(scores),len(err))


if __name__=="__main__":
    main()
