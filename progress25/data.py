"""Sample by filing dates only. No conditional replacement when subsequent statements are missing."""
from pathlib import Path
from math import isfinite
from apprentice.design import pool, DOC, HOME, digest
from cognition import forecast, panel
from earning import accounts
from evaluation.design import bp

RUN=HOME.parent/"progress25"
PLAN=DOC/"v25-plan.json"
OUT=DOC/"v25-archive.json"
SOURCE="9fd59fc6879fd7eadb0e5446474d8ad205236409ebf94841c4c1e445532c3d1d"
RANGES=(("2013-01","2013-04"),("2014-05","2014-09"),("2015-10","2016-01"),
        ("2017-01","2017-04"),("2018-05","2018-09"))+tuple((f"{y}-01",f"{y+1}-01") for y in range(2020,2025))
SIZE=48


def need(ok,reason):
    if not ok:
        raise ValueError("V25 "+reason)


def parts(year):
    level=panel.level(year)
    if not level:
        return None
    ocf=year.get("ocf",year.get("continuing"))
    return [level[0],year["operating"],ocf,ocf-level[2]]


def bridge(before,after,assets):
    """Margin bridge at constant original cost plus cost change. Positive means expansion."""
    s,p,o,c=before
    t,q,u,d=after
    return [(s-p)*(1/s-1/t)*10000,((s-p)-(t-q))/t*10000,(u-o)*10000/assets,(c-d)*10000/assets]


def packet(row):
    return row["features"]


def targets(a,b,assets):
    s,p,o,c=a
    t,q,u,d=b
    return [(t/s-1)*10000,(q/t-p/s)*10000,((u-d)-(o-c))*10000/assets]


def build():
    annual,meta=accounts.load("annual")
    need(meta["sha"]==SOURCE,"SEC source changed")
    fit=pool()
    used={r["cik"] for r in fit}
    lookup=panel.future(annual)
    rows=[]
    for stage,(start,end) in enumerate(RANGES):
        cutoff=start+"-01"
        model=forecast.train(fit,cutoff)
        need(not model["last"] or model["last"]<cutoff,"unavailable labels")
        candidates=[f for f in annual if start<=f["filed"][:7]<end and f["cik"] not in used]
        n=0
        for f in sorted(candidates,key=lambda f:digest(["V25-issuer-one",stage,f["acc"]])):
            if f["cik"] in used:
                continue
            x=panel.features(f)
            if not x:
                continue
            before,prior=map(parts,f["years"][:2])
            assets=x["assets"]
            last=bridge(prior,before,assets)
            ft=dict(prior=bp(x["trend"]),base=bp(forecast.numeric(x,model)),industry=f["sic"][:2],
                    margin=round(x["level"][1]*10000),cash=round(before[2]*10000/assets),
                    spend=round(before[3]*10000/assets),turn=round(before[0]*10000/assets),
                    ocf_change=round(last[2]),capex_effect=round(last[3]))
            used.add(f["cik"])
            g=lookup.get(f["acc"])
            after=parts(g["years"][0]) if g else None
            rows.append(dict(stage=stage,slot=n,cik=f["cik"],acc=f["acc"],name=f["name"],filed=f["filed"],
                             assets=assets,before=before,prior=prior,features=ft,fit_n=model["n"],fit_last=model["last"],
                             target=g["acc"] if g else None,reported=g["filed"] if g else None,after=after,
                             actual=targets(before,after,assets) if after else None,
                             bridge=bridge(before,after,assets) if after else None))
            n+=1
            if n==SIZE:
                break
        need(n==SIZE,"insufficient issuers")
    check(rows)
    return rows


def check(rows):
    forbidden={r["cik"] for r in pool()}
    ids={x["cik"] for x in rows}
    need(len(rows)==len(ids)==len({x["acc"] for x in rows})==len(RANGES)*SIZE and not ids&forbidden,"issuer overlap")
    for i,x in enumerate(rows):
        s,j=divmod(i,SIZE)
        lo,hi=RANGES[s]
        need((x["stage"],x["slot"])==(s,j) and lo<=x["filed"][:7]<hi,"order or time")
        need(not x["fit_last"] or x["fit_last"]<lo+"-01","training cutoff")
        need(not x["reported"] or x["filed"]<x["reported"],"label date")
        need(set(packet(x))==set("prior base industry margin cash spend turn ocf_change capex_effect".split()),"blind fields")
        a,b,k=x["before"],x["after"],x["assets"]
        if b:
            need(x["target"] and x["reported"] and x["actual"]==targets(a,b,k) and
                 x["bridge"]==bridge(a,b,k) and all(map(isfinite,x["actual"])),"unreconciled outcome")
        else:
            need(x["actual"] is None and x["bridge"] is None,"unresolved")
