"""An issuer enters only once. Dates, reported units and eligibility precede sorting."""
from statistics import median
from decision27 import DOC,digest
from winner30.inputs import archive
from winner30.archive import read
from compound31.market import PACK
from value.engine import cashflow
from .policy import select,hurdle,POLICY,EXCLUDED

PLAN=DOC/"v32-design.json.gz"
V31="4fa1cfd07d007fd33cbefee3571fd33a863203b7aaf805e219fe8e5c2209dac5"
CORE=["op_assets","gross_assets","floor","positive","growth","roic","roiic","reinvest"]
CONTEXT=["rd","innovation","conversion","productive"]


def panel():
    source=read(PACK)
    if digest(source)!=V31:
        raise ValueError("V31 archive")
    return source["panels"]


def eligible(x,f,signal):
    return (x["acc"]==f["acc"] and x["filed"]==f["filed"]<signal and x["cik"]==f["cik"]
            and x["shares_check"]!="unavailable" and .005<(x["yield_fcf"] or 0)<.25
            and (x["positive"] or 0)>.5 and len(f["years"])==3 and
            all(y.get("diluted",0)>0 and cashflow(y) is not None for y in f["years"]))


def narrative(x,docs,acc):
    d=docs.get(acc)
    if not d:
        return [None]*3
    if d["cik"]!=x["cik"] or d["filed"]>x["filed"] or d["form"]!="10-K":
        raise ValueError("report mismatch")
    t=d["topics"]
    return [t[a]-t[b] for a,b in (("demand","erosion"),("adapt","replace"),("pricing","rival"))]


def numbers(items):
    return [round(max(-15,min(15,n)),5) if n is not None else None for n in items]


def features(x,f,peers,docs):
    y=f["years"]
    current=cashflow(y[0])/y[0]["diluted"]
    past=[cashflow(v)/v["diluted"]/current for v in y[1:]]
    def typical(key):
        vals=[v[key] for v in peers if v[key] is not None]
        return median(vals) if len(vals)>=3 else None
    core=[x[k] for k in CORE]+past+[y[0]["diluted"]/y[2]["diluted"]-1]
    sector=[x[k] for k in CONTEXT]+[typical(k) for k in ("growth","rd","roiic","op_assets")]
    now=narrative(x,docs,x["acc"])
    prior=narrative(x,docs,x["prior"][-1])
    delta=[a-b if a is not None and b is not None else None for a,b in zip(now,prior)]
    price=[x["yield_fcf"],hurdle(x["yield_fcf"]),x["momentum"]]
    return dict(**{k:x[k] for k in ("cik","s","group","acc","cap","filed","compound","full","prior")},
                core=numbers(core),context=numbers(sector+now+delta),
                price=[round(v,7) for v in price],peerCount=len(peers))


def design(ps,annual,docs):
    by={x["acc"]:x for x in annual}
    used=set()
    rounds=[]
    for p in ps:
        pool=[x for x in p["pool"] if x["cik"] not in EXCLUDED and
              eligible(x,by[x["acc"]],p["signal"])]
        chosen=select(pool,used)
        rows=[]
        for x in chosen:
            peers=[v for v in pool if v["group"]==x["group"] and v["cik"]!=x["cik"]]
            rows.append(features(x,by[x["acc"]],peers,docs))
            used.add(x["cik"])
        rows.sort(key=lambda x:digest([32,x["cik"]]))
        rounds.append(dict(year=p["year"],signal=p["signal"],entry=p["start"],pool=rows))
    if [p["year"] for p in rounds]!=POLICY["years"]:
        raise ValueError("schedule")
    return dict(policy=POLICY,rounds=rounds)


def prepare():
    annual,_,docs=archive()
    return design(panel(),annual,docs)
