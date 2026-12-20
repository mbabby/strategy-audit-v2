"""Exploratory sensitivity on fixed tickets. Matching never uses settlement status."""
from collections import defaultdict
from statistics import fmean
from math import log
from .study import FRICTION
from .evaluate import BUDGET,DOC
from .market import PACK
from .rights import RIGHTS,apply
from winner30.archive import read

EXTRA=DOC/"v31-segments.json"


def size(cap):
    return "small" if cap<2000 else "mid" if cap<10000 else "large"


def analyze(z):
    ps=read(PACK)["panels"]
    apply(ps,read(RIGHTS))
    result={}
    for h,r in z["returns"].items():
        groups=defaultdict(list)
        for p,row in zip(ps,r["rounds"]):
            g=row["groups"]["gpt"]
            book={x["cik"]:x for x in p["pool"]}
            tape=p["outcomes"][h]["rows"]
            for i,pay in zip(g["ids"],g["pay"]):
                a=book[i]
                label=size(a["cap"])
                candidates=[x for x in p["pool"] if x["cik"] not in g["ids"]
                            and x["group"]==a["group"] and size(x["cap"])==label
                            and 1/3<=x["cap"]/a["cap"]<=3]
                b=min(candidates,key=lambda x:(abs(log(x["cap"]/a["cap"])),x["cik"]),default=None)
                peer=None
                if b:
                    q=tape[str(b["cik"])]
                    peer={"unknown":0.,"cash":1.}.get(q["state"],q["gross"]*FRICTION)
                groups[label].append(dict(year=p["year"],cik=i,pay=pay,benchmark=row["spy"]+1,
                    peer=b["cik"] if b else None,peerPay=peer,unknown=tape[str(i)]["state"]=="unknown",
                    badShares=a["shares_check"]=="unavailable",early=a["momentum"]<=.25))
        total=sum(groups.values(),[])
        groups["below10"]=groups["small"]+groups["mid"]
        groups["all"]=total
        result[h]={}
        for k,rows in groups.items():
            matched=[x for x in rows if x["peer"]]
            result[h][k]=dict(n=len(rows),distinct=len({x["cik"] for x in rows}),
                hits=sum(x["pay"]>=int(h) for x in rows),
                early=sum(x["pay"]>=int(h) and x["early"] for x in rows),
                unknown=sum(x["unknown"] for x in rows),
                excess=fmean(x["pay"]-x["benchmark"] for x in rows)-BUDGET*int(h),
                noNVDA=fmean(0 if x["cik"]==1045810 else x["pay"]-x["benchmark"] for x in rows)-BUDGET*int(h),
                checked=fmean(0 if x["badShares"] else x["pay"]-x["benchmark"] for x in rows)-BUDGET*int(h),
                matched=len(matched),peerGap=fmean(x["pay"]-x["peerPay"] for x in matched) if matched else None)
        result[h]["tickets"]=total
    return result
