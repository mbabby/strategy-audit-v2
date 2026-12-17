"""Prior close signals, opening executions, daily self-financing account."""
from math import sqrt, ceil, isfinite
from statistics import fmean

FIXED = dict(signal="momentum", days="126", count="3", weight="equal", cadence="month",
             exposure="full", fraction="100")
CASH = dict(FIXED,fraction="0")


class Planner:
    def __init__(self,panel):
        self.p=panel
        self.dates=panel["dates"]
        self.cache={}

    def span(self,start,end):
        ii=[i for i,d in enumerate(self.dates) if start<=int(d[:4])<=end]
        if not ii or ii[0]<190:
            raise ValueError("insufficient lookback")
        return ii[0],ii[-1]+1

    def features(self,i,n):
        if (i,n) not in self.cache:
            if i<=n:
                raise ValueError("lookback")
            out=[]
            for col in self.p["close"]:
                hist=col[i-n-1:i]
                r=[b/a-1 for a,b in zip(hist,hist[1:])]
                mu=fmean(r)
                vol=max(1e-8,sqrt(fmean((x-mu)**2 for x in r)*252))
                gain=hist[-1]/hist[0]-1
                out.append(dict(momentum=gain,reversal=-gain,calm=-vol,vol=vol,
                                strength=gain/vol,breakout=hist[-1]/max(hist),
                                trend=hist[-1]/fmean(hist[1:])-1))
            self.cache[i,n]=out
        return self.cache[i,n]

    def target(self,i,rule):
        features=self.features(i,int(rule["days"]))
        order=sorted(range(1,len(features)),key=lambda k:(-features[k][rule["signal"]],k))
        chosen=order[:int(rule["count"])]
        weights={"equal":[1.]*len(chosen),"rank":list(range(len(chosen),0,-1)),
                 "inverse":[1/features[k]["vol"] for k in chosen]}[rule["weight"]]
        frac=int(rule["fraction"])/100
        market=self.features(i,126)[0]
        gate=rule["exposure"]
        if gate=="trend" and market["trend"]<=0:
            frac=0.
        if gate=="vol":
            frac*=min(1.,.12/self.features(i,21)[0]["vol"])
        if gate=="breadth":
            frac*=sum(f["trend"]>0 for f in features[1:])/(len(features)-1)
        target=[0.]*len(features)
        for k,w in zip(chosen,weights):
            target[k]=w*frac/sum(weights)
        return target

    def plan(self,rules,span):
        start,end=span
        if rules=="hold":
            return {start:[1.]+[0.]*(len(self.p["symbols"])-1)}
        if not rules:
            raise ValueError("empty portfolio")
        latest=[None]*len(rules)
        plan={}
        for i in range(start,end):
            d=self.dates[i]
            month=d[:7]!=self.dates[i-1][:7]
            changed=False
            for k,r in enumerate(rules):
                if (i==start or (month and (r["cadence"]=="month" or
                        int(d[5:7]) in (1,4,7,10)))):
                    latest[k]=self.target(i,r)
                    changed=True
            if changed:
                plan[i]=[fmean(v) for v in zip(*latest)]
        return plan


def rebalance(assets,cash,w,rate):
    if (len(w)!=len(assets) or not all(isfinite(x) and x>=0 for x in w)
            or sum(w)>1+1e-12 or not 0<=rate<.1):
        raise ValueError("invalid weights or costs")
    wealth=sum(assets)+cash
    post=wealth
    for _ in range(16):
        turnover=sum(abs(x*post-y) for x,y in zip(w,assets))
        new=wealth-turnover*rate
        if abs(new-post)<1e-14*wealth:
            post=new
            break
        post=new
    target=[x*post for x in w]
    traded=sum(abs(x-y) for x,y in zip(target,assets))
    balance=wealth-sum(target)-traded*rate
    if balance < -1e-11*wealth:
        raise ArithmeticError("negative cash")
    return target,max(balance,0.),traded


def ledger(p,span,plan,bps=10,lag=0,cash_on=True,detail=False):
    start,end=span
    n=len(p["symbols"])
    assets,cash,nav=[0.]*n,1.,1.
    out=[]
    for i in range(start,end):
        d,overnight,intraday,rf=p["daily"][i]
        opening=[x*r for x,r in zip(assets,overnight)]
        cash*=1+(rf if cash_on and i>start else 0.)
        traded=0.
        target=plan.get(i-lag) if i-lag>=start else None
        if target is not None:
            assets,cash,traded=rebalance(opening,cash,target,bps/10000)
        else:
            assets=opening
        assets=[x*r for x,r in zip(assets,intraday)]
        last=nav
        nav=sum(assets)+cash
        if not isfinite(nav) or nav<=0:
            raise ValueError("invalid net value")
        row=dict(day=d,nav=nav,r=nav/last-1,rf=rf if i>start else 0.,
                 exposure=sum(assets)/nav,turnover=traded/last,fee=traded*bps/10000)
        if detail:
            row.update(cash=cash,positions=assets,target=target)
        out.append(row)
    return out


def annual(rows):
    return rows[-1]["nav"]**(252/len(rows))-1


def risk(rows):
    peak=1.
    underwater=duration=recovered=0
    dd=0.
    for r in rows:
        nav=r["nav"]
        if nav>=peak:
            peak=nav
            recovered=max(recovered,underwater)
            underwater=0
        else:
            underwater+=1
            duration=max(duration,underwater)
            dd=max(dd,1-nav/peak)
    changes=sorted(r["r"] for r in rows)
    return dict(cagr=annual(rows),drawdown=dd,tail=-fmean(changes[:ceil(len(rows)*.05)]),
                underwater=duration,recovered=recovered,ongoing=underwater)


def metrics(rows,bench):
    if not rows or len(rows)!=len(bench) or any(r["day"]!=b["day"] for r,b in zip(rows,bench)):
        raise ValueError("misaligned benchmark")
    r=[v["r"] for v in rows]
    bf=[v["r"]-v["rf"] for v in bench]
    excess=[v["r"]-v["rf"] for v in rows]
    active=[x-y for x,y in zip(excess,bf)]
    def std(x):
        mean=fmean(x)
        return sqrt(fmean((v-mean)**2 for v in x))
    def ratio(x,y):
        return x/y if y>1e-12 else None
    fmean_b=fmean(bf)
    beta=ratio(fmean((x-fmean_b)*y for x,y in zip(bf,excess)),std(bf)**2)
    out=risk(rows)
    gains=sum(v for v in r if v>0)
    losses=-sum(v for v in r if v<0)
    wins=sum(x>0 for x in r)
    defeats=sum(x<0 for x in r)
    out.update(days=len(r),total=rows[-1]["nav"]-1,vol=std(r)*sqrt(252),
          sharpe=ratio(fmean(excess)*sqrt(252),std(excess)),
          sortino=ratio(fmean(excess)*sqrt(252),sqrt(fmean(min(0.,v)**2 for v in excess))),
          calmar=ratio(out["cagr"],out["drawdown"]),beta=beta,
          alpha=252*(fmean(excess)-beta*fmean(bf)) if beta is not None else None,
          ir=ratio(fmean(active)*sqrt(252),std(active)),edge=annual(rows)-annual(bench),
          win_rate=wins/len(r),payoff=ratio(gains*defeats,losses*wins),
          exposure=fmean(v["exposure"] for v in rows),turnover=fmean(v["turnover"] for v in rows)*252,
          fees=sum(v["fee"] for v in rows),worst=min(r))
    return out
