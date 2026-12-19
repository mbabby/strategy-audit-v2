"""Fixed ex-ante selection and quarterly exit rules. No realized labels."""
from datetime import date
from statistics import median,fmean
from math import isfinite
from rank28.policy import percentiles
from value.engine import cashflow

HORIZONS={36:3,60:5}
RULES=("hold","double","trail","joint")
SCREENS={"momentum":["momentum"],"base":["base"],"industry":["base","industry"],
         "innovation":["base","innovation"],"full":["base","industry","innovation"]}
SIZE=20
PROTOCOL=dict(hurdles={"36":3,"60":5},screens=SCREENS,allocation=SIZE,first=0,step=3,
    primary="36m full hold versus frozen B; joint versus full hold",
    controls=["SPY","universe","momentum","base","industry","innovation","matched"],
    exits=list(RULES),annual_cny=22800,capital=1000000,one_way=.001,seed=3007,
    cautious="no promotion below 5 disjoint cohorts or with unresolved exits",
    early="prior 252 trading day change at most 25 percent",null_samples=200)


def need(ok,why):
    if not ok:
        raise ValueError("V30 "+why)


def latest(rows,day):
    out={}
    for f in rows:
        if f["end"]<f["filed"]<day and (date.fromisoformat(day)-date.fromisoformat(f["end"])).days<=500:
            if f["end"]>out.get(f["cik"],{}).get("end",""):
                out[f["cik"]]=f
    return out


def financial(f):
    a,b=f["years"][:2]
    k=next((key for key in ("contracts","sales","revenue") if min(a.get(key,0),b.get(key,0))>0),None)
    assets=a.get("assets",0)
    growth=margin=research=rd_change=investment=None
    if k and assets>0 and .01<a[k]/assets<15:
        growth=a[k]/b[k]-1
        if all("operating" in r and abs(r["operating"])<=r[k] for r in (a,b)):
            margin=a["operating"]/a[k]-b["operating"]/b[k]
        if 0<=a.get("rd",-1)<=a[k]:
            research=a["rd"]/a[k]
            if 0<=b.get("rd",-1)<=b[k]:
                rd_change=research-b["rd"]/b[k]
        tag=next((t for t in ("capex","productive") if a.get(t,-1)>=0 and b.get(t,-1)>=0),None)
        if tag:
            investment=(a[tag]-b[tag])/assets
    flow=cashflow(a)
    return dict(growth=growth,margin=margin,research=research,rd_change=rd_change,investment=investment,
                quality=a["operating"]/assets if assets>0 and "operating" in a else None,
                conversion=flow/assets if assets>0 and flow is not None else None)


def peers(x,rows):
    group=[r for r in rows if r["cik"]!=x["cik"] and x["sic"][:2]==r["sic"][:2]]
    def agg(k):
        v=[r[k] for r in group if r[k] is not None]
        return median(v) if len(v)>=4 else None
    return dict(sales=agg("growth"),industry_mom=agg("momentum"),capex=agg("investment"),n=len(group))


def attach(rows):
    for r in rows:
        r.update(peers(r,rows))
    return rows


def score(rows):
    need(len(rows)>=SIZE and len({r["cik"] for r in rows})==len(rows),"pool")
    def average(keys):
        return [fmean(v) for v in zip(*(percentiles([r[k] for r in rows]) for k in keys))]
    factors=dict(base=average(("growth","margin","quality","conversion","momentum")),
                 momentum=average(("momentum",)),
                 industry=average(("sales","industry_mom","capex")),
                 innovation=average(("research","rd_change","adoption","technology")))
    # The base keeps five votes and each overlay adds one.
    return {arm:[round(fmean([factors[k][j] for k in group for _ in range(5 if k=="base" else 1)]),10)
                 for j in range(len(rows))] for arm,group in SCREENS.items()}


def select(rows):
    return {k:sorted(range(len(rows)),key=lambda j:(-v[j],rows[j]["cik"]))[:SIZE] for k,v in score(rows).items()}


def winner(net,h):
    return None if net is None else net>=HORIZONS[h]-1


def exit_at(marks,rule):
    need(rule in RULES,"exit rule")
    peak=1.
    prior=False
    for i,x in enumerate(marks,1):
        need(x["q"]==3*i,"out-of-order mark")
        price=x["price"]
        if price is None:
            prior=False
            continue
        need(isfinite(price) and price>0,"invalid mark")
        peak=max(peak,price)
        if rule=="double" and price>=2:
            return x["q"]
        if rule=="trail" and price<=peak*.70:
            return x["q"]
        broken=bool(x["bad"] and x["weak"] and price<=peak*.75)
        if rule=="joint" and prior and broken:
            return x["q"]
        prior=broken
    return None
