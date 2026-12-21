"""Additional diagnostics after the fixed run. Same trim for selected and control."""
from math import prod
from statistics import fmean,median
from .report import DOC,read,PLAN,LABELS,payout,FRICTION,POLICY,ARMS
from .transmission import correlation

EXTRA=DOC/"v33-robust.json"


def geometric(values):
    return prod(1+x for x in values)**(1/len(values))-1


def passive(groups,trim,spy):
    return fmean(fmean(spy if trim and v>=2 else v for v in group) for group in groups)


def run(report,checks):
    p=read(PLAN)
    equal=[]
    for r,t in zip(p["rounds"],read(LABELS)):
        groups=[[payout(t["actual"][str(x["cik"])]["pay"]) for x in rows] for rows in r["sets"].values()]
        equal.append(passive(groups,True,t["spy"]*FRICTION)-1-POLICY["annual"])
    agg={}
    annual=[x["portfolios"]["all"] for x in report["years"]]
    for k in (*ARMS,"equal","spy"):
        values=[r[k]["net"] for r in annual]
        agg[k]=dict(cagr=geometric(values),beforeLast=fmean(values[:-1]),
                    vsEqualWins=sum(r[k]["net"]>r["equal"]["net"] for r in annual),
                    vsEqualMedian=median(r[k]["net"]-r["equal"]["net"] for r in annual))
        if k in ARMS:
            agg[k]["strippedVsEqual"]=fmean(r[k]["stripped"]-e for r,e in zip(annual,equal))
    chan={}
    for k,v in checks["channels"].items():
        points=v["points"]
        def evaluate(data):
            return correlation([x["capex"] for x in data],[x["sales"] for x in data])
        values=[evaluate(points[:i]+points[i+1:]) for i in range(len(points))]
        chan[k]=dict(beforeLast=values[-1],low=min(values),high=max(values))
    return dict(arms=agg,channels=chan)
