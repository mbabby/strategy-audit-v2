"""Event attribution. The ex-post partition is never called from the research prompt."""
from collections import defaultdict
from statistics import fmean,median
from math import isfinite
from functools import lru_cache
import json
from cloud34.score import flip
from .study import validate,jobs,design,MODEL
from .panel import (DOC,PLAN,VOTES,load,midpoint,records,prepare,POLICY,checksum)

NEXT=DOC/"v35-next.json"
ARMS=POLICY["arms"]
BASES=["market","guide","calibrated"]
BOOKS=[*ARMS,"bias","all","passive","spy"]


def loss(estimate,actual):
    if actual<=0 or not isfinite(estimate):
        raise ValueError("revenue")
    return abs(estimate/actual-1)*100


def excess(pair):
    return pair[0]-pair[1]


def payoff(stock,spy,invest,cost=1):
    fee=POLICY["side"]*cost
    return (stock*(1-fee)/(1+fee) if invest else spy)-1-POLICY["budget"]*cost


def gate(forecast,market,beat,up):
    return int(forecast>=market*(1+POLICY["minGap"]) and beat>=POLICY["minBeat"]
               and up>=POLICY["minUp"])


def group(rows,key):
    by=defaultdict(list)
    for r in rows:
        by[r[key]].append(r)
    return dict(sorted(by.items()))


def average(rows,value):
    return fmean(fmean(value(r) for r in batch) for batch in group(rows,"round").values())


def compare(diffs):
    return dict(mean=fmean(diffs),median=median(diffs),wins=sum(x>1e-10 for x in diffs),
                ties=sum(abs(x)<=1e-10 for x in diffs),p=flip(diffs),early=fmean(diffs[:7]),late=fmean(diffs[7:]))


@lru_cache(None)
def guidance():
    return {(r["symbol"],r["round"]):dict(date=r["guideDate"],range=r["range"],url=r["guideSource"])
            for r in records()}|{(s,15):v for s,v in json.loads(NEXT.read_text()).items()}


def after(x,y):
    follow=guidance()[x["symbol"],x["round"]+1]
    if follow["date"]!=y["released"]:
        raise ValueError("wrong next outlook")
    return dict(surprise=100*(y["actual"]/x["market"]-1),next=midpoint(follow["range"]),
                sequential=100*(midpoint(follow["range"])/y["actual"]-1),
                reaction=excess(y["window"]),drift=excess(y["drift"]),holding=excess(y["holding"]))


def positions(x,replies):
    predictions={k:x[k] for k in BASES}
    invest=dict(all=1,passive=1,spy=0,bias=int(x["calibrated"]>=x["market"]*(1+POLICY["minGap"])))
    for arm,r in replies.items():
        predictions[arm]=x["prior"]*(1+r["growthBp"]/10000)
        invest[arm]=gate(predictions[arm],x["market"],r["beat"],r["up"])
    return predictions,invest


def event(x,y,answers):
    if x["key"]!=y["key"]:
        raise ValueError("join")
    responses={j["arm"]:validate(j,answers[j["key"]]) for j in jobs(x)}
    levels,invest=positions(x,responses)
    a,b=y["holding"]
    returns={k:payoff(a,b,go) for k,go in invest.items()}
    returns.update(spy=b-1,passive=payoff(a,b,1)+POLICY["budget"])
    return dict(key=x["key"],round=x["round"],symbol=x["symbol"],age=x["daysOld"],
                truth=y,post=after(x,y),predictions=levels,votes=responses,invest=invest,returns=returns,
                doubled=payoff(a,b,invest["full"],2),
                error={k:loss(v,y["actual"]) for k,v in levels.items()})


def accuracy(rows):
    stats={}
    for k in [*BASES,*ARMS]:
        errs=[r["error"][k] for r in rows]
        out=dict(mape=fmean(errs),median=median(errs),
                 maeMM=fmean(abs(r["predictions"][k]-r["truth"]["actual"]) for r in rows),
                 wins=sum(r["error"][k]<r["error"]["market"]-1e-9 for r in rows))
        if k in ARMS:
            out.update(beatBrier=fmean((r["votes"][k]["beat"]/100-(r["post"]["surprise"]>0))**2 for r in rows),
                       upBrier=fmean((r["votes"][k]["up"]/100-(r["post"]["holding"]>0))**2 for r in rows))
        stats[k]=out
    return stats


def reaction(rows):
    if not rows:
        return dict(n=0)
    result=dict(n=len(rows))
    for k in ("reaction","drift","holding"):
        a=[r["post"][k] for r in rows]
        result[k]=dict(mean=fmean(a),median=median(a),wins=sum(x>0 for x in a))
    return result


def summary(rows):
    return dict(n=len(rows),mape={k:v["mape"] for k,v in accuracy(rows).items()},
                returns={k:average(rows,lambda r:r["returns"][k]) for k in BOOKS},
                buys=sum(r["invest"]["full"] for r in rows))


def evaluate():
    z=load(PLAN)
    votes=load(VOTES)["payload"]
    if (z["payload"]!=design() or votes["plan"]!=z["sha"] or votes["model"]!=MODEL
            or set(votes["answers"])!=set(z["payload"]["bindings"])):
        raise ValueError("wrong protocol")
    cases,labels,excluded=prepare()
    rows=[event(x,y,votes["answers"]) for x,y in zip(cases,labels)]
    batches=group(rows,"round")
    if len(batches)!=POLICY["n"]:
        raise ValueError("rounds missing")
    rounds=[dict(round=k,count=len(v),**summary(v)) for k,v in batches.items()]
    signals={k:compare([a["mape"][k]-a["mape"]["full"] for a in rounds])
             for k in [*BASES,"anchors","blind"]}
    portfolio={k:compare([a["returns"]["full"]-a["returns"][k] for a in rounds])
               for k in BOOKS if k!="full"}
    filters=dict(beat=lambda r:r["post"]["surprise"]>0,miss=lambda r:r["post"]["surprise"]<=0,
                 materialBeat=lambda r:r["post"]["surprise"]>=1,
                 materialMiss=lambda r:r["post"]["surprise"]<=-1,
                 beatGuideUp=lambda r:r["post"]["surprise"]>0 and r["post"]["sequential"]>0,
                 beatGuideFlatOrDown=lambda r:r["post"]["surprise"]>0 and r["post"]["sequential"]<=0,
                 selected=lambda r:r["invest"]["full"],passed=lambda r:not r["invest"]["full"])
    firms=group(rows,"symbol")
    return dict(plan=z["sha"],votes=load(VOTES)["sha"],outlook=checksum(NEXT),
                events=rows,excluded=excluded,accuracy=accuracy(rows),rounds=rounds,
                forecastGain=signals,fullMinus=portfolio,combined=summary(rows),
                buys={k:sum(x["invest"][k] for x in rows) for k in BOOKS},
                doubled=average(rows,lambda r:r["doubled"]),
                reaction={k:reaction(list(filter(f,rows))) for k,f in filters.items()},
                bySymbol={k:summary(v) for k,v in firms.items()},
                without={k:summary([x for x in rows if x["symbol"]!=k]) for k in firms},
                fresh=summary([r for r in rows if r["age"]<=7]),
                complete=summary([r for r in rows if len(batches[r["round"]])==4]))
