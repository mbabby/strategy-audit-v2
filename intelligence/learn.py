"""Constrained program search. The learner never sees the evaluation year's labels."""
from math import sqrt
from random import Random
from statistics import fmean,pstdev
from .panel import SECTORS

BUDGET=36
WINDOW=36
SLEEVE=.25
FAMILIES={"C":("income","flow","equity","profit","accrual"),
          "D":("sectors","core","increase","votes","concentrated"),
          "E":("research","capex","trend","policy","defensive")}
REGIMES=("always","fear","tight","inverted")
COST=.001
SEED=18001


def extend(x):
    return dict(x,profit=[(a+b)/2 for a,b in zip(x["income"],x["flow"])],
                accrual=[a-b for a,b in zip(x["income"],x["flow"])],
                defensive=[1. if s in ("XLU","XLP","XLV") else -1. for s in SECTORS])


def propose(arm,year,parents):
    """Keep the best validated programs, generate children, inject new ideas."""
    rng=Random(SEED+year*10+ord(arm))
    programs={}
    def push(rule,origin):
        if rule not in programs:
            programs[rule]=origin
    for r in parents:
        push(r,"survivor")
    pools={"C":[FAMILIES["C"]]*2,"D":[FAMILIES["D"]]*2,
           "E":[("research","capex"),("policy",),("trend","defensive")],
           "F":[FAMILIES["C"],FAMILIES["D"],("research","capex"),("policy",)]}[arm]
    attempts=0
    while len(programs)<BUDGET:
        attempts+=1
        if attempts>10000:
            raise ValueError("cannot fill hypothesis budget")
        mutate=parents and attempts<200 and len(programs)<BUDGET//2
        if mutate:
            parent=rng.choice(parents)
            terms=list(parent[0])
            j=rng.randrange(len(pools))
            regime=parent[1]
        else:
            terms=[(rng.choice(pool),rng.choice((-1,1))) for pool in pools]
            j=rng.randrange(len(pools))
            regime=rng.choice(REGIMES) if arm in ("E","F") else "always"
        terms[j]=(rng.choice(pools[j]),rng.choice((-1,1)))
        if len(set(k for k,_ in terms))!=len(terms):
            continue
        if arm in ("C","D"):
            terms.sort()
        push((tuple(terms),regime),("mutation:"+describe(parent)) if mutate else "new")
    return programs


def describe(rule):
    terms,regime=rule
    return " ".join(("+" if sign==1 else "-")+key for key,sign in terms)+" @"+regime


WORDS=dict(income="资产净利率",flow="经营现金流占资产比",equity="权益占资产比",
           profit="利润和经营现金流的综合排名",accrual="利润排名与现金流排名之差",
           sectors="机构行业权重",core="机构连续持仓权重",increase="机构权重增幅",
           votes="重仓机构数",concentrated="高集中度机构加权持仓",
           research="研发支出占资产比",capex="资本支出占资产比",trend="近63日涨幅",
           policy="近90天行政令标题提及次数",defensive="防御属性")
CONDITIONS=dict(tight="政策利率较一季前上升",fear="VIX 达到 25",inverted="两年期国债收益率高于十年期")


def explain(rule):
    terms,regime=rule
    parts=[WORDS[k]+("较高" if sign>0 else "较低") for k,sign in terms]
    condition="" if regime=="always" else "若"+CONDITIONS[regime]+"，反转研发或资本开支的偏好。"
    return "偏好"+"、".join(parts)+"的行业。"+condition+"检验排名前三的行业组合下月扣费后能否跑赢 SPY。"


def weights(rule,row,remove=None):
    terms,regime=rule
    if remove=="macro":
        regime="always"
    # Under the learned macro condition, reverse the innovation tilt.
    flip=regime!="always" and row["env"][regime]
    scores=[0.]*9
    for i,(key,sign) in enumerate(terms):
        if remove==key or (remove in FAMILIES and key in FAMILIES[remove]) or (remove=="innovation" and key in ("research","capex")):
            continue
        value=sign*(-1 if flip and key in ("research","capex") else 1)
        scores=[a+value*b for a,b in zip(scores,row["x"][key])]
    if max(scores)-min(scores)<1e-9:
        return [0.]*9
    # Split ties at the top-three cutoff instead of breaking them by ticker.
    edge=sorted(scores)[-3]
    share=(3-sum(v>edge for v in scores))/scores.count(edge)
    return [(1. if v>edge else share if v==edge else 0.)/3 for v in scores]


def spread(rule,history):
    last=[1.]+[0.]*9
    gaps=[]
    for row in history:
        w=weights(rule,row)
        alloc=[1-sum(w)]+w
        cost=COST*sum(abs(a-b) for a,b in zip(alloc,last))
        gaps.append(sum(r*v for r,v in zip(row["returns"],alloc))-row["returns"][0]-cost)
        last=alloc
    return gaps


def search(arm,year,history,parents):
    if len(history)<18 or any(x["end"]>=str(year) for x in history):
        raise ValueError("unmatured training label")
    board=[]
    for rule,origin in propose(arm,year,parents).items():
        gaps=spread(rule,history)
        mean=fmean(gaps)
        noise=pstdev(gaps)/sqrt(len(gaps))
        score=mean-.5*noise
        board.append((score,rule,dict(rule=describe(rule),hypothesis=explain(rule),origin=origin,mean=mean,se=noise,
                      wins=sum(x>1e-10 for x in gaps),score=score)))
    board.sort(reverse=True)
    for i,(score,rule,detail) in enumerate(board):
        detail["decision"]="nonpositive" if score<=0 else ("selected" if i<3 else "lower_rank")
    winners=[rule for score,rule,_ in board[:3] if score>0]
    return winners,[detail for _,_,detail in board]


def combine(selected,row,remove=None):
    if not selected:
        return [0.]*9
    return [fmean(col) for col in zip(*(weights(rule,row,remove) for rule in selected))]


def overlay(base,w):
    if len(w)!=9 or min(w)<0 or sum(w)>1+1e-10:
        raise ValueError("bad sleeve")
    if not sum(w):
        return list(base)
    total=sum(base[:10])
    out=[v*(1-SLEEVE*sum(w)) for v in base[:10]]+base[10:]
    for j,x in enumerate(w,1):
        out[j]+=total*SLEEVE*x
    if abs(sum(out)-sum(base))>1e-10 or out[10:]!=base[10:]:
        raise ValueError("exposure changed")
    return out
