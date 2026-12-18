"""Closed-world proposal space. No model code execution or access to validation outcomes."""
from math import comb
from statistics import fmean
from .data import GROUPS,need,digest

CLASSES="RMP"
ARMS="DEF"
PATHS=[a+str(i) for a in ARMS for i in (1,2,3)]
ALPHA=.05/len(PATHS)
FLOOR=50
EFFECTIVE=24
SHIFT=.15
CARDS={
"resources":"Extraction and fuels. Separate commodity price or volume cycles from depletion, high operating costs and impaired assets. Capex may be defensive.",
"machinery":"Materials, machinery and transport equipment. Distinguish inventory and utilization cycles from permanent customer or product loss. Check fixed-cost absorption.",
"electronics":"Electronic equipment and instruments. Distinguish order corrections from obsolescence. R&D spending alone does not prove product strength.",
"commerce":"Wholesale, retail and restaurants. Distinguish temporary demand and markdown cycles from store economics or distribution erosion. Compare cash generation.",
"services":"Business services including software. Distinguish growth investment from churn, pricing pressure and displacement. No retention data is provided.",
"health":"Chemicals, pharmaceuticals, health and technical services. Distinguish launch or research cycles from loss of exclusivity. The industry group is heterogeneous.",
"networks":"Communications and utilities. Distinguish regulated investment cycles and input costs from structural loss of pricing power. Watch capital intensity.",
"consumer":"Food, textiles, paper, refining and related production. Separate input-price and inventory cycles from durable product substitution. Check profit versus revenue."
}


def blind(x,arm):
    return {k:v for k,v in x["features"].items() if arm=="C" or not k.startswith("peer_")}


def learning(rows):
    return [x for x in rows if x["role"]=="learn" and x["label"]]


def brier(prob,actual):
    need(actual in CLASSES and len(prob)==3 and min(prob)>=0 and abs(sum(prob)-1)<1e-7,"probabilities")
    return sum((p-int(c==actual))**2 for p,c in zip(prob,CLASSES))


def flags(f):
    g,d=f["g"],f["d"]
    weak=g<f["peer_g"]-500
    lag=d<f["peer_d"]-200
    cash=f["ocf"]
    return dict(all=True,sales_fall=g<=-500,profit_drop=d<=-200,prior_profit=f["prior"]>0,
                prior_weak=f["prior"]<=500,prior_strong=f["prior"]>500,
                peer_pressure=f["peer_g"]<0 or f["peer_d"]<0,
                peer_resilient=f["peer_g"]>=0 and f["peer_d"]>=0,
                cash_positive=cash is not None and cash>0,cash_weak=cash is not None and cash<=500,
                investing=f["capex"] is not None and f["capex"]>=400,
                earnings_lag=lag,volume_lag=weak,both_lag=lag and weak,not_both=not (lag and weak),
                growth_squeeze=g>=0 and d<0,severe=g<=-1500 or d<=-600,
                r_and_d=f["rd"] is not None and f["rd"]>0)


def menu(rows):
    dev=[x for x in rows if x["role"]!="test"]
    visible=[flags(x["features"]) for x in dev]
    out={}
    seen=set()
    for cond in visible[0]:
        hit=[i for i,v in enumerate(visible) if v[cond]]
        n=sum(dev[i]["role"]=="confirm" for i in hit)
        if n<FLOOR:
            continue
        for c in CLASSES:
            key=digest([hit,c])
            if key not in seen:
                out[f"{cond}_{c}"]=dict(when=cond,target=c,n=n,fingerprint=key)
                seen.add(key)
    return out


def modify(x,p,rule):
    if rule is None or not flags(x["features"])[rule["when"]]:
        return p
    return [v*(1-SHIFT)+SHIFT*(c==rule["target"]) for v,c in zip(p,CLASSES)]


def improvements(rows,forecasts,rule):
    changes=[]
    for x in rows:
        p=forecasts[x["acc"]]["C"]["prob"]
        changes.append(brier(p,x["label"])-brier(modify(x,p,rule),x["label"]))
    return changes


def confirm(gains):
    n=sum(abs(x)>1e-12 for x in gains)
    wins=sum(x>1e-12 for x in gains)
    p=sum(comb(n,i) for i in range(wins,n+1))/2**n
    avg=fmean(gains)
    return dict(n=n,wins=wins,p=p,gain=avg,accept=n>=EFFECTIVE and p<=ALPHA and avg>=.005)


def baseline(rows):
    data=learning(rows)
    prior={c:(sum(x["label"]==c for x in data)+1)/(len(data)+3) for c in CLASSES}
    out={}
    for group in GROUPS:
        xs=[x for x in data if x["group"]==group]
        out[group]=[(sum(x["label"]==c for x in xs)+12*prior[c])/(len(xs)+12) for c in CLASSES]
    return out


def auc(items):
    pos=[v for v,t in items if t=="P"]
    neg=[v for v,t in items if t=="R"]
    return fmean((x>y)+.5*(x==y) for x in pos for y in neg) if pos and neg else None


def speed(curve):
    return fmean(curve[2:])-fmean(curve[:2])
