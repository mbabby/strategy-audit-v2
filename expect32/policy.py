"""Pure, dated signal construction and valuation. No inference or file access."""
from statistics import fmean
from math import isfinite
from compound31.rules import days
from value.engine import cashflow

EXCLUDED={1045810}
LANES=("cash","sector","price")
TERMINAL=.03
BUDGET=.0228
POLICY=dict(years=list(range(2015,2024)),horizons=[1,3,5],excluded=sorted(EXCLUDED),
            primary="3y price-aware score minus mechanical DCF and SPY",
            unique="first selection in time order",slotsPerSize=4,candidatesPerSize=16,
            friction=.001,budget=BUDGET,discount=[.08,.10,.12],terminal=TERMINAL,
            stress="replace best or all >= 3x/3y, 5x/5y, 2x/1y with SPY; no re-ranking",
            missing="zero and par",yearsOfCash=3,lanes=list(LANES))


def value(ratio,yld,rate=.10):
    if not 0<yld or rate<=TERMINAL or not all(map(isfinite,(ratio,yld,rate))):
        raise ValueError("DCF inputs")
    if ratio<=0:
        return 0.
    q=ratio**(1/3)/(1+rate)
    return yld*(q+q*q+q**3*(1+(1+TERMINAL)/(rate-TERMINAL)))


def hurdle(yld,rate=.10):
    low,high=0.,1.
    while value(high,yld,rate)<1:
        high*=2
    for _ in range(60):
        mid=(low+high)/2
        if value(mid,yld,rate)<1:
            low=mid
        else:
            high=mid
    return high


def target(history,acc):
    base=next(f for f in history if f["acc"]==acc)
    next3=sorted((f for f in history if f["cik"]==base["cik"] and f["end"]>base["end"]
                  and f["filed"]>base["filed"]),key=lambda f:f["end"])[:3]
    if len(next3)!=3:
        return
    scale=1.
    ratios=[]
    origin=cashflow(base["years"][0])
    if not origin or origin<0:
        return
    for a,b in zip([base]+next3,next3):
        if not 345<=days(b["end"],a["end"])<=385 or a["filed"]>=b["filed"]:
            return
        # Both diluted denominators in the same report share one split basis.
        now,prior=b["years"][:2]
        if min(now.get("diluted",0),prior.get("diluted",0))<=0 or cashflow(now) is None:
            return
        scale*=prior["diluted"]/now["diluted"]
        ratios.append(round(cashflow(now)/origin*scale,6))
    return dict(ratio=ratios[-1],path=ratios,acc=[f["acc"] for f in next3],filed=next3[-1]["filed"])


def ranked(pool,metric,n):
    result=[]
    for small in (True,False):
        bucket=[x for x in pool if (x["cap"]<10000)==small]
        result+=sorted(bucket,key=lambda x:(-metric(x),x["cik"]))[:n]
    if len({x["cik"] for x in result})!=2*n:
        raise ValueError("insufficient distinct candidates")
    return result


def select(pool,used):
    return ranked([x for x in pool if x["cik"] not in used|EXCLUDED],lambda x:x["compound"],16)


def choose(pool,metric):
    return ranked(pool,metric,4)


def card(x,lane):
    return [x[k] for k in ("core","context","price")[:LANES.index(lane)+1]]


def assess(pay,spy,h,stress="hold"):
    values=list(pay)
    if stress=="tail":
        values=[spy if v>=max(h,2) else v for v in values]
    elif stress=="top":
        values[values.index(max(values))]=spy
    elif stress!="hold":
        raise ValueError(stress)
    return fmean(values)-1-h*BUDGET
