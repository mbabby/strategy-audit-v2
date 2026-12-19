"""No settlement input, no learned weights. Higher percentile is always preferred."""
from statistics import fmean,stdev
from math import sqrt,isfinite
from bisect import bisect_left,bisect_right
from cycle26.data import SIC
from apprentice.design import digest

FACTORS=("quality","cash","value","growth","balance","momentum")


def require(ok,why):
    if not ok:
        raise ValueError("V28 "+why)


def indicators(days,spy,prices):
    require(len(days)==253 and days==sorted(set(days)),"calendar")
    returns=[]
    for d,e in zip(days[-127:-1],days[-126:]):
        if d in prices and e in prices:
            returns.append((prices[e]/prices[d]-1,spy[e]/spy[d]-1))
    m=vol=beta=None
    if days[-22] in prices and days[0] in prices:
        m=prices[days[-22]]/prices[days[0]]-1
    if len(returns)>=110:
        r,s=zip(*returns)
        vol=stdev(r)*sqrt(252)
        avg=fmean(s)
        denominator=sum((v-avg)**2 for v in s)
        if denominator>0:
            beta=sum(x*(y-avg) for x,y in returns)/denominator
    return dict(momentum=m,vol=vol,beta=beta)


def features(x,day,filing,prices):
    require(x["filed"]<day,"late filing")
    require(x["filed"]==filing["filed"] and x["cik"]==filing["cik"] and
            x["accession"]==filing["acc"] and x["link"]<day,"identity")
    y,b=filing["years"][:2]
    before=b.get("operating")
    g=(y["operating"]-before)/y["assets"] if before is not None else None
    sic=int(x["sic"][:2])
    return dict(cik=x["cik"],acc=filing["acc"],filed=x["filed"],sic=x["sic"],
        sector=SIC.get(sic,"transport" if 40<=sic<48 else "SIC"+str(sic)),
        quality=x["roc"],cash=x["history"][0]/y["earnings"],value=x["yield_fcf"],
        growth=g,balance=x["equity"],**prices)


def percentiles(values):
    vs=sorted(x for x in values if x is not None)
    require(all(isfinite(x) for x in vs),"non-finite factor")
    return [.5 if x is None or len(vs)<2 else
            (bisect_left(vs,x)+bisect_right(vs,x)-1)/(2*(len(vs)-1)) for x in values]


def allowed(a,b,mode="matched"):
    if a["cik"]==b["cik"]:
        return False
    if mode=="free":
        return True
    if a["sector"]!=b["sector"]:
        return False
    if mode=="industry":
        return True
    return all(x[k] is not None for x in (a,b) for k in ("beta","vol")) and (
        abs(a["beta"]-b["beta"])<=.25 and abs(a["vol"]-b["vol"])<=.10)


def scores(pool,drop=None):
    require(len(pool)>=20 and len({x["cik"] for x in pool})==len(pool),"pool")
    ranks=[percentiles([x[k] for x in pool]) for k in FACTORS if k!=drop]
    return [round(fmean(v),10) for v in zip(*ranks)]


def edges(pool,mode="matched"):
    return [(i,j) for i in range(20) for j in range(20,len(pool)) if allowed(pool[i],pool[j],mode)]


def candidates(pool,drop=None,mode="matched",seed=None,graph=None):
    strength=scores(pool,drop)
    graph=edges(pool,mode) if graph is None else graph
    def order(pair):
        i,j=pair
        if seed is not None:
            return digest([seed,i,j])
        return (-round(strength[j]-strength[i],10),pool[i]["sic"][:2]!=pool[j]["sic"][:2],i,j)
    picked=[]
    used=set()
    for i,j in sorted(graph,key=order):
        if i in used or j in used:
            continue
        used.update([i,j])
        picked.append([i,j])
        if len(picked)==6:
            break
    return picked


def holdings(pairs):
    out=list(range(20))
    for i,j in pairs:
        require(0<=i<20<=j and out[i]==i and j not in out,"reused slot")
        out[i]=j
    return out


def priority(pool,pairs,flags):
    s=scores(pool)
    return sorted(pairs,key=lambda v:round(s[v[0]]-s[v[1]]+
                    .1*(int(v[1] in flags)-int(v[0] in flags)),10))
