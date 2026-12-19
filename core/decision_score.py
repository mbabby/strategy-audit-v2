"""Outcome scoring is isolated from the plan and model jobs."""
import csv
from statistics import fmean
from random import Random
from math import prod
from decision27 import (CAPITAL,COSTS,MODEL,PLAN,OUT,load,need,digest,protocol,check,choose,
                        switch,panel,portfolio,PANEL,DOC)


def value(x,scenario,cost,capital):
    need(cost>=0 and capital>0,"cost")
    return x[scenario]-cost/capital


def trap(x,spy):
    if x["unresolved"] or x["missing"]:
        return None
    return x["net"]<=-.20 and x["net"]<=spy-.10


def interval(d):
    rng=Random(2701)
    vals=[]
    for _ in range(5000):
        starts=[rng.randrange(10) for _ in range(5)]
        vals.append(fmean(d[(j+k)%10] for j in starts for k in (0,1)))
    vals.sort()
    return [vals[124],vals[4874]]


def passed(diff,clean):
    need(len(diff)==10,"rounds")
    return clean and sum(v>1e-10 for v in diff)>=7 and interval(diff)[0]>0


def validate():
    p=load(PLAN)["payload"]
    a=load(OUT)["payload"]
    need(p==dict(protocol(p["months"]),pins=p["pins"]) and a["plan"]==digest(p),"protocol")
    need([m["i"] for m in p["months"]]==list(range(0,120,12)),"years")
    expected={}
    for r,m in enumerate(p["months"],1):
        check(m)
        need(m["pairs"]==choose(m["pool"]),"pairing")
        for u,pair in enumerate(m["pairs"],1):
            for z in range(2):
                k=f"r{r:02}-{u}-{z}"
                rec=a["records"][k]
                v=rec["reply"]
                need(rec["model"]==MODEL and rec["binding"]==p["pins"][k],"binding")
                need(all(v[t] in m["pool"][i]["ids"] for t,i in zip("XY",pair)) and
                     v["choice"] in ("keep","replace","unclear") and type(v["confidence"])==int
                     and 0<=v["confidence"]<=100 and all(v[w].strip() for w in ("mechanism","counter","falsifier")),"reply")
                expected[k]=v
    need(expected.keys()==a["records"].keys()==p["pins"].keys(),"batch count")
    return p["months"],expected


def decisions(r,m,replies):
    origin=[x["symbol"] for x in m["pool"]]
    held={k:origin[:20] for k in "ABC"}
    for u,(i,j) in enumerate(m["pairs"],1):
        held["B"][i]=origin[j]
        if switch(*(replies[f"r{r:02}-{u}-{z}"] for z in range(2))):
            held["C"][i]=origin[j]
    return held


def raw():
    ms,replies=validate()
    p,h=panel.load()
    need(h==PANEL,"panel")
    p["rights"]=load_protocol()["events"]
    scorer=portfolio.Scorer(p)
    ref=benchmark()
    rows=[]
    for r,m in enumerate(ms,1):
        i=m["i"]
        need(portfolio.rank_month(p["months"][i])["good"]==[x["symbol"] for x in m["pool"]],"V19 rank")
        held=decisions(r,m,replies)
        names=sorted(set(sum(held.values(),[])+["SPY"]))
        settled={s:scorer.settle(i,12,[(i,s,1.)]) for s in names}
        for arm,group in [("quality",held["A"]),("spy",["SPY"])]:
            for k in ("net","loss","delay","stress"):
                need(abs(fmean(settled[s][k] for s in group)-float(ref[i,arm][k]))<1e-10,"V19 parity")
        rows.append(settled)
    return rows


def load_protocol():
    import json
    p=json.loads((DOC/"v19-inputs.json").read_bytes())["protocol"]
    need(digest(p["payload"])==p["sha"],"V19 protocol")
    return p["payload"]


def benchmark():
    with (DOC/"v19-cohorts.csv").open() as f:
        return {(int(x["i"]),x["arm"]):x for x in csv.DictReader(f) if x["h"]=="12"}


def score(tape):
    ms,replies=validate()
    rounds=[]
    ref=benchmark()
    for r,(m,quotes) in enumerate(zip(ms,tape),1):
        held=decisions(r,m,replies)
        need(set(quotes)==set(sum(held.values(),[])+["SPY"]),"coverage")
        spy=quotes["SPY"]["net"]
        for k,x in quotes.items():
            need(x["entry"]==m["entry"] and x["exit"]==ref[m["i"],"quality"]["exit"],"clock")
        res={}
        for a,group in held.items():
            xs=[quotes[s] for s in group]
            need(len(set(group))==20,"portfolio size")
            losses=[trap(x,spy) for x in xs]
            item={key:fmean(value(x,key,COSTS[a],CAPITAL) for x in xs)
                  for key in ("net","stress","delay","loss")}
            res[a]=dict(item,before=fmean(x["net"] for x in xs),traps=losses.count(True),
                    unknown=losses.count(None),holdings=group)
        need(abs(res["A"]["before"]-float(ref[m["i"],"quality"]["net"]))<1e-10,"baseline")
        rounds.append(dict(entry=m["entry"],exit=quotes["SPY"]["exit"],spy=spy,arms=res))
    need(len(tape)==len(rounds)==10 and all(a["exit"]==b["entry"] for a,b in zip(rounds,rounds[1:])),"overlap")
    stats={}
    for a in "ABC":
        xs=[r["arms"][a] for r in rounds]
        stats[a]={k:fmean(x[k] for x in xs) for k in ("before","net","stress","delay","loss")}
        stats[a].update(traps=sum(x["traps"] for x in xs),unknown=sum(x["unknown"] for x in xs),
                        worst=min(x["net"] for x in xs))
    pairs={}
    for a,b in ("BA","CB","CA"):
        gap=[r["arms"][a]["net"]-r["arms"][b]["net"] for r in rounds]
        dropped=[]
        for r,q in zip(rounds,tape):
            for new,old in zip(r["arms"][a]["holdings"],r["arms"][b]["holdings"]):
                if new==old:
                    continue
                src,dst=q[old],q[new]
                dropped.append(dict(start=r["entry"],old=old,new=new,delta=dst["net"]-src["net"],
                         removed=trap(src,r["spy"]),added=trap(dst,r["spy"]),rebound=src["net"]>=.2))
        before=stats[a]["before"]-stats[b]["before"]
        extra=COSTS[a]-COSTS[b]
        clean=all(not stats[z]["unknown"] for z in (a,b))
        pairs[a+b]=dict(difference=fmean(gap),wins=sum(v>1e-10 for v in gap),interval=interval(gap),
            changes=dropped,fee_break_even=extra/before if before>0 else None,
            zero_research=before,double_cost=before-2*extra/CAPITAL,
            passes=passed(gap,clean) and all(stats[a][k]>stats[b][k] for k in ("stress","delay","loss")))
    ok=stats["C"]["traps"]<stats["A"]["traps"] and stats["C"]["traps"]<=stats["B"]["traps"]
    return dict(rounds=rounds,stats=stats,pairs=pairs,passed=ok and pairs["CA"]["passes"] and pairs["CB"]["passes"],
                live=False)
