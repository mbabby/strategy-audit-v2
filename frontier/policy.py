"""Only information through the previous close is used to form targets."""
from math import sqrt
from statistics import fmean
from portfolio import engine
from .data import BUCKETS, ETF

LIMITS={"vol":.12,"drawdown":.20,"tail":.018}
SKILLS=("allocation","selection","timing","sizing")
SPACE=dict(allocation=("equal","tilt","rotate","inverse","balanced"),
           selection=("momentum","calm","reversal","breakout","strength"),
           breadth=("one","half","all"),days=("63","126","189"),
           timing=("always","trend","breadth","local"),
           sizing=("60","80","100","target8","target10","target12"))
GROUPS=[[ETF.index(s) for s in bucket.split()] for bucket in BUCKETS]
BASKETS={"SPY":{"SPY":1.},"6040":{"SPY":.6,"IEF":.4},
         "global":{"SPY":.35,"EFA":.15,"EEM":.1,"IEF":.4},
         "permanent":{"SPY":.25,"TLT":.25,"GLD":.25,"TIP":.25},
         "growth":{"SPY":.55,"EFA":.15,"TLT":.2,"GLD":.1},
         "defensive":{"SPY":.2,"IEF":.5,"TIP":.2,"GLD":.1},
         "real":{"SPY":.3,"IEF":.3,"GLD":.2,"DBC":.2},
         "class":{ETF[j]:.25/len(g) for g in GROUPS for j in g}}


def normalize(w):
    return [x/sum(w) for x in w]


def scale(w,k):
    return [x*k for x in w]


def choices():
    return {"cash":("SPY",0),**{f"{k}-{x}":(k,x) for k in BASKETS for x in range(10,101,10)}}


def score(rows):
    changes=[x["r"] for x in rows]
    mu=fmean(changes)
    return dict(**engine.risk(rows),vol=sqrt(fmean((x-mu)**2 for x in changes)*252))


def feasible(m):
    return all(m[k]<=lim for k,lim in LIMITS.items())


def frontier(scores):
    def cost(m):
        return (-m["cagr"],*(m[k] for k in LIMITS))
    values={k:cost(m) for k,m in scores.items()}
    return sorted(k for k,v in values.items() if not any(
        u!=v and all(a<=b for a,b in zip(u,v)) for u in values.values()))


def best(scores):
    pool=[k for k,m in scores.items() if feasible(m)]
    if not pool:
        raise ValueError("no feasible candidate")
    return min(pool,key=lambda k:(-scores[k]["cagr"],scores[k]["drawdown"],k))


def nearest(scores,ai):
    def distance(k):
        m=scores[k]
        return sum(((m[v]-ai[v])/cap)**2 for v,cap in LIMITS.items()),-m["cagr"],k
    return min((k for k in frontier(scores) if feasible(scores[k])),key=distance)


class Planner(engine.Planner):
    def dates_for(self,span):
        return [i for i in range(*span) if i==span[0] or self.dates[i][:7]!=self.dates[i-1][:7]]

    def passive(self,key,span):
        name,pct=choices()[key]
        weights=[BASKETS[name].get(s,0.)*pct/100 for s in ETF]
        return {i:weights for i in self.dates_for(span)}

    def size(self,i,w,sizing,spot):
        if not sizing.startswith("target"):
            return int(sizing)/100
        returns=[sum(x*(col[t]/col[t-1]-1) for x,col in zip(w,self.p["close"]) if x)
                 for t in range(i-63,i)]
        mu=fmean(returns)
        vol=sqrt(fmean((x-mu)**2 for x in returns)*(365 if spot else 252))
        return min(1.,int(sizing[6:])/100/max(vol,1e-8))

    def target_for(self,i,r,mask=15,spot=False):
        groups=[[0,1]] if spot else GROUPS
        f=self.features(i,int(r["days"]))
        mode=r["allocation"] if mask&1 else "equal"
        strength=[fmean(f[j]["strength"] for j in g) for g in groups]
        rank=sorted(range(len(groups)),key=lambda a:-strength[a])
        a=[1.]*len(groups)
        if not spot:
            if mode=="tilt":
                a=[4-rank.index(k) for k in range(4)]
            if mode=="rotate":
                a=[float(k in rank[:2]) for k in range(4)]
            if mode=="inverse":
                a=[1/fmean(f[j]["vol"] for j in g) for g in groups]
            if mode=="balanced":
                a=[.4,.2,.3,.1]
        w=[0.]*len(f)
        for g,b in zip(groups,normalize(a)):
            chosen=g
            if mask&2 and r["breadth"]!="all":
                n=1 if r["breadth"]=="one" else (len(g)+1)//2
                chosen=sorted(g,key=lambda j:-f[j][r["selection"]])[:n]
            for j in chosen:
                w[j]=b/len(chosen)
        w=scale(w,self.size(i,w,r["sizing"] if mask&8 else "80",spot))
        if mask&4:
            gate=r["timing"]
            if gate=="trend" and f[0]["trend"]<=0:
                w=scale(w,.5)
            if gate=="breadth":
                w=scale(w,fmean(float(f[j]["trend"]>0) for g in groups for j in g))
            if gate=="local":
                w=[x if f[j]["trend"]>0 else 0. for j,x in enumerate(w)]
        return w

    def manager(self,r,span,mask=15,spot=False):
        # Spot has no overnight close-to-open gap. Leave one full UTC day for execution.
        return {i+int(spot):self.target_for(i,r,mask,spot)
                for i in self.dates_for(span) if i+int(spot)<span[1]}
