"""Secondary diagnostic of five-year normalized free cash flow projections."""
from collections import defaultdict
from datetime import date
from statistics import median,fmean
from value.engine import cashflow


def normalized(f):
    flow=[cashflow(y) for y in f["years"]]
    if None in flow[:2]:
        return None
    return min(flow[0],median(x for x in flow if x is not None))


def realized(x,group):
    hits=[y for y in group if x["cik"]==y["cik"] and
          1806<=(date.fromisoformat(y["end"])-date.fromisoformat(x["end"])).days<=1846]
    if len(hits)!=1:
        return None
    a,b=normalized(x),normalized(hits[0])
    if a is None or a<=0 or b is None:
        return None
    return dict(filed=hits[0]["filed"],annual=(b/a)**.2-1 if b>0 else None,acc=hits[0]["acc"])


def build(annual,plan):
    history=defaultdict(list)
    files={}
    for f in annual:
        files[f["acc"]]=f
        history[f["cik"]].append(f)
    return {a:realized(files[a],history[c["cik"]]) for a,c in plan["cases"].items() if not c["outside"]}


def compare(plan,answers,actual):
    errors=defaultdict(list)
    bad=set()
    used=set()
    for m in plan["months"]:
        for j in sum(m["pairs"],[]):
            x=m["pool"][j]
            a=x["acc"]
            if a in used or not actual.get(a):
                continue
            day,v=answers[a]["E"]
            if day>m["signal"] or not v["grounded"] or x["implied"][1] is None:
                continue
            used.add(a)
            y=actual[a]["annual"]
            if y is None:
                bad.add(a)
                continue
            for k,z in dict(gpt=v["growth"]/100,mechanical=x["growth"],implied=x["implied"][1]).items():
                errors[k].append(abs(z-y))
    return dict(n=len(used)-len(bad),nonpositive=len(bad),
                mae={k:fmean(v) for k,v in errors.items()})
