"""Signal-only calculations. No outcome, delisting or text lookups."""
from bisect import bisect_left,bisect_right
from datetime import date
from math import log
from statistics import fmean
from value.engine import cashflow

BLOCKS=dict(base=["gross_assets","op_assets","yield_fcf","momentum"],
            tech=["innovation","conversion"],capital=["roiic","roic","productive"],
            compound=["positive","floor","growth"])
INPUTS=sum(BLOCKS.values(),[])+["reinvest","rd"]
SCREENS=["base","tech","capital","compound","full"]


def days(d,b):
    return (date.fromisoformat(d)-date.fromisoformat(b)).days


def factors(history,signal):
    fs=sorted((f for f in history if f["end"]<f["filed"]<signal),key=lambda f:f["end"])[-3:]
    if len(fs)!=3 or days(signal,fs[-1]["end"])>500 or len({f["cik"] for f in fs})!=1:
        return
    if any(not 345<=days(y["end"],x["end"])<=385 for x,y in zip(fs,fs[1:])):
        return
    f=fs[-1]
    if 60<=int(f["sic"][:2])<=67:
        return
    years=[r["years"][0] for r in fs]
    a,b,c=years
    if any(x.get("assets",0)<=0 or "operating" not in x for x in years):
        return
    k=next((k for k in ("contracts","sales","revenue") if all(.01<x.get(k,0)/x["assets"]<20 for x in years)),None)
    if not k:
        # Revenue recognition transition. Require all three comparable columns
        # from a single already public filing. Never splice different tags.
        cols=f["years"]
        k=next((t for t in ("contracts","sales","revenue") if len(cols)==3 and
                all(.01<u.get(t,0)/v["assets"]<20 for u,v in zip(reversed(cols),years))),None)
        if not k:
            return
        a,b,c=[{**v,k:u[k]} for u,v in zip(reversed(cols),years)]
    rd=a.get("rd",0)+b.get("rd",0)
    valid=min(a.get("rd",0),b.get("rd",0))>0 and rd>.002*(a[k]+b[k])
    gross="gross" in a and "gross" in c
    def invested(x):
        if 0<=x.get("cash",-1)<x["assets"] and x.get("current",-1)>=0:
            z=x["assets"]-x["current"]-x["cash"]
            if z>.1*x["assets"]:
                return z
    start,end=invested(a),invested(c)
    reinvest=roiic=productive=None
    delta=.75*(c["operating"]-a["operating"])
    if start and end:
        reinvest=end/start-1
        if reinvest>.05:
            roiic=delta/(end-start)
            productive=delta/start
    flows=[cashflow(x) for x in years]
    positive=fmean(v>0 for v in flows) if None not in flows else None
    return dict(cik=f["cik"],acc=f["acc"],filed=f["filed"],prior=[x["acc"] for x in fs[:2]],
                group=f["sic"][:2],assets=c["assets"],op_assets=c["operating"]/c["assets"],
                gross_assets=c["gross"]/c["assets"] if gross else None,fcf=flows[-1],
                innovation=(c["gross"]-a["gross"])/rd if valid and gross else None,
                conversion=(c[k]-a[k])/rd if valid else None,
                rd=c["rd"]/c[k] if c.get("rd",-1)>=0 else None,
                reinvest=reinvest,roiic=roiic,productive=productive,
                roic=.75*c["operating"]/end if end else None,
                positive=positive,floor=min(x["operating"]/x["assets"] for x in years),
                growth=(c[k]/a[k])**.5-1)


def ranks(vals):
    s=sorted(v for v in vals if v is not None)
    return [.5 if v is None or len(s)<2 else
            (bisect_left(s,v)+bisect_right(s,v)-1)/(2*(len(s)-1)) for v in vals]


def score(pool):
    for name,keys in BLOCKS.items():
        for x,vs in zip(pool,zip(*(ranks([x[k] for x in pool]) for k in keys))):
            x[name]=fmean(vs)
    for x in pool:
        x["full"]=fmean(x[k] for k in BLOCKS)
        for name in SCREENS[1:-1]:
            x[name]=(x["base"]+x[name])/2


def matched(winners,losers,used,financial=False):
    def distance(a,b):
        key="assets" if financial else "cap"
        d=abs(log(a[key]/b[key]))
        if a["group"]!=b["group"] or d>log(3):
            return
        if not financial:
            gap=abs(a["momentum"]-b["momentum"])
            if gap>.5:
                return
            d+=gap
        if (a["rd"] is None)!=(b["rd"] is None):
            return
        return d+abs((a["rd"] or 0)-(b["rd"] or 0))
    edges=[]
    for a in winners:
        for b in losers:
            d=distance(a,b)
            if d is not None and a["cik"]!=b["cik"]:
                edges.append((d,a["cik"],b["cik"]))
    result=[]
    for _,a,b in sorted(edges):
        if a not in used and b not in used:
            result.append([a,b])
            used.update((a,b))
    return result


def blind(x):
    return {k:round(max(-10,min(10,x[k])),4) if x.get(k) is not None else None for k in INPUTS}


def choose(pairs,letters):
    if len(letters)!=len(pairs) or set(letters)-set("AB"):
        raise ValueError("invalid response")
    return [pair[int(v=="B")] for pair,v in zip(pairs,letters)]
