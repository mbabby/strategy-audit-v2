"""Terminal labels and execution. A sale funds SPY at the same open, with two round trips."""
from datetime import date
from bisect import bisect_left
from value.portfolio import Scorer
from .policy import need,exit_at,RULES,HORIZONS,financial


def switch(gross,benchmark,fee):
    need(gross>0 and benchmark>0 and 0<=fee<1,"gross")
    return gross*benchmark*((1-fee)/(1+fee))**2-1


def operating(x,history,day):
    nxt=[r for r in history if r["cik"]==x["cik"] and
         350<=(date.fromisoformat(r["end"])-date.fromisoformat(x["end"])).days<=380]
    if len(nxt)!=1 or nxt[0]["filed"]<=day:
        return None
    v=financial(nxt[0])
    if v["growth"] is None or v["margin"] is None:
        return None
    return dict(sales=v["growth"],margin=v["margin"],filed=nxt[0]["filed"])


def leg(scorer,i,h,s):
    v=scorer.settle(i,h,[(i,s,1.)])
    state=("unfilled" if v["missing"] else "unresolved" if v["unresolved"] else
           "merger" if v["mergers"] else "traded")
    return dict(state=state,**{k:v[k] for k in ("net","stress","loss","delay")})


def rotate(p,i,h,s,q,hold):
    d=p["months"]
    prices=p["quotes"]
    out=dict(**hold,quarter=q,executed=False)
    if q is None:
        return out
    for k in ("entry","delay"):
        start,trade,end=[d[i+t][k] for t in (0,q,h)]
        if start not in prices[s] or trade not in prices[s]:
            continue
        a=prices[s][trade][0]/prices[s][start][0]
        b=prices["SPY"][end][0]/prices["SPY"][trade][0]
        if k=="entry":
            out.update(net=switch(a,b,.001),stress=switch(a,b,.002),loss=switch(a,b,.001),
                       state="switched",executed=True,at_sale=a*.999/1.001-1,spy_leg=b*.999/1.001-1)
        else:
            out["delay"]=switch(a,b,.001)
    return out


def settle(cohorts,p,history):
    scorer=Scorer(p)
    tape=[]
    for m in cohorts:
        i=m["i"]
        pool=m["pool"]
        actual=[operating(x,history[x["cik"]],m["signal"]) for x in pool]
        names=sorted(set(m["legacy"]+[x["symbol"] for x in pool]+["SPY"]))
        periods={}
        for h in HORIZONS:
            if i+h>=len(p["months"]):
                continue
            legs={s:leg(scorer,i,h,s) for s in names}
            alternatives={}
            for s,marks in m["reviews"].items():
                valid=[x for x in marks if x["q"]<h]
                alternatives[s]={k:rotate(p,i,h,s,exit_at(valid,k),legs[s]) for k in RULES if k!="hold"}
            periods[str(h)]=dict(legs=legs,exits=alternatives,end=p["months"][i+h]["entry"])
        tape.append(dict(actual=actual,periods=periods))
    return tape
