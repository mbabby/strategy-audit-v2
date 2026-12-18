"""Fixed-budget, method-blind predictions. Only the backend can score or promote proposals."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import json
from apprentice.engine import request, lock, load, MODEL
from evaluation.design import obj,checksum
from .data import RUN, PLAN, SAMPLE, OUT, GROUPS, check, need, digest, read_plan
from .policy import (CARDS, CLASSES, PATHS, ARMS, ALPHA, menu, blind, learning, brier, confirm,
                     modify, improvements, baseline, speed, auc)

BUDGET=92
CHANNELS=("scale","cost","restored")
WEIGHT=dict(type="integer",enum=list(range(1,101)))
ENUM=lambda values:dict(type="string",enum=list(values))
FORECAST=obj(dict(R=WEIGHT,M=WEIGHT,P=WEIGHT,channel=ENUM(CHANNELS)))
COMMON="""No tools. Anonymous SEC financial statements. Use only the supplied numbers, no outside lookup. Year -1 is the pre-stress fiscal year, year 0 the signal. Predict years +2 AND +3. All changes in basis points of year -1 sales, including operating earnings change. g is sales change, d operating earnings change, prior is prior operating margin. ocf, capex, gross profit and R&D divided by prior sales. Null means unavailable. peer_g and peer_d when supplied are same-period industry medians excluding this firm.
R: in EACH of +2 and +3 versus -1 sales change >= -1000bp AND operating earnings change >= -200bp. P: in EACH of +2 and +3 operating earnings change <= -300bp AND at least 200bp worse than peer median change over that horizon. M: everything else. These are observable proxies; temporary or permanent causes are not known.
"""
ASK="""For each record allocate 100 probability points to R,M,P, at least one each. Calibrate for multiclass Brier score. Also predict the +3 channel: scale if sales <90% of prior sales; otherwise cost if operating earnings change below -200bp; otherwise restored. No explanations.
"""
METHOD="""Study corrections to existing forecasts only. Choose exactly one rule from each supplied disjoint list. The rule shifts 15% of probability mass toward its suffix R,M or P, i.e. new=0.85*old+0.15*unit(target). Aim to lower mean Brier score across all firms. Prior proposals are spent. Some feedback may be missing or noisy. Examples include model probabilities [R,M,P], and label and channel when available.
sales_fall g<=-500, profit_drop d<=-200, prior_profit prior>0, prior_weak prior<=500, prior_strong prior>500, peer_pressure either peer value negative, peer_resilient neither negative. cash_positive ocf>0, cash_weak ocf<=500, investing capex>=400. earnings_lag d below peer_d by over 200, volume_lag g below peer_g by over 500, both_lag both, not_both its complement. growth_squeeze positive sales growth and negative d, severe g<=-1500 or d<=-600, r_and_d rd>0. all is unconditional.
Give a concise testable economic mechanism, a rival explanation and a falsifying observation per proposal. Cite one supporting example index from 0 to 15. Do not claim causation or reveal private reasoning. No code or names.
"""


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"))


def protocol(rows):
    root=Path(__file__).resolve().parent
    paths=list(root.glob("*.py"))+[root.parent/f for f in ("apprentice/engine.py","earning/accounts.py",
            "progress25/data.py","evaluation/design.py","apprentice/design.py","docs/v25-plan.json")]
    return dict(sample=load(SAMPLE)["sha"],code={str(p.relative_to(root.parent)):checksum(p) for p in paths},
                budget=BUDGET,model=MODEL,rounds=4,paths=PATHS,rules=menu(rows),
                arms="A industry frequency, B GPT, C GPT plus industry, D true, E rotated, F hidden",
                primary="D vs C E F equal industry Brier, pooled P vs R AUC, rounds 3/4 minus 1/2 gain",
                gate="coverage >=70%, D beats C 2%, A B E F, wins 6 sectors over C, faster all D paths & faster vs E/F, AUC >=0.65",
                confirm="one finalist per path after four rounds; >=24 effective, 0.005 Brier gain, sign p<=.05/9")


class Book:
    def __init__(self,archive=None):
        self.saved=archive
        self.records={}
        self.locks={}

    def seal(self,name,value):
        h=digest(value)
        if self.saved is None:
            lock(RUN/"locks"/(name+".json"),value)
        else:
            need(h==self.saved["locks"][name],"changed "+name)
        self.locks[name]=h

    def batch(self,name,jobs,schema):
        need(not self.records.keys()&jobs.keys() and len(self.records)+len(jobs)<=BUDGET,"request budget")
        pins={k:digest([MODEL,k,v,schema]) for k,v in jobs.items()}
        self.seal(name,pins)
        def call(k):
            path=RUN/"answers"/(k+".json")
            if self.saved is not None:
                r=self.saved["records"][k]
            elif path.exists():
                r=load(path)["payload"]
            else:
                r=dict(binding=pins[k],model=MODEL,**request(jobs[k],schema))
                lock(path,r)
                print("sealed",k,digest(r)[:12],flush=True)
            need(r["binding"]==pins[k] and r["model"]==MODEL,"response binding")
            return r
        if self.saved is None:
            with ThreadPoolExecutor(max_workers=4) as workers:
                records=list(workers.map(call,jobs))
        else:
            records=list(map(call,jobs))
        self.records.update(zip(jobs,records))
        self.seal(name+"-done",[digest(x) for x in records])
        return {k:self.records[k]["reply"] for k in jobs}



def decode(r):
    need(set(r)==set("RMP")|{"channel"} and r["channel"] in CHANNELS and
         all(type(r[c]) is int and 1<=r[c]<=100 for c in CLASSES),"weights")
    s=sum(r[c] for c in CLASSES)
    return dict(prob=[r[c]/s for c in CLASSES],channel=r["channel"])


def forecast(book,rows,test):
    jobs,groups={},{}
    n=25 if test else 20
    name="exam" if test else "discovery"
    for group in GROUPS:
        batch=[x for x in rows if x["group"]==group and (x["role"]=="test")==test]
        for i in range(0,len(batch),n):
            for arm in ("BC" if test else "C"):
                key=f"{name}-{group}-{i}-{arm}"
                part=batch[i:i+n]
                need(len(part)==n,"batch")
                guide=("Company data only.\n" if arm=="B" else
                       "Industry: "+group+". "+CARDS[group]+" Compare industry-wide stress against firm-specific pressure and weigh the alternative before forecasting.\n")
                jobs[key]=COMMON+guide+ASK+encode({f"r{j}":blind(x,arm) for j,x in enumerate(part)})
                groups[key]=part
    shape=obj({f"r{j}":FORECAST for j in range(n)})
    replies=book.batch(name,jobs,shape)
    out={}
    for key,items in groups.items():
        need(set(replies[key])==set(shape["properties"]),"missing row")
        for i,x in enumerate(items):
            out.setdefault(x["acc"],{})[key[-1]]=decode(replies[key][f"r{i}"])
    return out


def channel(x):
    g,d,_=x["outcomes"][1]
    return "scale" if g< -1000 else "cost" if d< -200 else "restored"


def training_view(rows,path):
    xs=learning(rows)
    if path[0]!="E":
        return xs
    rotated={}
    for g in GROUPS:
        group=sorted([x for x in xs if x["group"]==g],key=lambda x:digest([path[-1],x["acc"]]))
        for x,y in zip(group,group[1:]+group[:1]):
            rotated[x["acc"]]=dict(x,label=y["label"],outcomes=y["outcomes"])
    return [rotated[x["acc"]] for x in xs]


def examples(rows,forecasts,path,k):
    items=[]
    for group in GROUPS:
        xs=sorted((x for x in training_view(rows,path) if x["group"]==group),
                  key=lambda x:digest(["examples",path[-1],k,x["acc"]]))
        need(len(xs)>=3,"sparse history")
        for j,x in enumerate(xs[:2]):
            other=x
            p=forecasts[x["acc"]]["C"]["prob"]
            items.append(dict(i=len(items),group=group,**blind(x,"C"),prob=[round(v,3) for v in p],
                              label=other["label"] if path[0]!="F" else "?",
                              channel=channel(other) if path[0]!="F" else "?"))
    return items


def slots(path,k,keys,spent):
    ordered=sorted(set(keys)-set(spent),key=lambda x:digest([path[-1],k,x]))
    need(len(ordered)>=2,"no new candidates")
    return ordered[::2],ordered[1::2]


def propose(book,rows,predictions,rules):
    train=learning(rows)
    cache={}
    used={p:[] for p in PATHS}
    history={p:[] for p in PATHS}
    trace=[]
    text=dict(type="string")
    for k in range(1,5):
        jobs,allowed={},{}
        for p in PATHS:
            a,b=slots(p,k,rules,used[p])
            allowed[p]=[a,b]
            jobs[p]=COMMON+METHOD+encode(dict(first=a,second=b,history=history[p],
                                               examples=examples(rows,predictions,p,k)))
        book.seal("proposals-"+str(k),{p:digest(j) for p,j in jobs.items()})
        # Each path has a constrained schema, so neither aliases nor retries can buy extra trials.
        def fetch(p):
            def spec(keys):
                return obj(dict(rule=ENUM(keys),case=dict(type="integer",enum=list(range(16))),
                                mechanism=text,rival=text,falsifier=text))
            schema=obj(dict(first=spec(allowed[p][0]),second=spec(allowed[p][1])))
            key=f"g{k}-{p}"
            child=Book(book.saved)
            answer=child.batch(key,{key:jobs[p]},schema)[key]
            return answer,child.records,child.locks
        if book.saved is None:
            with ThreadPoolExecutor(max_workers=4) as workers:
                results=list(workers.map(fetch,PATHS))
        else:
            results=list(map(fetch,PATHS))
        for p,(answer,records,locks) in zip(PATHS,results):
            book.records.update(records)
            book.locks.update(locks)
            options=[answer["first"],answer["second"]]
            scores=[]
            for i,opt in enumerate(options):
                code=opt["rule"]
                need(code in allowed[p][i] and code not in used[p] and opt["case"] in range(16)
                     and all(opt[a].strip() for a in ("mechanism","rival","falsifier")),"rule violation")
                used[p].append(code)
                if code not in cache:
                    cache[code]=fmean(improvements(train,predictions,rules[code]))
                scores.append(cache[code])
                gain="?" if p[0]=="F" else round(fmean(improvements(training_view(rows,p),predictions,rules[code])),6)
                history[p].append(dict(rule=code,mean_error_reduction=gain))
            win=0 if scores[0]>=scores[1] else 1
            trace.append(dict(path=p,round=k,options=options,scores=scores,selected=win,rule=options[win]["rule"]))
        book.seal("generation-"+str(k),trace[-len(PATHS):])
    finalists={p:max((x for x in trace if x["path"]==p),key=lambda x:max(x["scores"]))["rule"] for p in PATHS}
    book.seal("finalists",finalists)
    independent=[x for x in rows if x["role"]=="confirm" and x["label"]]
    checks={v:confirm(improvements(independent,predictions,rules[v])) for v in sorted(set(finalists.values()))}
    accepted={p:v if checks[v]["accept"] and cache[v]>0 else None for p,v in finalists.items()}
    return dict(trace=trace,finalists=finalists,checks=checks,accepted=accepted,distinct=len(cache))


def gate(m,coverage,wins,d,e,f,roc):
    return dict(coverage=coverage>=.7,sectors=wins>=6,beats_industry=m["D"]<=.98*m["C"],
                rivals=all(m["D"]<m[a] for a in "ABEF"),faster=min(d)>0 and fmean(d)>max(e,f),
                discrimination=roc is not None and roc>=.65)


def score(rows,pred,policy,rules):
    priors=baseline(rows)
    valid=[x for x in rows if x["role"]=="test" and x["label"]]
    def mean(values):
        return fmean(fmean(v for v,x in zip(values,valid) if x["group"]==g) for g in GROUPS)
    cases=[]
    for x in valid:
        f=pred[x["acc"]]
        probs=dict(A=priors[x["group"]],B=f["B"]["prob"],C=f["C"]["prob"])
        for a in ARMS:
            variants=[modify(x,probs["C"],rules.get(policy["accepted"][p])) for p in PATHS if p[0]==a]
            probs[a]=list(map(fmean,zip(*variants)))
        cases.append(dict(acc=x["acc"],group=x["group"],label=x["label"],prob=probs,
            loss={a:brier(p,x["label"]) for a,p in probs.items()},actual_channel=channel(x),
            channels={a:f[a]["channel"] for a in "BC"}))
    arms="ABCDEF"
    overall={a:mean([v["loss"][a] for v in cases]) for a in arms}
    sectors={g:{a:fmean(v["loss"][a] for v in cases if v["group"]==g) for a in arms} for g in GROUPS}
    roc={a:auc([(x["prob"][a][2]/(x["prob"][a][0]+x["prob"][a][2]),x["label"]) for x in cases])
         for a in arms}
    shadow={r:mean(improvements(valid,pred,rules[r])) for r in sorted({t["rule"] for t in policy["trace"]})}
    curves={p:[shadow[t["rule"]] for t in policy["trace"] if t["path"]==p] for p in PATHS}
    speeds={a:[speed(curves[p]) for p in PATHS if p[0]==a] for a in ARMS}
    wins=sum(v["D"]+1e-12<v["C"] for v in sectors.values())
    gates=gate(overall,len(valid)/sum(x["role"]=="test" for x in rows),wins,speeds["D"],
               fmean(speeds["E"]),fmean(speeds["F"]),roc["D"])
    return dict(cases=cases,loss=overall,sectors=sectors,auc=roc,curves=curves,speeds=speeds,
                wins=wins,gates=gates,passed=all(gates.values()),trading=False)


def study(book):
    rows=read_plan()
    check(rows)
    plan=load(PLAN)["payload"]
    need(plan==protocol(rows),"protocol changed")
    book.seal("protocol",plan)
    forecasts=forecast(book,rows,False)
    policy=propose(book,rows,forecasts,plan["rules"])
    book.seal("confirmed",policy)
    forecasts.update(forecast(book,rows,True))
    need(len(book.records)==BUDGET,"calls")
    result=score(rows,forecasts,policy,plan["rules"])
    return dict(plan=digest(plan),policy=policy,result=result,records=book.records,locks=book.locks,
                tokens={k:sum(x["usage"][k] for x in book.records.values()) for k in ("input_tokens","output_tokens")})


def audit():
    data=load(OUT)["payload"]
    need(digest(study(Book(data)))==digest(data),"replay failed")
    return data


def run():
    need(not OUT.exists(),"already scored")
    print("release",lock(OUT,study(Book())),flush=True)


if __name__=="__main__":
    run()
