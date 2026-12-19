"""Outcomes are assembled only after the decision digest is frozen."""
from datetime import date
from collections import defaultdict
from statistics import fmean
from decision_score import load_protocol,trap
from value import engine,portfolio
from rank28.extension import construct
from decision27 import connect,load,DOC
from .rules import need,HORIZONS,BUDGET,PROTOCOL


def label(f,rows,cutoff):
    hits=[r for r in rows if r["cik"]==f["cik"] and
          350<=(date.fromisoformat(r["end"])-date.fromisoformat(f["end"])).days<=380]
    if len(hits)!=1 or hits[0]["filed"]<=cutoff:
        return None
    r=hits[0]
    a,b=[engine.cashflow(x["years"][0]) for x in (f,r)]
    if a is None or a<=0 or b is None:
        return None
    return dict(acc=r["acc"],filed=r["filed"],end=r["end"],change=b/a-1,event=b<=a*.9)


def tape(plan,answers,annual,p=None):
    if p is None:
        with connect() as db:
            p=construct(db,annual)
    p["rights"]=load_protocol()["events"]
    scorer=portfolio.Scorer(p)
    by_id={r["acc"]:r for r in annual}
    history=defaultdict(list)
    for r in annual:
        history[r["cik"]].append(r)
    actual={a:label(by_id[a],history[c["cik"]],answers[a]["E"][0]) for a,c in plan["cases"].items()}
    def leg(i,h,s):
        v=scorer.settle(i,h,[(i,s,1.)])
        return {k:v[k] for k in ("net","delay","loss","stress","unresolved","missing")}
    periods={}
    for h in HORIZONS:
        rows=[]
        for i,m in enumerate(plan["months"]):
            if i+h>=len(p["months"]):
                break
            need(m["entry"]==p["months"][i]["entry"],"entry")
            rows.append(dict(exit=p["months"][i+h]["entry"],spy=leg(i,h,"SPY"),
                             legs=[leg(i,h,x["symbol"]) for x in m["pool"]]))
        periods[str(h)]=rows
    return dict(actual=actual,periods=periods)


def measure(t,ids,k,h):
    legs=[t["legs"][j] for j in ids]
    fee=BUDGET[k]*h/12/PROTOCOL["capital"]
    bad=[trap(x,t["spy"]["net"]) for x in legs]
    return dict(**{v:fmean(x[v] for x in legs)-fee for v in ("net","stress","delay","loss")},
                traps=bad.count(True),unknown=bad.count(None))


def check(tape):
    prev=load(DOC/"v28-outcomes.json")
    need(prev["sha"]=="426b9bd2a1d37db5805cd1c13257aede0e8e4b8a4edcf3ec3868c6b8209e8fda","V28 archive")
    for now,old in zip(tape["periods"]["12"],prev["payload"]["rows"]):
        need(len(now["legs"])==len(old["legs"]),"rows")
        for a,b in zip(now["legs"]+[now["spy"]],old["legs"]+[old["spy"]]):
            need(all(a[k]==b[k] for k in a),"settlement")
