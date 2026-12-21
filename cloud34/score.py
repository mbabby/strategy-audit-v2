"""Paired quarter comparisons. Secondary tests never influence a portfolio."""
from itertools import product
from statistics import fmean,median
from random import Random
from compound31.rules import ranks
from .archive import ARCHIVE,read
from .data import POLICY,digest,load
from .study import jobs,validate,design,DESIGN,VOTES,MODEL
from .ledger import settle


def net(values,budget=True):
    fee=POLICY["side"]
    return fmean(values)*(1-fee)/(1+fee)-1-POLICY["budget"]*budget


def flip(diff):
    value=abs(sum(diff))
    return sum(abs(sum(a*b for a,b in zip(diff,signs)))>=value-1e-9
               for signs in product((1,-1),repeat=len(diff)))/2**len(diff)


def rankmean(columns):
    return [fmean(x) for x in zip(*(ranks(c) for c in columns))]


def picks(p,votes):
    rows=p["rows"]
    names=[x["symbol"] for x in rows]
    scores={k:[x["edge"] for x in vs] for k,vs in votes.items()}
    scores["dual"]=[(x+y)/2 for x,y in zip(scores["deep"],scores["bear"])]
    scores["quant"]=rankmean([[x["fin"][i]*sign for x in rows]
                              for i,sign in [(0,1),(2,1),(6,1),(9,-1)]])
    for k in ("plain","deep"):
        scores[k+"Ops"]=rankmean([[x[field]*sign for x in votes[k]]
                                   for field,sign in [("growth",1),("margin",1),("risk",-1)]])
    ordered={k:[s for _,s in sorted(zip(values,names),key=lambda a:(-a[0],a[1]))]
             for k,values in scores.items()}
    return ordered


def portfolios(p,votes,prices):
    orders=picks(p,votes)
    selected={k:seq[:POLICY["pick"]] for k,seq in orders.items()}
    selected.update(equal=sorted(orders["deep"]),spy=["SPY"])
    return {k:dict(names=ss,net=net([prices[s] for s in ss],k!="spy")) for k,ss in selected.items()}


def metrics(rows,k):
    return dict(growth=fmean(abs(x[k]["growth"]-x["y"]["growth"]) for x in rows),
                margin=fmean(abs(x[k]["margin"]-x["y"]["margin"]) for x in rows),
                risk=fmean((x[k]["risk"]/100-x["y"]["bad"])**2 for x in rows),
                direction=fmean((x[k]["growth"]>=0)==(x["y"]["growth"]>=0) for x in rows))


def quarter(p,votes,snap):
    realized=settle(p,snap["fs"],snap["tape"],"2026-10-01")
    prices=realized["prices"]
    answers={j["arm"]:validate(j,votes[j["key"]]) for j in jobs(p)}
    rows=[]
    for i,x in enumerate(p["rows"]):
        s=x["symbol"]
        r=dict(s=s,y=realized["labels"][s],repeat=dict(growth=x["fin"][0],margin=x["fin"][2],risk=50))
        r.update({k:a[i] for k,a in answers.items()})
        r["dual"]={k:(r["deep"][k]+r["bear"][k])/2 for k in ("growth","margin","risk","edge")}
        rows.append(r)
    return dict(day=p["day"],stop=realized["stop"],prices=prices,rows=rows,
                portfolios=portfolios(p,answers,prices),order=picks(p,answers))


def paired(a,b):
    diff=[x-y for x,y in zip(a,b)]
    return dict(mean=fmean(diff),median=median(diff),positive=sum(x>0 for x in diff),
                flip=flip(diff),first=fmean(diff[:7]),last=fmean(diff[7:]))


def stress(qs,names):
    out={}
    for omit in [*names,"best"]:
        changes=[]
        for q in qs:
            prices=q["prices"]
            skip=max(names,key=lambda s:prices[s]) if omit=="best" else omit
            def ret(seq):
                return net([prices[s] for s in seq if s!=skip][:POLICY["pick"]])
            equal=net([prices[s] for s in names if s!=skip])
            changes.append(ret(q["order"]["deep"])-equal)
        out[omit]=fmean(changes)
    return out


def evaluate():
    source=read(ARCHIVE)
    z=load(DESIGN)["payload"]
    answers=load(VOTES)["payload"]
    if (design(**source)!=z or answers["model"]!=MODEL or MODEL!=POLICY["model"]
            or set(z["bindings"])!=set(answers["answers"])):
        raise ValueError("protocol")
    qs=[quarter(p,answers["answers"],source) for p in z["rounds"]]
    if any(a["stop"]!=b["day"] for a,b in zip(qs,qs[1:])):
        raise ValueError("gap")
    allrows=[x for q in qs for x in q["rows"]]
    names=sorted({x["s"] for x in allrows})
    methods=["repeat",*POLICY["arms"],"dual"]
    quality={k:metrics(allrows,k) for k in methods}
    signals={k:[metrics(q["rows"],k)["growth"] for q in qs] for k in methods}
    forecasts={k:paired(signals[k],signals["deep"]) for k in ("plain","sham","repeat")}
    firms={s:{k:metrics([r for r in allrows if r["s"]==s],k)["growth"] for k in methods} for s in names}
    returns={k:[q["portfolios"][k]["net"] for q in qs] for k in qs[0]["portfolios"]}
    stats={}
    for k,a in returns.items():
        nav=high=1
        dd=0
        for gain in a:
            nav*=1+gain
            high=max(nav,high)
            dd=min(dd,nav/high-1)
        stats[k]=dict(mean=fmean(a),cagr=nav**(4/len(a))-1,cumulative=nav-1,quarterDD=dd,
                      wins=sum(x>y for x,y in zip(a,returns["equal"])),
                      vsSpy=sum(x>y for x,y in zip(a,returns["spy"])))
    comparisons={k:paired(returns["deep"],returns[k]) for k in ("plain","sham","quant","spy","equal","deepOps")}
    rng=Random(34)
    random_wins=0
    for _ in range(10000):
        trial=fmean(net([q["prices"][s] for s in rng.sample(names,3)]) for q in qs)
        random_wins+=trial>=stats["deep"]["mean"]
    return dict(quarters=qs,companies=len(names),count=len(allrows),quality=quality,
                growthGain=forecasts,firms=firms,stats=stats,deepMinus=comparisons,
                omit=stress(qs,names),randomAtLeast=random_wins,
                hashes=[digest(v) for v in (source,z,answers)])
