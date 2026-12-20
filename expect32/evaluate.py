"""Offline re-ranking, per-share scoring, and symmetric tail replacement."""
from statistics import median,fmean
from collections import defaultdict,Counter
from random import Random
from decision27 import DOC,MODEL,load,digest
from winner30.archive import read
from compound31.rights import apply,RIGHTS
from compound31.study import FRICTION,jobs
from .policy import POLICY,LANES,choose,assess,hurdle,value,BUDGET,EXCLUDED
from .inputs import PLAN,panel
from .study import tasks,ANSWERS,check
from .exits import TAPE,payout

REPORT=DOC/"v32-report.json"
PLAN_PIN="6b06da1bc98648dc9d980d7fde0605f1c574118abfc8a62f1b3eac4ac45a5dd1"


def mechanical(x):
    c=x["core"]
    return max(0,median([1.,c[8],c[9]]))*(1+max(-.10,min(.10,c[4]/2)))**3


def compare(returns,base,h):
    gaps=[x-y for x,y in zip(returns,base)]
    return dict(mean=fmean(gaps),wins=sum(x>0 for x in gaps),median=median(gaps),
                late=fmean(gaps[-3:]),disjoint=gaps[::h])


def predictions(rounds):
    z=load(ANSWERS)["payload"]
    if z["model"]!=MODEL or MODEL!="gpt-6.3-astra":
        raise ValueError("model")
    replies=z["answers"]
    seen=set()
    by=defaultdict(dict)
    for j in tasks(rounds):
        seen.add(j["key"])
        vals=check(j,replies[j["key"]])
        for i,v in zip(j["ids"],vals):
            if j["lane"] in by[i] or i in EXCLUDED:
                raise ValueError("duplicate issuer")
            by[i][j["lane"]]=v
    if seen!=set(replies) or len(by)!=288:
        raise ValueError("incomplete replay")
    return by


def ordered(pool,by):
    def gap(x,lane,rate=.10):
        f=by[x["cik"]][lane]["fcf"]/100
        return value(f,x["price"][0],rate)
    arms=dict(quality=lambda x:x["compound"],full=lambda x:x["full"],cheap=lambda x:x["price"][0],
              mechanical=lambda x:value(mechanical(x),x["price"][0]),
              cashDCF=lambda x:gap(x,"cash"),sectorDCF=lambda x:gap(x,"sector"),
              qualityGPT=lambda x:by[x["cik"]]["sector"]["quality"],
              direct=lambda x:by[x["cik"]]["price"]["investment"],
              pricedDCF=lambda x:gap(x,"price"),low=lambda x:gap(x,"sector",.08),
              high=lambda x:gap(x,"sector",.12))
    return {k:[x["cik"] for x in choose(pool,fn)] for k,fn in arms.items()}


def performance(p,r,h,orders):
    t=p["outcomes"][str(h)]
    rows=t["rows"]
    spy=t["spy"]*FRICTION
    results={}
    for k,ids in orders.items():
        quotes=[rows[str(i)] for i in ids]
        pay=[payout(q) for q in quotes]
        results[k]=dict(ids=ids,pay=pay,unknown=sum(q["state"]=="unknown" for q in quotes),
                        hold=assess(pay,spy,h),top=assess(pay,spy,h,"top"),
                        tail=assess(pay,spy,h,"tail"),flat=assess([payout(q,True) for q in quotes],spy,h))
    return dict(year=p["year"],spy=spy-1,arms=results)


def aggregate(rows,h):
    spy=[r["spy"] for r in rows]
    stats={}
    for k in rows[0]["arms"]:
        values=[r["arms"][k] for r in rows]
        v=[x["hold"] for x in values]
        effects=[((pay-1-row["spy"])/len(g["pay"])/len(rows),i) for row,g in zip(rows,values)
                 for i,pay in zip(g["ids"],g["pay"])]
        best,i=max(effects)
        stats[k]=dict(net=fmean(v),vsSpy=compare(v,spy,h),unknown=sum(g["unknown"] for g in values),
                      best=i,withoutBest=fmean(v)-best-fmean(spy),
                      vsRule=compare(v,[r["arms"]["mechanical"]["hold"] for r in rows],h),
                      tailVsRule=fmean(g["tail"]-r["arms"]["mechanical"]["tail"] for g,r in zip(values,rows)),
                      **{m:fmean(g[m] for g in values)-fmean(spy) for m in ("tail","top","flat")})
    return dict(spy=fmean(spy),rounds=rows,stats=stats)


def diagnostic(rows):
    # Future financial statements are used only here, outside the investable sort.
    good=[v for v in rows if v["actual"] is not None]
    out={}
    for method in ("flat","mechanical",*LANES):
        errors=[abs(v[method]-v["actual"]) for v in good]
        positives=[v for v in good if v["actual"]>v["required"]]
        negatives=[v for v in good if v["actual"]<=v["required"]]
        tp=sum(v[method]>v["required"] for v in positives)
        tn=sum(v[method]<=v["required"] for v in negatives)
        out[method]=dict(mae=fmean(errors),med=median(errors),correct=tp+tn,
                         truePositive=tp,trueNegative=tn,n=len(good),positives=len(positives),
                         balanced=.5*(tp/len(positives)+tn/len(negatives)) if positives and negatives else None)
    return out


def placebo(ps,rounds,stats,h):
    # Size-balanced random selections from identical candidates on fixed historical paths.
    rng=Random(3200+h)
    pools=[]
    for p,r in zip(ps,rounds):
        if str(h) not in p["outcomes"]:
            continue
        t=p["outcomes"][str(h)]
        pools.extend([[payout(t["rows"][str(x["cik"])]) for x in r["pool"]
                       if (x["cap"]<10000)==small] for small in (True,False)])
    sims=[sum(sum(rng.sample(bucket,4)) for bucket in pools)/(4*len(pools))-1-h*BUDGET
          for _ in range(10000)]
    return {k:sum(v>=stats[k]["net"] for v in sims) for k in ("direct","mechanical","sectorDCF")}


def compute():
    plan=read(PLAN)
    if digest(plan)!=PLAN_PIN or plan["policy"]!=POLICY:
        raise ValueError("design")
    rounds=plan["rounds"]
    by=predictions(rounds)
    orders=[ordered(r["pool"],by) for r in rounds]
    data=read(TAPE)
    ps=panel()
    old={i for job in jobs(ps) for pair in job[1] for i in pair}
    apply(ps,read(RIGHTS))
    before=Counter()
    inside=Counter()
    for p,r in zip(ps,rounds):
        for h,t in p["outcomes"].items():
            before[h]+=sum(v["state"]=="unknown" for v in t["rows"].values())
            inside[h]+=sum(t["rows"][str(x["cik"])]["state"]=="unknown" for x in r["pool"])
    apply(ps,data["changes"])
    results={}
    for h in POLICY["horizons"]:
        rows=[performance(p,r,h,o) for p,r,o in zip(ps,rounds,orders) if str(h) in p["outcomes"]]
        result=aggregate(rows,h)
        result["random"]=placebo(ps,rounds,result["stats"],h)
        results[str(h)]=result
    audit=[]
    for p,r in zip(ps,rounds):
        t=p["outcomes"]["3"]
        for x in r["pool"]:
            i=x["cik"]
            vote=by[i]
            y=data["actual"][str(i)]
            pay=payout(t["rows"][str(i)])
            audit.append(dict(year=p["year"],cik=i,s=x["s"],old=i in old,group=x["group"],
                        flat=1.,mechanical=mechanical(x),required=hurdle(x["price"][0]),
                        actual=y["ratio"] if y else None,quality=vote["sector"]["quality"],
                        invested=vote["price"]["investment"],pay=pay,spy=t["spy"]*FRICTION,
                        durable=(min(y["path"])>0 and y["ratio"]>1) if y else None,
                        **{l:vote[l]["fcf"]/100 for l in LANES}))
    buckets={}
    for name,subset in dict(all=audit,unseen=[x for x in audit if not x["old"]],
                            matured=[x for x in audit if x["year"]<=2022]).items():
        buckets[name]=diagnostic(subset)
    for q in (True,False):
        for b in (True,False):
            group=[v for v in audit if (v["quality"]>=60)==q and (v["invested"]>=50)==b]
            known=[v for v in group if v["actual"] is not None]
            buckets[str(int(q))+str(int(b))]=dict(n=len(group),observed=len(known),
                    durable=sum(v["durable"] for v in known),
                    excess=fmean(v["pay"]-v["spy"] for v in group)-3*BUDGET if group else None)
    return dict(inputs=[digest(z) for z in (plan,load(ANSWERS)["payload"],data)],
                unresolved=dict(all=dict(before),candidate=dict(inside),
                    repaired=dict(Counter(v["h"] for v in data["changes"]))),
                returns=results,cash=buckets,decisions=audit)
