"""Separate recognition, investment, operating and exit outcomes."""
from collections import defaultdict,Counter
from random import Random
from statistics import fmean,median
from .policy import SIZE,PROTOCOL,RULES,HORIZONS,need,select,score,winner,exit_at,percentiles
from .inputs import benchmark
from .archive import read,PLAN,TAPE,design,digest

P="0b88f15413579acf972785eb8db2324efc296c0f6776f89276d2a632c98c5e31"
T="e266a66a053b85e2d803329ec016568902ae18c15f73648e6ca58f6ef723bad8"
UNKNOWN=("unfilled","unresolved")
CLOCKS=("net","stress","delay","loss")


def early(x):
    return x["prior"] is not None and x["prior"]<=.25


def hit(x,h):
    return winner(None if x["state"] in UNKNOWN else x["net"],h)


def capture(xs,h):
    events=[hit(x,h) for x in xs]
    n=events.count(None)
    return dict(wins=events.count(True),known=len(events)-n,unknown=n)


def bucket(r):
    return (r["sic"][:2],None if r["prior"] is None else early(r))


def matched(rows,chosen,rng):
    groups=defaultdict(list)
    for i,x in enumerate(rows):
        groups[bucket(x)].append(i)
    counts=Counter(bucket(rows[i]) for i in chosen)
    return [j for k,n in counts.items() for j in rng.sample(groups[k],n)]


def validate():
    p=read(PLAN)
    t=read(TAPE)
    ms=p["cohorts"]
    need(digest(p)==t["plan"]==P and digest(t)==T and p==design(ms),"release")
    need(len(ms)==len(t["rows"])==40,"n")
    legacy=benchmark()
    for n,(m,r) in enumerate(zip(ms,t["rows"])):
        pool=m["pool"]
        need(m["i"]==3*n and m["signal"]<m["entry"] and m["legacy"]==legacy[3*n],"dates")
        need(all(x["filed"]<m["signal"] and x["link"]<m["signal"] and
                 (not x["prior_filed"] or x["prior_filed"]<x["filed"]) for x in pool),"future")
        need(select(pool)==m["chosen"] and len(pool)==len(r["actual"]),"ranks")
        need(all(not x or x["filed"]>m["signal"] for x in r["actual"]),"operating event")
        for s,marks in m["reviews"].items():
            need(all(v["signal"]>=m["entry"] and (not v["filed"] or v["filed"]<v["signal"])
                     for v in marks),"review timing")
            for h,y in r["periods"].items():
                for k,z in y["exits"][s].items():
                    need(z["quarter"]==exit_at([v for v in marks if v["q"]<int(h)],k),"sale")
    return ms,t["rows"]


def rate(x):
    return x["wins"]/x["known"] if x["known"] else None


def fee(h):
    return PROTOCOL["annual_cny"]/PROTOCOL["capital"]*h/12


def account(legs,h,budget=True):
    return dict(**{k:fmean(v[k] for v in legs)-(fee(h) if budget else 0.) for k in CLOCKS},
                **capture(legs,h))


def distribution(rows,h):
    out={}
    for k in rows[0]["arms"]:
        legs=[v["arms"][k] for v in rows]
        v={f:sum(x[f] for x in legs) for f in ("wins","unknown","known")}
        out[k]=dict(**v,rate=rate(v),worst=min(x["net"] for x in legs),
                    **{s:fmean(x[s] for x in legs) for s in CLOCKS})
    return out


def contrast(rows,h,a,b):
    d=[r["arms"][a]["net"]-r["arms"][b]["net"] for r in rows]
    stride=h//3
    starts=[fmean(d[i::stride]) for i in range(stride)]
    return dict(mean=fmean(d),wins=sum(x>1e-10 for x in d),nonoverlap=d[::stride],
                offset_min=min(starts),offset_max=max(starts),later_half=fmean(d[len(d)//2:]))


def study(ms,tape,h):
    rng=Random(PROTOCOL["seed"]+h)
    draws=PROTOCOL["null_samples"]
    placebo=[[] for _ in range(draws)]
    rows=[]
    cases=defaultdict(list)
    pre=defaultdict(list)
    unique=defaultdict(set)
    attribution=defaultdict(float)
    failed=Counter()
    total=0
    for m,y in zip(ms,tape):
        if str(h) not in y["periods"]:
            continue
        t=y["periods"][str(h)]
        legs=t["legs"]
        pool=m["pool"]
        names=[x["symbol"] for x in pool]
        chosen=m["chosen"]
        full=[names[j] for j in chosen["full"]]
        arms={"B":account([legs[s] for s in m["legacy"]],h),
              "spy":account([legs["SPY"]],h,False)}
        for k,ids in dict(chosen,universe=list(range(len(pool)))).items():
            a=[legs[names[j]] for j in ids]
            arms[k]=account(a,h)
            pre[k].extend(legs[names[j]] for j in ids if early(pool[j]))
            unique[k].update(pool[j]["cik"] for j in ids if hit(legs[names[j]],h))
        for j in chosen["full"]:
            x=pool[j]
            attribution[str(x["cik"])]+=legs[names[j]]["net"]/SIZE
        for draw in placebo:
            sample=matched(pool,chosen["full"],rng)
            draw.append(account([legs[names[j]] for j in sample],h))
        for k in RULES[1:]:
            alt=[t["exits"][s][k] for s in full]
            arms[k]=account(alt,h)
            for s,z in zip(full,alt):
                if not z["executed"]:
                    failed[k]+=int(z["quarter"] is not None)
                    continue
                hold=legs[s]
                cases[k].append(dict(symbol=s,entry=m["entry"],quarter=z["quarter"],
                     realized=z["at_sale"],hold=hold["net"],delta=z["net"]-hold["net"],
                     winner=hit(hold,h),state=hold["state"]))
        total+=len(full)
        rows.append(dict(entry=m["entry"],end=t["end"],arms=arms))
    need(len(rows)==(40 if h==36 else 32),"maturity")
    agg=distribution(rows,h)
    random_net=sorted(fmean(x["net"] for x in sample) for sample in placebo)
    random_rate=sorted(sum(x["wins"] for x in sample)/sum(x["known"] for x in sample) for sample in placebo)
    exits={}
    for k in RULES[1:]:
        xs=cases[k]
        exits[k]=dict(executed=len(xs),failed=failed[k],sold_winners=sum(x["winner"] is True for x in xs),
            saved=sum(x["delta"]>0 for x in xs),unknown=sum(x["winner"] is None for x in xs),
            benefit=sum(max(x["delta"],0) for x in xs)/total,
            cost=sum(min(x["delta"],0) for x in xs)/total,
            worst=sorted(xs,key=lambda x:x["delta"])[:4],best=sorted(xs,key=lambda x:-x["delta"])[:4])
    leaders=sorted(attribution,key=lambda c:(-attribution[c],c))[:5]
    contributions={k:attribution[k]/len(rows) for k in leaders}
    return dict(n=len(rows),portfolio=agg,unique_winners={k:len(v) for k,v in unique.items()},
            early={k:capture(a,h) for k,a in pre.items()},exits=exits,leaders=contributions,
            comparisons={a+"-"+b:contrast(rows,h,a,b) for a,b in [
                ("full","B"),("full","base"),("full","momentum"),("industry","base"),
                ("innovation","base"),("full","spy"),("joint","full"),("double","full"),("trail","full")]},
            random=dict(draws=draws,net=fmean(random_net),rate=fmean(random_rate),
                        equal_or_better=sum(x>=agg["full"]["net"] for x in random_net)),
            rows=rows)


def economic(ms,tape):
    # First encounter only. Quartiles fixed cross-sectionally before matching next-year labels.
    seen=set()
    groups=defaultdict(list)
    coverage=Counter()
    for m,t in zip(ms,tape):
        pool=m["pool"]
        ranks={f:percentiles([r[f] for r in pool]) for f in ("sales","industry_mom","capex","research","rd_change","adoption","technology")}
        for i,(x,v) in enumerate(zip(pool,t["actual"])):
            if x["acc"] in seen:
                continue
            seen.add(x["acc"])
            coverage["paired_text"]+=x["technology"] is not None
            coverage["rd"]+=x["research"] is not None
            coverage["next"]+=v is not None
            for k,features in [("industry",("sales","industry_mom","capex")),
                               ("innovation",("research","rd_change","adoption","technology"))]:
                if not any(x[j] is not None for j in features):
                    continue
                groups[k].append((fmean(ranks[f][i] for f in features),v))
    out={}
    for k,items in groups.items():
        for suffix,keep in [("high",lambda a:a>=.65),("low",lambda a:a<=.35)]:
            available=[v for a,v in items if keep(a)]
            clean=[v for v in available if v is not None]
            if clean:
                out[k+"_"+suffix]=dict(n=len(clean),unknown=len(available)-len(clean),
                    sales=median(x["sales"] for x in clean),margin=median(x["margin"] for x in clean),
                    commercialization=fmean(x["sales"]>.10 and x["margin"]>=0 for x in clean))
    return dict(filings=len(seen),coverage=dict(coverage),groups=out)


def compute():
    ms,tape=validate()
    periods={str(h):study(ms,tape,h) for h in HORIZONS}
    return dict(periods=periods,operating=economic(ms,tape),
                issuers=len({r["cik"] for m in ms for r in m["pool"]}),
                positions=sum(len(m["pool"]) for m in ms),design=P,tape=T)
