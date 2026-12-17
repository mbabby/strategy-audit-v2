"""Retrospective check of apparent margin versus subsequent relative return.
Never imported by signal generation or training.
"""
from collections import defaultdict
from statistics import fmean,median
from . import engine,portfolio


def bucket(margin):
    if margin<0:
        return "premium"
    if margin<engine.FLOOR:
        return "near"
    return "discount"


def check(p,scorer):
    net=(1-portfolio.FEE)/(1+portfolio.FEE)
    rows=[]
    for h in (1,3,12,36):
        groups=defaultdict(list)
        for i,m in enumerate(p["months"][:120]):
            start=m["entry"]
            end=p["months"][i+h]["entry"]
            index,status=scorer.gross("SPY",start,end)
            if status!="traded":
                raise ValueError("SPY gap")
            for s,x in m["stocks"].items():
                if not x["quality"]:
                    continue
                outcome,kind=scorer.gross(s,start,end)
                gross=p["cash"][end]/p["cash"][start] if outcome is None else outcome*net
                groups[bucket(x["margin"])].append(dict(ticker=s,issuer=x["cik"],day=start,kind=kind,
                    margin=x["margin"],gain=gross-1,gap=gross-index*net))
        for name in ("premium","near","discount"):
            g=groups[name]
            worst=min(g,key=lambda v:v["gain"])
            by_issuer=defaultdict(list)
            for trade in g:
                by_issuer[trade["issuer"]].append(trade["gap"])
            means=[fmean(values) for values in by_issuer.values()]
            omit=[(sum(means)-v)/(len(means)-1) for v in means] if len(means)>1 else [None]
            rows.append(dict(h=h,bucket=name,n=len(g),issuers=len(set(x["issuer"] for x in g)),
                months=len(set(x["day"] for x in g)),net=fmean(x["gain"] for x in g),
                equal_issuer_gap=fmean(means),positive_issuers=sum(v>0 for v in means),
                omit_low=min(omit),omit_high=max(omit),
                gap=fmean(x["gap"] for x in g),median_gap=median(x["gap"] for x in g),
                win=sum(x["gap"]>0 for x in g)/len(g),loss=sum(x["gain"]<0 for x in g),
                severe=sum(x["gain"]<=-.3 for x in g),
                unresolved=sum(x["kind"]=="unresolved" for x in g),
                missing=sum(x["kind"]=="unfilled" for x in g),worst=worst["ticker"],
                entry=worst["day"],margin=worst["margin"],worst_gain=worst["gain"]))
    return rows
