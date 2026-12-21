"""Append one realization per issuer, and one total-return tape per quarter."""
from math import isfinite,prod
from .data import age,known,calendar,pct,digest
from .study import freeze,jobs,validate


def resolve(row,fs,asof):
    hits=[f for f in known(fs,asof) if 75<=age(f["end"],row["end"])<=105]
    if len(hits)>1:
        raise ValueError("ambiguous filing")
    if not hits or not hits[0]["sales"] or hits[0]["op"] is None:
        return
    f=hits[0]
    m=round(100*f["op"]/f["sales"],4)
    g=pct(f["sales"],row["priorSales"])
    return dict(end=f["end"],filed=f["filed"],acc=f.get("acc"),growth=g,margin=m,
                bad=g<0 or m<=row["priorMargin"]-2)


def gross(rows,start,stop):
    span=[(d,p,c) for d,p,c in rows if start<=d<=stop]
    if (not span or stop<=start or span[0][0]!=start or span[-1][0]!=stop
        or any(p<=0 or c<0 or not isfinite(p+c) for _,p,c in span)
        or sorted({d for d,_,_ in span})!=[d for d,_,_ in span]):
        raise ValueError("missing or unordered prices")
    return round(span[-1][1]/span[0][1]*prod(1+c/p for _,p,c in span[1:]),10)


def settle(p,fs,tape,asof):
    day=p["day"]
    labels={}
    prices={}
    for x in p["rows"]:
        s=x["symbol"]
        y=resolve(x,fs[s],asof)
        if y:
            if y["end"]<=day:
                raise ValueError("stale target")
            labels[s]=y
    dates=[d for d in calendar(tape) if day<d<asof and 75<=age(d,day)<=105]
    if dates:
        stop=dates[0]
        for s in [x["symbol"] for x in p["rows"]]+["SPY"]:
            if not {day,stop}.issubset({bar[0] for bar in tape.get(s,())}):
                return dict(day=day,labels=labels,prices={},stop=None)
            prices[s]=gross(tape[s],day,stop)
    return dict(day=day,labels=labels,prices=prices,stop=dates[0] if dates else None)


def record(folder,key,data):
    return freeze(folder/(key+".json"),data)


def update(book,snap,asof,folder,diagnostic=None):
    p=book["plan"]
    binding=digest(book)
    path=folder/("seven" if diagnostic else "main")/p["day"]
    record(path,"registration",dict(hash=binding))
    result=settle(p,snap["fs"],snap["tape"],asof)
    errors={}
    votes={j["arm"]:validate(j,book["votes"]["answers"][j["key"]]) for j in jobs(p)}
    if diagnostic:
        record(path,"controls",dict(hash=digest(diagnostic)))
        votes.update(diagnostic)
    for i,x in enumerate(p["rows"]):
        s=x["symbol"]
        if s in result["labels"]:
            y=result["labels"][s]
            errors[s]={arm:dict(growth=round(abs(v[i]["growth"]-y["growth"]),4),
                                margin=round(abs(v[i]["margin"]-y["margin"]),4),
                                brier=round((v[i]["risk"]/100-y["bad"])**2,6))
                       for arm,v in votes.items()}
            record(path,s,dict(hash=binding,outcome=y,errors=errors[s]))
    if result["prices"]:
        from .score import portfolios
        result["portfolios"]=portfolios(p,votes,result["prices"])
        record(path,"returns",dict(hash=binding,stop=result["stop"],prices=result["prices"],
                                   portfolios=result["portfolios"]))
    result.update(errors=errors,complete=bool(result["prices"]) and len(errors)==len(p["rows"]))
    return result
