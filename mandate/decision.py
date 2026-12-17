"""Long-only monthly overlay. Every function accepts a past-only cutoff."""
from math import sqrt, ceil
from statistics import fmean, stdev
from portfolio import engine
from frontier import policy

WINDOW=48
K=16
SLICE=.25
FEE=.001
RESERVE=.0002
GROUPS=[[0,*policy.GROUPS[0]],*policy.GROUPS[1:]]
ARMS=("passive","always","mean","raw","ai","reverse","front")


def reference(pl,year):
    """Choose from the same 81 static templates as V15, before trading."""
    span=pl.span(year-4,year-1)
    if len({d[:7] for d in pl.dates[slice(*span)]})!=48:
        raise ValueError("incomplete calibration")
    scores={k:policy.score(engine.ledger(pl.p,span,pl.passive(k,span))) for k in policy.choices()}
    winner=policy.best({k:scores[k] for k in policy.frontier(scores)})
    return winner,pl.passive(winner,span)[span[0]]


def dot(w,x):
    return sum(a*b for a,b in zip(w,x))


def shift(base,target):
    return sum(abs(a-b) for a,b in zip(base,target))


def factors(pl,i):
    short=pl.features(i,63)
    long=pl.features(i,126)
    ranks=[(a["strength"]+b["strength"])/2 for a,b in zip(short,long)]
    breadth=fmean(float(x["trend"]>0) for x in long[1:])
    dispersion=stdev(x["momentum"] for x in short[1:])
    vec=[short[0]["vol"],long[0]["momentum"],breadth,dispersion,
         short[pl.p["symbols"].index("IEF")]["momentum"]]
    leaders=[]
    for j,g in enumerate(policy.GROUPS):
        leaders.append(sorted(g,key=lambda a:(-ranks[a],a))[:3 if j==0 else 1])
    return vec,leaders


def overlay(base,leaders):
    weights=[v*(1-SLICE) for v in base]
    for g,selected in zip(GROUPS,leaders):
        amount=sum(base[j] for j in g)*SLICE
        for j in selected:
            weights[j]+=amount/len(selected)
    return weights


def risk_scale(pl,i,w):
    """Lagged constant-weight risk proxy, not a guarantee on realised losses."""
    if i<253:
        raise ValueError("insufficient risk window")
    returns=[sum(a*(c[t]/c[t-1]-1) for a,c in zip(w,pl.p["close"]) if a)
             for t in range(i-252,i)]
    peak=nav=1.
    dd=0.
    for r in returns:
        nav*=1+r
        peak=max(peak,nav)
        dd=max(dd,1-nav/peak)
    risk=dict(vol=stdev(returns[-63:])*sqrt(252),drawdown=dd,
              tail=-fmean(sorted(returns)[:ceil(.05*len(returns))]))
    return min(1.,*(limit/max(1e-9,risk[k]) for k,limit in policy.LIMITS.items()))


def learn(samples,now):
    if len(samples)!=WINDOW:
        raise ValueError("require 48 complete months")
    scales=[max(1e-8,stdev(v)) for v in zip(*(s[0] for s in samples))]
    def distance(row):
        return sum(((x-y)/s)**2 for x,y,s in zip(row[0],now,scales))
    near=sorted(samples,key=distance)[:K]
    outcomes=[y for _,y in near]
    mean=fmean(y for _,y in samples)
    estimate=.75*fmean(outcomes)+.25*mean
    return dict(estimate=estimate,prior=mean,uncertainty=stdev(outcomes)/sqrt(K),
                wins=sum(v>0 for v in outcomes))


def decide(pl,i,base,month=None):
    """i is the next open, possibly len(dates) in prospective operation."""
    d=pl.dates
    starts=[j for j in range(1,i) if d[j][:7]!=d[j-1][:7]]
    # When registering during a month, exclude the incomplete month as a label.
    if month is None:
        month=d[i][:7]
    if d[i-1][:7]==month:
        ends=starts[-(WINDOW+1):]
    else:
        ends=starts[-WINDOW:]+[i]
    if len(ends)!=WINDOW+1 or ends[0]<=126:
        raise ValueError("history too short")
    samples=[]
    for a,b in zip(ends,ends[1:]):
        x,leaders=factors(pl,a)
        # At each past month, what would the same template have gained from substitution?
        gross=[col[b-1]/col[a]*intraday-1 for col,intraday in
               zip(pl.p["close"],pl.p["daily"][a][2])]
        gain=dot(overlay(base,leaders),gross)-dot(base,gross)
        samples.append((x,gain))
    vec,leaders=factors(pl,i)
    model=learn(samples,vec)
    scale=risk_scale(pl,i,base)
    passive=policy.scale(base,scale)
    active=overlay(passive,leaders)
    for k in ("estimate","prior","uncertainty"):
        model[k]*=scale
    cost=2*FEE*shift(passive,active)+RESERVE
    alt=risk_scale(pl,i,active)
    flags=dict(edge=model["estimate"]>cost,confidence=model["estimate"]>cost+.5*model["uncertainty"],
               votes=model["wins"]>K//2,risk=alt>=1-1e-10,distinct=shift(passive,active)>1e-8)
    enabled=all(flags.values())
    triggers=dict(ai=enabled,always=True,passive=False,raw=model["estimate"]>0,
                  mean=model["prior"]>cost,reverse=not enabled)
    plans={k:(active if v else passive) for k,v in triggers.items()}
    plans["front"]=base
    info=dict(cutoff=d[i-1],learn_start=d[ends[0]],learn_end=d[ends[-1]-1],
              **model,cost=cost,flags=flags,active=enabled,scale=scale,allowed=alt)
    return info,plans
