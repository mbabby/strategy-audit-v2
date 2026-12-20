"""Paired accuracy and buy-and-hold performance are different estimands."""
from collections import Counter,defaultdict
from statistics import fmean,median
from math import comb
from decision27 import load,MODEL,DOC,digest
from winner30.archive import read
from .market import PACK
from .rules import SCREENS,score
from .study import jobs,validate,ANSWERS,FRICTION
from .quality import QUALITY,durable
from .rights import apply,RIGHTS
from .mirror import reverse,MIRROR
from random import Random

REPORT=DOC/"v31-report.json"
BUDGET=.0228


def coverage(raw):
    ps=raw["panels"]
    events=raw["events"]
    allrows=[x for p in ps for x in p["pool"]]
    def count(rows):
        return len({x["cik"] for x in rows})
    flags={k for k,v in events.items() if any(r[1]!="8-K" for r in v)}
    bk={k for k,v in events.items() if any(r[1]=="8-K" for r in v)}
    exits={str(x["cik"]) for p in ps for x in p["pool"] if any(
        p["start"]<a[0]<=p["outcomes"]["3"]["stop"] and a[1]!="8-K"
        for a in events.get(str(x["cik"]),[]))}
    names={str(x["cik"]) for x in allrows}
    return dict(rows=len(allrows),issuers=len(names),annual=len({x["acc"] for x in allrows}),
          small=count(x for x in allrows if x["cap"]<2000),
          mid=count(x for x in allrows if 2000<=x["cap"]<10000),
          below10=count(x for x in allrows if x["cap"]<10000),
          wideOnly=len(names)-count(x for x in allrows if x["source"]=="legacy"),
          conflicts=sum(len(p["conflicts"]) for p in ps),
          overlaps=sum(p["overlaps"] for p in ps),agree=sum(p["within1pct"] for p in ps),
          bankruptcy=len(bk),form25=len(flags),both=len(flags&bk),inPool25=len(exits),
          distress=count(x for p in ps for x in p["distress"]),
          inputs={k:sum(x[k] is not None for x in allrows) for k in ("innovation","roiic","positive")},
          checks=dict(Counter(x["shares_check"] for x in allrows)))


def paired(ps,replies,mirror):
    result=defaultdict(list)
    picks={}
    flips={}
    same=0
    seen=set()
    for job in jobs(ps):
        key,pairs,shuffle,*_=job
        seen.add(key)
        choices=validate(job,replies[key])
        other=validate(reverse(job),mirror["reverse-"+key])
        y=int(key[-4:])
        lane=key[:-4]
        if lane=="invest":
            picks[y]=choices
            flips[y]=other
            same+=sum(a==b for a,b in zip(choices,other))
            continue
        p=next(p for p in ps if p["year"]==y)
        book={x["cik"]:dict(x) for x in p["distress"]+p["pool"]}
        for (a,b),choice,ab,alt in zip(pairs,choices,shuffle,other):
            u,v=book[a],book[b]
            if lane=="distress":
                # Calibrate both peers on the same contemporaneous reference.
                ref={x["cik"]:dict(x) for x in p["pool"]}
                ref.update({a:dict(u),b:dict(v)})
                for x in ref.values():
                    x.update(momentum=None,yield_fcf=None)
                score(list(ref.values()))
                u,v=ref[a],ref[b]
            def win(k):
                return 1 if u[k]>v[k] else 0 if u[k]<v[k] else .5
            result[lane].append(dict(year=y,winner=a,other=b,chosen=choice,gpt=int(choice==a),
                 base=win("base"),full=win("full"),first=int(ab[0]==a),reverse=int(alt==a),
                 early=next(x for x in p["pool"] if x["cik"]==a)["momentum"]<=.25))
    if seen!=set(replies) or {"reverse-"+k for k in seen}!=set(mirror):
        raise ValueError("extra answers")
    out={}
    for k,rows in result.items():
        count=len(rows)
        hits=sum(x["gpt"] for x in rows)
        tail=min(hits,count-hits)
        out[k]=dict(n=count,correct=hits,base=sum(x["base"] for x in rows),
                    reversed=sum(x["reverse"] for x in rows),
                    same=sum(x["reverse"]==x["gpt"] for x in rows),
                    full=sum(x["full"] for x in rows),first=sum(x["first"] for x in rows),
                    early=sum(x["early"] for x in rows),earlyHits=sum(x["gpt"] for x in rows if x["early"]),
                    fairCoin=min(1.,2*sum(comb(count,j) for j in range(tail+1))/2**count),rows=rows)
    return picks,out,flips,same


def orders(p,choices):
    pool=p["pool"]
    groups={k:[x["cik"] for x in sorted(pool,key=lambda x:(-x[k],x["cik"]))[:20]] for k in SCREENS}
    groups["all"]=[x["cik"] for x in pool]
    groups["slate"]=[x["cik"] for x in sorted(pool,key=lambda x:(-x["full"],x["cik"]))[:40]]
    groups["gpt"]=choices
    groups["other"]=[i for i in groups["slate"] if i not in choices]
    groups["switch"]=choices
    return groups


def trial(p,h,groups,quality):
    future=p["outcomes"][str(h)]
    spy=future["spy"]*FRICTION
    out={}
    book={x["cik"]:x for x in p["pool"]}
    for k,ids in groups.items():
        first=p["outcomes"]["1"]
        switch=k=="switch"
        tape=(first if switch else future)["rows"]
        pay=[]
        uncertain=hit=early=loss=good=observed=0
        winners=[]
        for i in ids:
            r=tape[str(i)]
            known=r["state"]!="unknown"
            v=r["gross"]*(1 if r["state"]=="cash" else FRICTION)
            if switch:
                v*=spy/first["spy"]
            z=durable(quality[book[i]["acc"]])
            if z is not None:
                good+=int(z)
                observed+=1
            if known and v>=h:
                hit+=1
                early+=int(book[i]["momentum"]<=.25)
                winners.append(i)
            loss+=int(known and v<=.5)
            uncertain+=int(not known)
            pay.append(v if known else 0.)
        budget=BUDGET*h
        stress=fmean(pay)-1-budget
        out[k]=dict(stress=stress,flat=stress+uncertain/len(ids),unknown=uncertain,hit=hit,early=early,
                    loss=loss,good=good,observed=observed,n=len(ids),winners=winners)
        if k!="all":
            out[k].update(ids=ids,pay=pay)
    return dict(year=p["year"],spy=spy-1,groups=out)


def summary(rows):
    out={}
    for k in rows[0]["groups"]:
        values=[r["groups"][k] for r in rows]
        def diff(base):
            return [v["stress"]-(r["spy"] if base=="spy" else r["groups"][base]["stress"])
                    for v,r in zip(values,rows)]
        stats={name:sum(v[name] for v in values) for name in
               ("unknown","hit","early","loss","good","observed","n")}
        stats.update(stress=fmean(v["stress"] for v in values),flat=fmean(v["flat"] for v in values),
                     unique=len({i for v in values for i in v["winners"]}),
                     worst=min(v["stress"] for v in values),median=median(diff("spy")),
                     beat={b:sum(d>0 for d in diff(b)) for b in ("spy","base","full","slate")})
        if k!="all":
            effects=defaultdict(float)
            for v,r in zip(values,rows):
                for i,pay in zip(v["ids"],v["pay"]):
                    effects[i]+=(pay-r["spy"]-1)/len(v["ids"])/len(rows)
            top=max(effects,key=effects.get)
            stats.update(top=top,contribution=effects[top])
        out[k]=stats
    return dict(spy=fmean(x["spy"] for x in rows),arms=out,rounds=rows)


def diagnostics(rows,h):
    rng=Random(3100+h)
    edges=[]
    correct=known=second=0
    for r in rows:
        g=r["groups"]
        a=g["slate"]["ids"]
        pay=dict(zip(a,g["slate"]["pay"]))
        for i,j in zip(a[:20],a[20:]):
            if j in g["gpt"]["ids"]:
                i,j=j,i
                second+=1
            edges.append(pay[i]-pay[j])
            if pay[i]!=pay[j]:
                known+=1
                correct+=int(pay[i]>pay[j])
    # Equal-probability selection in each frozen slot, conditional on this tape.
    beat=sum(sum(x for x in edges if rng.getrandbits(1))<=0 for _ in range(10000))
    g=[r["groups"]["gpt"] for r in rows]
    excess=[v["stress"]-r["spy"] for v,r in zip(g,rows)]
    return dict(randomAtLeast=beat,draws=10000,second=second,correct=correct,nonTie=known,
                disjoint=excess[::h],late=fmean(excess[-3:]),
                tripleCost=fmean((v["stress"]+1+BUDGET*h)*((.997/1.003)/FRICTION)-1-BUDGET*h
                                 for v in g))


def compute():
    raw=read(PACK)
    quality=read(QUALITY)
    ps=raw["panels"]
    replies=load(ANSWERS)["payload"]
    if replies["model"]!=MODEL:
        raise ValueError("model")
    mirrored=load(MIRROR)["payload"]
    picks,pairs,flips,same=paired(ps,replies["replies"],mirrored)
    changes=read(RIGHTS)
    inputs=[digest(v) for v in (raw,quality,replies,changes,mirrored)]
    before={str(h):fmean(trial(p,h,{"gpt":picks[p["year"]]},quality)["groups"]["gpt"]["stress"]
                         for p in ps if str(h) in p["outcomes"]) for h in (3,5)}
    apply(ps,changes)
    trials=defaultdict(list)
    for p in ps:
        if any(max(x["link"],x["filed"])>=p["signal"] for x in p["pool"]):
            raise ValueError("look-ahead")
        pool=[dict(x) for x in p["pool"]]
        score(pool)
        if any(round(a[k],8)!=b[k] for a,b in zip(pool,p["pool"]) for k in SCREENS):
            raise ValueError("score")
        groups=orders(p,picks[p["year"]])
        groups["reverse"]=flips[p["year"]]
        for h in (3,5):
            if str(h) in p["outcomes"]:
                trials[str(h)].append(trial(p,h,groups,quality))
    return dict(inputs=inputs,coverage=coverage(raw),pairs=pairs,before=before,same=same,
                returns={k:dict(summary(v),checks=diagnostics(v,int(k))) for k,v in trials.items()})
