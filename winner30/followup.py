"""Exploratory tests motivated by the readings. Never used in the main V30 ranking."""
from statistics import fmean
from collections import Counter
from random import Random
from decision27 import DOC,digest,lock,load,checksum
from value.portfolio import Scorer
from .archive import seal,read
from .evaluate import validate,need,T
from .inputs import price_data
from .settle import leg,rotate
from .policy import HORIZONS,RULES,SIZE

SOURCE=DOC/"v30-alternatives.json.gz"
REPORT=DOC/"v30-followup.json"


def draw(calendar,values,rng):
    sold=set()
    delta=0.
    miss=0
    for q,n in sorted(calendar.items()):
        options=sorted(set(values[q])-sold)
        take=rng.sample(options,min(n,len(options)))
        sold.update(take)
        miss+=n-len(take)
        delta+=sum(values[q][s] for s in take)
    return delta,miss


def build():
    ms,tape=validate()
    p,*_=price_data()
    scorer=Scorer(p)
    raw=[]
    for m,t in zip(ms,tape):
        i=m["i"]
        short={}
        for h in (3,6,12):
            names=sorted({m["pool"][j]["symbol"] for k in ("base","industry","innovation")
                          for j in m["chosen"][k]})
            short[str(h)]={s:leg(scorer,i,h,s) for s in names}
        alternatives={}
        for h,y in t["periods"].items():
            qs=sorted({z["quarter"] for r in y["exits"].values() for z in r.values() if z["executed"]})
            table={}
            for q in qs:
                options={}
                for s in sorted(y["exits"]):
                    hold=y["legs"][s]
                    z=rotate(p,i,int(h),s,q,hold)
                    if z["executed"]:
                        options[s]=z["net"]-hold["net"]
                table[str(q)]=options
            alternatives[h]=table
        raw.append(dict(short=short,alternatives=alternatives))
    return dict(tape=T,rows=raw)


def report(source):
    ms,tape=validate()
    rows=source["rows"]
    need(source["tape"]==T and len(ms)==len(rows),"supplement")
    short={}
    for h in (3,6,12):
        keys=("base","industry","innovation")
        changes={k:[] for k in keys}
        for m,z in zip(ms,rows):
            for k in keys:
                stocks=[z["short"][str(h)][m["pool"][j]["symbol"]] for j in m["chosen"][k]]
                changes[k].append({v:fmean(x[v] for x in stocks) for v in ("net","loss")})
        short[str(h)]={k:dict(delta=fmean(a["net"]-b["net"] for a,b in zip(changes[k],changes["base"])),
                     lower=fmean(a["loss"]-b["loss"] for a,b in zip(changes[k],changes["base"])),
                     wins=sum(a["net"]>b["net"]+1e-10 for a,b in zip(changes[k],changes["base"]))) for k in keys[1:]}
    result={}
    for h in HORIZONS:
        stats={}
        for k in RULES[1:]:
            schedules=[]
            actual=0
            for z,t in zip(rows,tape):
                if str(h) not in t["periods"]:
                    continue
                y=t["periods"][str(h)]
                options={int(q):v for q,v in z["alternatives"][str(h)].items()}
                calendar=Counter()
                for s,r in y["exits"].items():
                    if r[k]["executed"]:
                        q=r[k]["quarter"]
                        calendar[q]+=1
                        gain=r[k]["net"]-y["legs"][s]["net"]
                        need(gain==options[q][s],"counterfactual replay")
                        actual+=gain
                schedules.append((calendar,options))
            denom=SIZE*len(schedules)
            rng=Random(3031+h)
            deltas=[]
            missing=0
            for _ in range(1000):
                values,miss=zip(*(draw(c,v,rng) for c,v in schedules))
                deltas.append(sum(values)/denom)
                missing+=sum(miss)
            deltas.sort()
            stats[k]=dict(actual=actual/denom,random=fmean(deltas),low=deltas[24],high=deltas[974],
                          reached=sum(v>=actual/denom-1e-10 for v in deltas),unfilled=missing,
                          scheduled=sum(sum(c.values()) for c,v in schedules))
        result[str(h)]=stats
    return dict(sale=result,short=short,source=digest(source),code=checksum(DOC.parent/"winner30/followup.py"))


def run(task):
    if task=="export":
        seal(SOURCE,build())
    x=read(SOURCE)
    if task=="verify":
        need(x==build(),"supplemental raw")
    s=report(x)
    if task=="export":
        lock(REPORT,s)
    need(load(REPORT)["payload"]==s,"supplemental summary")
    print("V30 supplemental replay OK",digest(s))


if __name__=="__main__":
    run("export")
