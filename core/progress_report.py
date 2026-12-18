"""Read-only post-study diagnostics. These cannot change a policy or any promotion."""
from collections import Counter
from math import comb
from statistics import fmean
from random import Random
import json
from progress_quality import review
from progress25.data import PLAN, OUT, RANGES, build, packet, need, digest
from progress25.methods import (visible, driver, triggers, gains, grade, predictions, memory,
                                loss, ARMS, ALPHA, METRICS, LIMIT)
from progress25.study import Book, WIDTH, load, audit, predict, run, REPS

PLAN_ID="55e70f2a864fa7980ef28d9622baefeff667790570833024f54f2ba94aa5748c"
ARCHIVE_ID="6c43bb3b0e0d0463488cb93ad8e1ce366d943791c61fc4c197545a5330ba5579"


def prefix_check(rows,k,extract=packet):
    # Same-date data should be invariant to deleting future outcomes, including the signal's own label.
    day=RANGES[k][0]+"-01"
    cut=[]
    for x in rows:
        if x["stage"]>k:
            continue
        if x["stage"]==k or not x["reported"] or x["reported"]>=day:
            x=dict(x,reported=None,target=None,after=None,actual=None,bridge=None)
        cut.append(x)
    before=[extract(x) for x in rows if x["stage"]<=k]
    need(before==[extract(x) for x in cut],"future label in signal")
    if k<=4:
        need(visible(rows,k)==visible(cut,k),"future label in memory")
    return len([x for x in cut if x["stage"]==k])


def mechanism(rows,rule):
    labels=[driver(x) for x in rows if x["actual"] and triggers(x["features"])[rule["when"]]]
    named=rule["mechanism"]!="unknown"
    hits=labels.count(rule["mechanism"]) if named else 0
    return dict(n=len(labels),hits=hits,rate=hits/len(labels) if named and labels else None,
                distribution=dict(Counter(labels)))


def signature(rule):
    # Two names in the sealed grammar encode identical negative sales growth.
    when=rule["when"] if rule["when"]!="slump" else "sales_down"
    return (rule.get("metric"),when,rule.get("action"))


def channel_review(held,trace,dev=None):
    """Descriptive, not independent observations: one issuer may match several proposed rules."""
    hits=n=naive=available=0
    distinct=set()
    for t in trace:
        if t["chosen"] is None:
            continue
        rule=t["options"][t["chosen"]]
        distinct.add(signature(rule))
        if rule["mechanism"]=="unknown":
            continue
        stats=mechanism(held,rule)
        n+=stats["n"]
        hits+=stats["hits"]
        if dev:
            prior=Counter(driver(x) for x in visible(dev,t["round"]) if triggers(x["features"])[rule["when"]])
            if prior:
                most=sorted(prior,key=lambda x:(-prior[x],x))[0]
                available+=stats["n"]
                naive+=stats["distribution"].get(most,0)
    return dict(hits=hits,n=n,rate=hits/n if n else None,unique=len(distinct),
                prior_hits=naive,prior_n=available,prior_rate=naive/available if available else None)


def one_shot(trials):
    """A diagnostic reusing the same fixed candidate pool, without updating future parents."""
    chosen=improved=harmed=0
    for left,right,_,_ in trials:
        score=[fmean(z[0] for z in changes) for changes in left]
        if max(score)>1e-12:
            chosen+=1
            delta=grade(right[score.index(max(score))])["mean"]
            improved+=delta>1e-12
            harmed+=delta< -1e-12
    return dict(chosen=chosen,improved=improved,harmed=harmed,tied=chosen-improved-harmed)


def stress(trials,draws=1024):
    """Conditional sign-flip stress, fixed proposals. Share one sign per issuer across paths and repeats."""
    rng=Random(2501)
    naive=strict=screened=confirmed=0
    for _ in range(draws):
        flips={}
        flags=[False]*4
        for item in trials:
            left,right,base=item[:3]
            k=item[3] if len(item)>3 else 0
            if k not in flips:
                flips[k]=[[rng.choice((-1,1)) for _ in group[0]] for group in (left,right)]
            def flip(rows,side):
                return [[s*d for d in line] for s,line in zip(flips[k][side],rows)]
            screen=[flip(r,0) for r in left]
            if any(sum(row[0] for row in g)>1e-12 for g in screen):
                flags[0]=True
            avg=[sum(map(sum,g))/(3*len(g)) for g in screen]
            best=avg.index(max(avg))
            if avg[best]<=.005*base or flags[1]:
                continue
            a=screen[best]
            if min(map(sum,zip(*a)))<=0 or sum(abs(sum(z))>3e-12 for z in a)<5:
                continue
            flags[2]=True
            b=flip(right[best],1)
            signs=[sum(z) for z in b if abs(sum(z))>3e-12]
            n,w=len(signs),sum(v>0 for v in signs)
            if n>=5 and min(map(sum,zip(*b)))>0:
                flags[3]=True
                if sum(comb(n,i) for i in range(w,n+1))/2**n<=ALPHA:
                    flags[1]=True
        naive+=flags[0]
        strict+=flags[1]
        screened+=flags[2]
        confirmed+=flags[3]
    return dict(draws=draws,naive=naive,screen=screened,confirmation=confirmed,strict=strict,seed=2501)


def trials(rows,raw,trace):
    experiments=[]
    for t in trace:
        k=t["round"]
        ready=[x for x in rows if x["stage"]==k and x["actual"] and x["reported"]<RANGES[k+1][0]+"-01"]
        a,b=([x for x in ready if (x["slot"]<24)==flag] for flag in (True,False))
        par=t["parent"]
        children=[par+[r] for r,v in zip(t["options"],t["screen_scores"]) if v is not None]
        if not children:
            continue
        base=fmean(loss(p,x) for x in a for p in predictions(x,raw,par))
        experiments.append(([gains(a,raw,par,c) for c in children],[gains(b,raw,par,c) for c in children],base,k))
    return experiments


def verified():
    p=load(PLAN)
    need(p["sha"]==PLAN_ID and load(OUT)["sha"]==ARCHIVE_ID,"unrecognized release")
    data=audit()
    rows=p["payload"]["rows"]
    book=Book(data)
    raw=predict(book,rows[:240],"dev")
    raw.update(predict(book,rows[240:],"exam"))
    return rows,raw,data


def card(x,raw):
    return dict(**x,channel=driver(x) if x["actual"] else None,
                predicted=predictions(x,raw,[]),adjustments=raw[x["acc"]])


def dashboard(bundle=None):
    rows,raw,data=bundle or verified()
    r=data["result"]
    held=rows[240:]
    quality=review((rows,raw,data))
    trace=[]
    for t in r["trace"]:
        options=[dict(**rule,diagnosis=mechanism(held,rule)) for rule in t["options"]]
        trace.append(dict(**{k:v for k,v in t.items() if k!="options"},options=options,
                          shadow=r["shadow"][t["path"]][t["round"]-1]))
    learning={}
    for a in ARMS:
        paths=[p for p in r["shadow"] if p.startswith(a)]
        trials_a=[t for t in trace if t["arm"]==a]
        learning[a]=dict(mechanisms=channel_review(held,trials_a,rows[:240]),curve=list(map(fmean,zip(*(r["shadow"][p] for p in paths)))),
                         speed=fmean(r["speed"][p] for p in paths),
                         positive=sum(r["speed"][p]>0 for p in paths),
                         first=[next((i+1 for i,g in enumerate(r["shadow"][p]) if g>0),None) for p in paths],
                         stages=[sum(t["checks"]["screen"] and (n==0 or t["checks"]["confirm"]) and
                                     (n<2 or t["checks"]["adjusted"]) for t in trials_a) for n in range(3)])
    unique={signature(opt) for t in trace for opt in t["options"]}
    return dict(**{k:v for k,v in r.items() if k not in ("trace","cases")},trace=trace,unique=len(unique),
                quality=quality,issuers=[card(x,raw) for x in held],learning=learning,tokens=data["tokens"],
                calls=len(data["records"]),alpha=ALPHA)


def example_log(rows,raw,t):
    k=t["round"]
    records=memory(rows,raw,k,t["parent"],t["arm"])
    out=[]
    for item in records:
        x=rows[item["batch"]*48+item["i"]]
        out.append(dict(visible=item,acc=x["acc"],reported=x["reported"],true_driver=driver(x),
                        bridge=x["bridge"],actual=x["actual"]))
    return out


def shadow_check(bundle,exclude):
    """Post-hoc sensitivity only. Never re-fit or select on this filtered population."""
    rows,raw,data=bundle
    groups=[[x for x in rows if x["stage"]==s and x["actual"] and x["acc"] not in exclude]
            for s in range(5,10)]
    return [fmean(fmean(grade(gains(group,raw,[],t["child"]))["mean"] for group in groups)
                  for t in data["result"]["trace"] if t["arm"]=="D" and t["round"]==k)
            for k in range(1,5)]


def command(args):
    if args.task=="infer":
        need(load(PLAN)["sha"]==PLAN_ID,"unknown plan")
        return run()
    bundle=verified()
    rows,raw,data=bundle
    r=data["result"]
    if args.task=="quality":
        result=review(bundle)
        result["shadow_D"]={key:shadow_check(bundle,exclude) for key,exclude in (
            ("drop_max",{result["max_case"]}),("clear",set(result["flags"])),
            ("both",set(result["flags"])|{result["max_case"]}))}
    elif args.task=="inspect":
        x=next((x for x in rows if x["acc"]==args.acc),None)
        if not x:
            raise SystemExit("请用 --acc 指定申报编号")
        result=dict(**card(x,raw),conflicts=review(bundle)["flags"].get(x["acc"],{}))
    elif args.task=="trace":
        t=next(t for t in r["trace"] if t["round"]==args.round and t["path"]==args.path)
        result=dict(step=t,sources=example_log(rows,raw,t))
    elif args.task=="stress":
        panel=trials(rows,raw,r["trace"])
        result=dict(randomization=stress(panel),one_shot=one_shot(panel),
                    cannot_pass=sum(2**(-t["confirm"]["n"])>ALPHA for t in r["trace"]))
    elif args.task=="export":
        result=dashboard(bundle)
    else:
        need(sum(prefix_check(rows,k) for k in range(1,10))==432,"prefix mismatch")
        if args.task=="verify":
            need(build()==rows,"SEC data mismatch")
            review(bundle,True)
        d=dashboard(bundle)
        result={k:d[k] for k in ("loss","n","wins","learning","passed","gates","calls","tokens")}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
