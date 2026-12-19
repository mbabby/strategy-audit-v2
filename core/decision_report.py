"""V27 offline audit and explicitly secondary counterfactuals."""
from collections import Counter
from itertools import combinations,product
from statistics import fmean,stdev
import json

import missing27,decision_offsets
from decision27 import (MODEL,PLAN,OUT,CAPITAL,COSTS,DOC,load,digest,inputs,jobs,need,switch)
from decision_score import validate,score,raw,trap

TAPE=DOC/"v27-tape.json"
OFFSETS=DOC/"v27-offsets.json"
PINS={OFFSETS:"6795a4936dfb8e380629d3b748e1d3f7a1bd52ab04135420fec499378903f2bb",
      TAPE:"3e021f26b67d6b81a044a421638bba672f351f88465349803a41a7dd4c16c3d1",
      PLAN:"7fdee2aa66244508bd9cf72285c8e6dc1e9c5d34f557632813df925150794267",
      OUT:"1ff338f491a8aae5ec6ccb93bdd6cb4848021344af3f1c5c6d7a88a61aa411dd"}


def diagnostic(ms,replies,tape,z):
    choices=[]
    cases=[]
    for r,(m,q) in enumerate(zip(ms,tape),1):
        differences=[]
        taken=0
        for u,(i,j) in enumerate(m["pairs"],1):
            a,b=[m["pool"][v] for v in (i,j)]
            x,y=[q[v["symbol"]] for v in (a,b)]
            votes=[replies[f"r{r:02}-{u}-{k}"] for k in (0,1)]
            approved=switch(*votes)
            taken+=approved
            spy=q["SPY"]["net"]
            cases.append(dict(start=m["entry"],X=a,Y=b,reviews=votes,approved=approved,
                        old=x["net"],new=y["net"],removed=trap(x,spy),added=trap(y,spy)))
            differences.append((y["net"]-x["net"])/20)
        choices.append([sum(c) for c in combinations(differences,taken)])
    # Conditional randomization, preserving the exact number of approvals in each year.
    random=[fmean(c) for c in product(*choices)]
    observed=z["pairs"]["CA"]["zero_research"]
    stats={}
    for k in "ABC":
        xs=[r["arms"][k]["net"] for r in z["rounds"]]
        vs=[r["arms"][k]["before"] for r in z["rounds"]]
        cash=CAPITAL
        for v in vs:
            cash=cash*(1+v)-COSTS[k]
        stats[k]=dict(cagr=(cash/CAPITAL)**.1-1,annual_dispersion=stdev(xs),
                      wins_spy=sum(a>b["spy"] for a,b in zip(xs,z["rounds"])))
    out=dict(random_count=len(random),random_mean=fmean(random),observed=observed,
             at_least=sum(v>=observed-1e-12 for v in random),stats=stats,
             spy=fmean(r["spy"] for r in z["rounds"]),
             accepted=sum(t["approved"] for t in cases),
             vetoed_winners=sum(not t["approved"] and t["new"]>t["old"] for t in cases),
             same_sic=sum(t["X"]["sic"][:2]==t["Y"]["sic"][:2] for t in cases))
    return out,cases


def dashboard(private=False):
    for path,pin in PINS.items():
        need(load(path)["sha"]==pin,"changed release")
    t=load(TAPE)["payload"]
    need(t["reviews"]==PINS[OUT],"wrong answers")
    ms,replies=validate()
    tape=t["settlements"]
    offsets=load(OFFSETS)["payload"]
    if private:
        need(offsets==decision_offsets.build(),"month test")
        months,evidence=inputs()
        need(ms==months and raw()==tape,"reconstruction")
        need({k:digest([MODEL,k,p,s]) for k,p,s in jobs(ms,evidence)}==load(PLAN)["payload"]["pins"],"prompt")
    z=score(tape)
    history=missing27.reconcile(*missing27.files())
    extra,cases=diagnostic(ms,replies,tape,z)
    records=load(OUT)["payload"]["records"]
    tokens={k:sum(v["usage"][k] for v in records.values())
            for k in ("input_tokens","cached_input_tokens","output_tokens")}
    return dict(**z,offsets=decision_offsets.summary(offsets),extra=extra,cases=cases,history=history,cost=COSTS,capital=CAPITAL,
                missing=Counter(x["kind"] for x in history),events=Counter(x["status"] for x in history),
                model=MODEL,calls=len(records),tokens=tokens,rebuilt=private)


def command(args):
    d=dashboard(args.task=="verify")
    if args.task=="inspect":
        data=[x for x in d["history"] if x["cik"]==args.cik]
        if not data:
            raise SystemExit("指定 --cik 未在 116 家名单中")
    elif args.task=="round":
        r=d["rounds"][args.round-1]
        data=dict(**r,cases=[x for x in d["cases"] if x["start"]==r["entry"]])
    elif args.task=="export":
        data=d
    else:
        data={k:v for k,v in d.items() if k not in ("history","cases","rounds","pairs")}
        data["comparisons"]={k:{f:v for f,v in x.items() if f!="changes"} for k,x in d["pairs"].items()}
    print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
