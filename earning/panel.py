"""Build the prediction tape. No outcome or event is a condition for inclusion."""
from collections import Counter
from statistics import median
from evolution import sources,financials
from value import panel as archive,portfolio,engine
from foundation.ingest import market,packed
from . import accounts,model

N=120


def company(r,x,signal,quote,splits):
    if isinstance(x,str):
        return x
    if model.gap(r["end"],signal)>500:
        return "stale"
    y=r["years"][0]
    kind=next((k for k in ("shares","cover","basic","diluted") if y.get(k,0)>0),None)
    if not kind:
        return "shares"
    units=y[kind]
    for k in ("shares","basic","diluted","cover"):
        if k in y and not .70<=y[k]/units<=1.4:
            return "conflict"
    _,_,close,src=quote
    basis=engine.basis(src,close,units,r["end"],r["filed"],signal,splits)
    if basis is None:
        return "basis"
    price,shares=basis
    cap=price*shares
    if not .05<=cap/x["assets"]<=100:
        return "scale"
    return dict(cik=r["cik"],acc=r["acc"],name=r["name"],filed=r["filed"],end=r["end"],sic=r["sic"],
                cap=cap,units=kind,price=price,assets=x["assets"],flow=x["flow"],typical=x["typical"],
                **{k:x[k] for k in ("moat","warnings","flags","evidence")})


def annual_cash(days,cash,t):
    n=min(20,t-1)
    if n<=0:
        raise ValueError("cash history")
    return (cash[days[t-1]]/cash[days[t-1-n]])**(252/n)-1


def build(verify=False):
    annual,meta=accounts.load("annual")
    if market.sha(packed(sources.archive(False)))!=meta["payload"]["archive"]:
        raise ValueError("input drift")
    p,base=archive.load()
    with sources.connect() as db:
        membership,days,starts,splits,q,cash=archive.snapshots(db)
        codes=financials.links(db)
    if p["quotes"]!=q or cash!=p["cash"]:
        raise ValueError("V19 price mismatch")
    info={f["acc"]:model.features(f) for f in annual}
    labels=model.pairs(annual,info)
    latest={}
    index=0
    fits=[]
    months=[]
    for i,t in enumerate(starts[:N]):
        prev=p["months"][i]
        day=days[t-1]
        if day!=prev["signal"] or days[t]!=prev["entry"]:
            raise ValueError("calendar")
        if i%12==0:
            fit=model.fit(info,labels,day)
            fits.append(fit)
            print("round",i//12+1,day,fit["n"],fit["last"],flush=True)
        while index<len(annual) and annual[index]["filed"]<day:
            f=annual[index]
            if latest.get(f["cik"],{}).get("end","")<f["end"]:
                latest[f["cik"]]=f
            index+=1
        tickers=sorted(k for k,spans in membership.items() if any(a<=day<b for a,b in spans))
        ids={k:financials.issuer(codes,k,day) for k in tickers}
        counts=Counter(v[0] for v in ids.values() if v)
        skips=Counter()
        stocks={}
        for s,link in ids.items():
            if not link or counts[link[0]]!=1:
                skips["identity"]+=1
                continue
            r=latest.get(link[0])
            if not r or day not in q.get(s,{}):
                skips["inputs"]+=1
                continue
            x=info[r["acc"]]
            v=company(r,x,day,q[s][day],splits[s])
            if isinstance(v,str):
                skips[v]+=1
                continue
            ratio,trap=model.predict(fit,x)
            v.update(pred=ratio*x["assets"],risk=trap,linked=link[1])
            stocks[s]=v
        if len(stocks)+sum(skips.values())!=prev["members"] or len(stocks)<50:
            raise ValueError("coverage")
        cash_yield=annual_cash(days,cash,t)
        hurdle=max(cash_yield+.03,median(v["flow"]/v["cap"] for v in stocks.values())+.02)
        months.append(dict(signal=day,entry=prev["entry"],members=len(tickers),skips=dict(skips),
            stocks=stocks,cash_yield=cash_yield,hurdle=hurdle,old_count=len(prev["stocks"]),
            legacy=portfolio.rank_month(prev)["good"][:20]))
    accounts.freeze("predictions",dict(months=months,fits=fits),
                    dict(annual=meta["sha"],prices=base),verify)


def load():
    data,record=accounts.load("predictions")
    p,key=archive.load()
    if record["payload"]["prices"]!=key:
        raise ValueError("incorrect returns")
    return data,p,record["sha"]
