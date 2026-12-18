"""Frozen correction grammar and independent paired confirmation. No generated executable code."""
from math import comb
from statistics import fmean
from .data import need, RANGES

METRICS=("sales","margin","fcf")
LIMIT=(1000,300,500)
ACTIONS=("half","zero","reverse","up","down","amplify")
WHEN=("loss","profit","rapid","slump","erosion","expansion","burn","investment","release","squeeze",
      "cash_rise","cash_fall","fcf_rise","fcf_fall","sales_up","sales_down","all")
DRIVERS=("scale_up","scale_down","cost_up","cost_down","ocf_up","ocf_down","capex_up","capex_down","unknown")
ARMS="CDE"
PATHS=3
ROUNDS=4
REPS=3
ALPHA=.05/(ROUNDS*PATHS*len(ARMS))


def triggers(f):
    s,m,c=f["prior"]
    return dict(loss=f["margin"]<0,profit=f["margin"]>=0,rapid=s>1000,slump=s<0,erosion=m<0,expansion=m>0,
                burn=f["cash"]<f["spend"],investment=f["spend"]>=500,release=f["capex_effect"]>0,
                squeeze=f["capex_effect"]<0,cash_rise=f["ocf_change"]>0,cash_fall=f["ocf_change"]<0,
                fcf_rise=c>0,fcf_fall=c<0,sales_up=s>0,sales_down=s<0,all=True)


def apply(f,raw,rules):
    v=list(raw)
    flags=triggers(f)
    for r in rules:
        if flags[r["when"]]:
            j=METRICS.index(r["metric"])
            d,l=v[j],LIMIT[j]
            new=dict(half=d/2,zero=0,reverse=-d,up=d+l/4,down=d-l/4,amplify=d*1.5)[r["action"]]
            v[j]=min(l,max(-l,round(new)))
    return [b+d for b,d in zip(f["base"],v)]


def loss(point,x):
    return fmean(abs(v-y)/s for v,y,s in zip(point,x["actual"],LIMIT))


def visible(rows,round_no):
    need(1<=round_no<=ROUNDS,"holdout forbidden")
    day=RANGES[round_no][0]+"-01"
    return [x for x in rows if x["stage"]<round_no and x["actual"] and x["reported"]<day]


def reveal(items,arm):
    need(arm in ARMS,"unknown arm")
    return [dict(x,driver="hidden" if arm=="C" else items[(i+int(arm=="E"))%len(items)]["driver"])
            for i,x in enumerate(items)]


def driver(x):
    # Largest normalized contribution across the two accounting bridges.
    k=max(range(4),key=lambda j:abs(x["bridge"][j])/(300 if j<2 else 500))
    v=x["bridge"][k]
    if abs(v)<1e-9:
        return "unknown"
    return DRIVERS[2*k+int(v<0 if k in (0,2) else v>0)]


def grade(gains):
    # Gains are paired on (filing, raw forecast repeat). A company contributes one sign.
    if not gains:
        return dict(mean=0.,rep=[0.]*REPS,n=0,wins=0,p=1.)
    means=list(map(fmean,gains))
    n=sum(abs(x)>1e-12 for x in means)
    w=sum(x>1e-12 for x in means)
    return dict(mean=fmean(means),rep=list(map(fmean,zip(*gains))),n=n,wins=w,
                p=sum(comb(n,j) for j in range(w,n+1))/2**n)


def decide(screen,confirm,base):
    a,b=grade(screen),grade(confirm)
    checks=dict(screen=a["mean"]>.005*base and a["n"]>=5 and min(a["rep"])>0,
                confirm=b["n"]>=5 and min(b["rep"])>0,adjusted=b["p"]<=ALPHA)
    return dict(screen=a,confirm=b,checks=checks,accept=all(checks.values()))


def predictions(x,raw,rules):
    return [apply(x["features"],d,rules) for d in raw[x["acc"]]]


def gains(batch,raw,parent,child):
    return [[loss(p,x)-loss(q,x) for p,q in zip(predictions(x,raw,parent),predictions(x,raw,child))]
            for x in batch]


def memory(rows,raw,k,parent,arm):
    # Sample current and earlier mistakes plus successes using only prior cohorts.
    result=[]
    for s in range(k):
        entries=[]
        for x in visible(rows,k):
            if x["stage"]!=s:
                continue
            f=x["features"]
            pp=predictions(x,raw,parent)
            err=fmean(loss(p,x) for p in pp)
            gain=loss(f["base"],x)-err
            entries.append(dict(i=x["slot"],flags=[v for v,z in triggers(f).items() if z and v!="all"],
                     rev=[round(fmean(v)-b) for v,b in zip(zip(*pp),f["base"])],
                     miss=[round(y-fmean(v)) for v,y in zip(zip(*pp),x["actual"])],
                     gain=round(gain,4),driver=driver(x)))
        entries.sort(key=lambda x:(x["gain"],x["i"]))
        n=min(8 if s==k-1 else 3,len(entries)//2)
        if n:
            picked=sorted(entries[:n]+entries[-n:],key=lambda x:x["i"])
            result.extend(dict(x,batch=s) for x in reveal(picked,arm))
    return result
