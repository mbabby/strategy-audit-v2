"""Paired, annual evaluation. Four sector sleeves carry equal capital."""
from itertools import product
from collections import Counter,defaultdict
from statistics import fmean,median
from decision27 import load,digest,DOC,MODEL
from winner30.archive import read
from expect32.exits import payout
from .evaluate import errors,rank,fuse,triggered,FRICTION
from .signals import NAMES,METHODS
from .source import PLAN,POLICY
from .study import ANSWER,tasks,check
from .validate import LABELS

REPORT=DOC/"v33-report.json"
PLAN_PIN="d76272094d112d9aec1c2e5a05d2efcefeae6c09d8af3fb2a003e62a676cd018"
ARMS=("base","plain","placebo","chain","bear","dual")
COMPARE=[("chain","plain"),("chain","placebo"),("dual","chain"),("dual","base"),("dual","spy")]


def flip(deltas):
    observed=abs(sum(deltas))
    return sum(abs(sum(x*s for x,s in zip(deltas,signs)))>=observed-1e-10
               for signs in product((-1,1),repeat=len(deltas)))/2**len(deltas)


def portfolio(ids,cases,spy):
    if len(ids)!=len(set(ids)) or not ids:
        raise ValueError("duplicate position")
    pay=[cases[i]["pay"] for i in ids]
    net=fmean(pay)-1-POLICY["annual"]
    return dict(ids=ids,net=net,drop=net-(max(pay)-spy)/len(pay),
                stripped=fmean(spy if v>=2 else v for v in pay)-1-POLICY["annual"])


def predictions(z,replies):
    if replies["model"]!=MODEL or MODEL!="gpt-6.3-astra" or digest(z)!=PLAN_PIN:
        raise ValueError("design")
    expected=set()
    by=defaultdict(lambda:defaultdict(dict))
    for j in tasks(z):
        expected.add(j["key"])
        answers=check(j,replies["answers"][j["key"]])
        for i,v in zip(j["ids"],answers):
            case=by[j["year"]][i]
            if j["lane"] in case:
                raise ValueError("duplicate")
            case[j["lane"]]=v
    if set(replies["answers"])!=expected or len(expected)!=160:
        raise ValueError("batch count")
    for year,cases in by.items():
        for case in cases.values():
            case["dual"]=fuse(case["chain"],case["bear"])
    return by


def scores(rows):
    actual=[r for r in rows if r["actual"] is not None]
    summary={}
    for arm in ("repeat","flat",*METHODS,"dual"):
        err=[errors(r["votes"][arm],r["actual"]) for r in actual]
        summary[arm]={k:fmean(x[k] for x in err) for k in err[0]}
        summary[arm]["median"]=median(x["growth"] for x in err)
    return dict(n=len(actual),total=len(rows),issuers=len({r["cik"] for r in rows}),stats=summary)


def annual(p,t,votes):
    picks={k:rank(p["sets"][k],votes) for k in NAMES}
    if p["year"]!=t["year"]:
        raise ValueError("year")
    cases={}
    for k in NAMES:
        for x in p["sets"][k]:
            i=x["cik"]
            if i in cases or x["filed"]>=p["signal"]:
                raise ValueError("invalid pool")
            y=t["actual"][str(i)]
            if y["pay"]["state"]=="unknown":
                raise ValueError("missing price")
            actual=y["future"]
            if actual and not p["signal"]<actual["end"]<actual["filed"]:
                raise ValueError("timing")
            v=dict(votes[i],repeat=dict(growth=100*x["fin"][0],margin=0,risk=50),
                   flat=dict(growth=0,margin=0,risk=50))
            tests={lane:triggered(v[lane]["test"],x["fin"],actual) if actual else None for lane in METHODS}
            cases[i]=dict(year=p["year"],sector=k,s=x["s"],cik=i,debut=x["debut"],actual=actual,
                          pay=payout(y["pay"]),votes=v,tests=tests)
    spy=t["spy"]*FRICTION
    result={}
    for k in (*NAMES,"all"):
        sectors=NAMES if k=="all" else (k,)
        result[k]={arm:portfolio([i for name in sectors for i in picks[name][arm]],cases,spy) for arm in ARMS}
        result[k]["spy"]=dict(net=spy-1)
        result[k]["equal"]=dict(net=fmean(fmean(r["pay"] for r in cases.values() if r["sector"]==name)
                                              for name in sectors)-1-POLICY["annual"])
    return dict(year=t["year"],start=p["start"],stop=t["stop"],portfolios=result),list(cases.values())


def financial(years,key):
    rows=[r["portfolios"][key] for r in years]
    stats={}
    for arm in (*ARMS,"equal","spy"):
        net=[r[arm]["net"] for r in rows]
        delta=[v-r["spy"]["net"] for v,r in zip(net,rows)]
        z=dict(mean=fmean(net),median=median(delta),wins=sum(x>0 for x in delta),
               excess=fmean(delta),late=fmean(delta[-2:]))
        if arm in ARMS:
            z.update({k:fmean(r[arm][k]-r["spy"]["net"] for r in rows) for k in ("drop","stripped")})
            z["vsEqual"]=fmean(v-r["equal"]["net"] for v,r in zip(net,rows))
        stats[arm]=z
    return stats


def paired(rows,years):
    out={}
    groups=[scores([v for v in rows if v["year"]==r["year"]])["stats"] for r in years]
    for arm,ref in COMPARE:
        delta=[t["portfolios"]["all"][arm]["net"]-t["portfolios"]["all"][ref]["net"] for t in years]
        def summary(ds):
            return dict(mean=fmean(ds),median=median(ds),wins=sum(x>0 for x in ds),flip=flip(ds))
        part=dict(net=summary(delta))
        if ref in METHODS:
            for k in ("growth","margin","brier"):
                part[k]=summary([g[ref][k]-g[arm][k] for g in groups])
        out[arm+"-"+ref]=part
    return out


def compute():
    z=read(PLAN)
    labels=read(LABELS)
    replies=load(ANSWER)["payload"]
    by=predictions(z,replies)
    if len(labels)!=10 or [p["year"] for p in z["rounds"]]!=POLICY["years"]:
        raise ValueError("schedule")
    rows,years=[],[]
    for p,t in zip(z["rounds"],labels):
        if years and years[-1]["stop"]!=p["start"]:
            raise ValueError("overlap")
        year,cases=annual(p,t,by[p["year"]])
        years.append(year)
        rows.extend(cases)
    quality={k:scores([r for r in rows if r["sector"]==k]) for k in NAMES}
    quality.update(all=scores(rows),first=scores([r for r in rows if r["debut"]]),
                   late=scores([r for r in rows if r["year"]>=2024]))
    challenge={lane:dict(n=sum(r["tests"][lane]!=None for r in rows),
                         hits=sum(r["tests"][lane] is True for r in rows),
                         mechanisms=dict(Counter(r["votes"][lane]["mechanism"] for r in rows))) for lane in METHODS}
    switches=[]
    for t in years:
        a=t["portfolios"]["all"]
        book={r["cik"]:r for r in rows if r["year"]==t["year"]}
        for name in NAMES:
            p=t["portfolios"][name]
            out=set(p["chain"]["ids"])-set(p["dual"]["ids"])
            inc=set(p["dual"]["ids"])-set(p["chain"]["ids"])
            if out:
                gain=sum(book[i]["pay"] for i in inc)-sum(book[i]["pay"] for i in out)
                switches.append(dict(year=t["year"],sector=name,out=sorted(out),added=sorted(inc),gain=gain/8))
    return dict(inputs=[digest(v) for v in (z,replies,labels)],years=years,quality=quality,
                returns={k:financial(years,k) for k in (*NAMES,"all")},paired=paired(rows,years),
                challenges=challenge,switches=switches)
