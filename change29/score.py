"""Paired comparisons. Overlapping starts and issuer holdouts are separate diagnostics."""
from collections import defaultdict
from random import Random
from statistics import fmean,stdev
from math import ceil,isfinite
from .rules import need,PROTOCOL,BUDGET,HORIZONS,select,spread
from .settle import measure,check
from .skill import evaluate
from .source import load,DOC

ARMS="ABCDEFGH"
PAIRS=("FB","FH","EC","DB","EB","CB","FE","EG","FA","BA","FC")


def spread_stats(d,h):
    n=len(d)
    interval=None
    # Circular blocks of two holding periods. Do not issue an interval on short history.
    width=2*h
    if n>=width*4:
        rng=Random(2911)
        sums=[sum((d+d)[i:i+width]) for i in range(n)]
        rest=[sum((d+d)[i:i+n%width]) for i in range(n)]
        values=sorted((sum(rng.choices(sums,k=n//width))+rng.choice(rest))/n for _ in range(3000))
        interval=[values[74],values[2924]]
    return dict(mean=fmean(d),wins=sum(v>1e-10 for v in d),worst=min(d),interval=interval)


def gate(stats,changes,independent,vs_h,vs_c,unknown):
    return bool(stats["mean"]>=PROTOCOL["minimum_net"] and stats["interval"]
                and stats["interval"][0]>0 and changes>=PROTOCOL["minimum_disagreements"]
                and independent>=PROTOCOL["minimum_nonoverlap"] and min(vs_h,vs_c)>0 and not unknown)


def summarize(rows,h):
    def group(k):
        values=[r["stats"][k] for r in rows]
        net=[v["net"] for v in values]
        return dict(net=fmean(net),worst=min(net),sigma=stdev(net) if len(net)>1 else None,
                    traps=sum(v["traps"] for v in values),unknown=sum(v["unknown"] for v in values))
    arms={k:group(k) for k in ARMS}
    gaps={}
    for pair in PAIRS:
        a,b=pair
        def diff(s):
            return [x["stats"][a][s]-x["stats"][b][s] for x in rows]
        gaps[pair]=dict(**spread_stats(diff("net"),h),
                        changed=sum(set(r["held"][a])!=set(r["held"][b]) for r in rows),
                        **{s:fmean(diff(s)) for s in ("stress","delay","loss")})
    return dict(n=len(rows),entry=rows[0]["entry"],last=rows[-1]["entry"],exit=rows[-1]["exit"],
                arms=arms,spy=fmean(x["spy"] for x in rows),gaps=gaps)


def changes(rows,months,period):
    total=0
    distinct=set()
    issuers=set()
    add=defaultdict(float)
    minus=defaultdict(float)
    gross=0.
    for r in rows:
        i=r["i"]
        m=months[i]
        a=set(r["held"]["F"])
        b=set(r["held"]["B"])
        for delta,ledger in [(a-b,add),(b-a,minus)]:
            for j in delta:
                x=m["pool"][j]
                v=period[i]["legs"][j]["net"]/20/len(rows)
                ledger[str(x["cik"])]+=v
                distinct.add(x["acc"])
                issuers.add(x["cik"])
        total+=len(a-b)
        gross+=r["stats"]["F"]["net"]-r["stats"]["B"]["net"]+.0012
    net=gross/len(rows)-.0012
    need(abs(net-(sum(add.values())-sum(minus.values())-.0012))<1e-9,"reconciliation")
    attr={c:add[c]-minus[c] for c in set(add)|set(minus)}
    top=sorted(attr.items(),key=lambda v:(-v[1],v[0]))[:5]
    return dict(slots=total,issuers=len(issuers),unique_reports=len(distinct),gross=gross/len(rows),
                top=[list(pair) for pair in top],without_top5=net-sum(v for _,v in top),
                incremental_cny_at_1m=gross/len(rows)*1e6,
                capital_break_even=1200*len(rows)/gross if gross>0 else None)


def placebo(months,decisions,period,rows):
    # Jointly move probability and projected growth, never the target firm's valuation.
    # The same random issuer ordering is reused through time within each draw.
    firms=sorted({x["cik"] for m in months for x in m["pool"]})
    n=PROTOCOL["shuffle"]
    rng=Random(2912)
    draws={k:[] for k in ("E","F")}
    for _ in range(n):
        order={c:rng.random() for c in firms}
        totals=dict(E=0.,F=0.)
        for m,d,t,r in zip(months,decisions,period,rows):
            pool=m["pool"]
            e=d["scores"]["E"]
            js=sorted(e,key=lambda j:pool[j]["cik"])
            shuffled=sorted(js,key=lambda j:order[pool[j]["cik"]])
            new={a:e[b] for a,b in zip(js,shuffled)}
            priced={a:new[a]+(spread(d["growth"][b],pool[a]["implied"]) if b in d["growth"] else 0)
                    for a,b in zip(js,shuffled)}
            for k,values in (("E",new),("F",priced)):
                x=select(m["pairs"],values)
                delta=sum(t["legs"][b]["net"]-t["legs"][a]["net"] for a,b in x)/20
                totals[k]+=delta+r["stats"]["A"]["net"]-r["stats"]["B"]["net"]-.0024
        for k in draws:
            draws[k].append(totals[k]/len(rows))
    result={}
    for k,values in draws.items():
        observed=fmean(r["stats"][k]["net"]-r["stats"]["B"]["net"] for r in rows)
        values.sort()
        result[k]=dict(n=n,lo=values[24],hi=values[974],mean=fmean(values),actual=observed,
                       reached=sum(v>=observed-1e-10 for v in values))
    return result


def compute(plan,reviews,answers,decisions,tape):
    check(tape)
    months=plan["months"]
    old=load(DOC/"v27-offsets.json")["payload"]
    blocks={}
    annual=[]
    for h in HORIZONS:
        rows=[]
        period=tape["periods"][str(h)]
        need(len(period)==min(144,156-h),"period")
        for i,t in enumerate(period):
            m=months[i]
            held=decisions[i]["held"]
            need(len(t["legs"])==len(m["pool"]) and m["entry"]<t["exit"] and
                 all(isfinite(v["net"]) for v in t["legs"]),"coverage")
            if i+h<len(months):
                need(t["exit"]==months[i+h]["entry"],"exit")
            stats={k:measure(t,held[k],k,h) for k in ARMS}
            if i<120 and h==12:
                for k in "AB":
                    need(abs(stats[k]["net"]+BUDGET[k]/1e6-old[i][k]["net"])<1e-10,"legacy return")
            rows.append(dict(i=i,entry=m["entry"],exit=t["exit"],spy=t["spy"]["net"],held=held,stats=stats))
        blocks[str(h)]=dict(all=summarize(rows,h),nonoverlap=summarize(rows[::h],h))
        if h==12:
            annual=rows
    period=tape["periods"]["12"]
    need(annual[119]["exit"]<=annual[131]["entry"],"strict test")
    diagnostics={}
    for key,part in [("old",annual[:120]),("dec",annual[:120:12]),("extra",annual[120:]),
                     ("strict",annual[131:]),("independent",annual[131::12]),
                     ("even",annual[::2]),("odd",annual[1::2])]:
        diagnostics[key]=summarize(part,12)
    attribution=changes(annual,months,period)
    strict=diagnostics["strict"]
    test=strict["gaps"]
    ok=gate(test["FB"],changes(annual[131:],months,period)["slots"],len(annual[131::12]),
            test["FH"]["mean"],test["FC"]["mean"],sum(x["unknown"] for x in strict["arms"].values()))
    use={k:sum(r["usage"].get(k,0) for r in reviews["records"]) for k in
         ("input_tokens","cached_input_tokens","output_tokens","cache_write_input_tokens")}
    use["usd_estimate"]=((use["input_tokens"]-use["cached_input_tokens"])*8+
                         use["cached_input_tokens"]*.4+use["output_tokens"]*40)/1e6
    return dict(annual=annual,periods=blocks,windows=diagnostics,attribution=attribution,
                skill=evaluate(plan,answers,tape),placebo=placebo(months,decisions,period,annual),
                promote=ok,usage=use)
