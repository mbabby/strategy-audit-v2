"""Retrospective cases only. Never feed matches or outcomes to a predictor."""
from math import log
from .evaluate import DOC,PLAN,TAPE,RIGHTS,apply,panel,read,EXCLUDED,payout

CASES=DOC/"v32-peers.json"
FIELDS=("growth","rd","innovation","roiic","yield_fcf","compound","full")


def distance(x,y):
    if x["cik"]==y["cik"] or x["group"]!=y["group"]:
        return
    size=abs(log(x["cap"]/y["cap"]))
    change=abs(x["momentum"]-y["momentum"])
    if size<=log(3) and change<=.5:
        return size+change


def study():
    ps=panel()
    apply(ps,read(RIGHTS))
    apply(ps,read(TAPE)["changes"])
    rounds=read(PLAN)["rounds"]
    cases=[]
    matched=set()
    for p,r in zip(ps,rounds):
        t=p["outcomes"]["3"]["rows"]
        def pay(x):
            return payout(t[str(x["cik"])])
        def row(x):
            return dict(**{k:x[k] for k in ("cik","acc","s","cap","momentum","group",*FIELDS)},
                        multiple=pay(x))
        book={x["cik"]:x for x in p["pool"]}
        for x in r["pool"]:
            a=book[x["cik"]]
            if pay(a)<3:
                continue
            peers=[y for y in p["pool"] if y["cik"] not in EXCLUDED|matched and
                   distance(a,y) is not None and t[str(y["cik"])]["state"]=="priced" and pay(y)<3]
            b=min(peers,key=lambda y:(distance(a,y),y["cik"])) if peers else None
            if b:
                matched.add(b["cik"])
            cases.append(dict(year=p["year"],winner=row(a),control=row(b) if b else None))
    wins={}
    for k in FIELDS:
        pairs=[(c["winner"][k],c["control"][k]) for c in cases if c["control"] and
               None not in (c["winner"][k],c["control"][k])]
        wins[k]=[sum(a>b for a,b in pairs),len(pairs)]
    return dict(cases=cases,wins=wins)
