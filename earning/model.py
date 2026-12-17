"""Transparent two-target ridge fitted only to outcomes already reported."""
from collections import defaultdict
from datetime import date
from math import log,sqrt
from statistics import fmean,median,pstdev
from value.engine import cashflow

FIELDS=("last","typical","delta","variability","ocf","invest","profit","capital","margin","trend",
        "growth","equity","liquidity","size","missing_sales","missing_operating","moat","warnings",
        "commodity","manufacturing","services")
PENALTY=.025
MIN_FIT=250


def clip(x,a=-.6,b=.6):
    return max(a,min(b,x))


def gap(a,b):
    return (date.fromisoformat(b)-date.fromisoformat(a)).days


def first(x,*keys):
    return next((x[k] for k in keys if k in x),None)


def features(f):
    years=f["years"]
    x=years[0]
    a=x.get("assets",0)
    eq=first(x,"equity","total_equity")
    if eq is None and "liabilities" in x:
        eq=a-x["liabilities"]
    profit=first(x,"earnings","profit","common")
    flows=[cashflow(y) for y in years]
    sic=int(f["sic"][:2])
    if 60<=sic<=67:
        return "financial"
    if None in flows[:2] or a<1e8 or eq is None or profit is None:
        return "missing"
    if max(abs(v) for v in flows if v is not None)>2*a or abs(profit)>2*a or not -2<=eq/a<=1.05:
        return "scale"
    ratios=[v/a for v in flows if v is not None]
    ocf=first(x,"ocf","continuing")
    sales=[first(y,"contracts","sales","revenue") for y in years]
    margins=[y["operating"]/r if r and r>0 and "operating" in y else None for y,r in zip(years,sales)]
    observed=[v for v in margins if v is not None]
    trend=margins[0]-margins[1] if None not in margins[:2] else None
    growth=sales[0]/sales[1]-1 if all(v and v>0 for v in sales[:2]) else None
    liquidity=x["liquid"]/x["current"] if x.get("current",0)>0 and "liquid" in x else None
    capital=x.get("operating",profit)/a
    # Accounting evidence for durability, not a direct observation of pricing power.
    moat=dict(cash=len(ratios)==3 and min(ratios)>.025,
              margins=len(observed)==3 and min(observed)>.10 and pstdev(observed)<.04,
              returns="operating" in x and capital>.12,
              conversion=profit>0 and median(ratios)>=.8*profit/a)
    risks=dict(erosion=trend is not None and trend<-.04,contraction=growth is not None and growth<-.1,
               debt=eq/a<.15,liquidity=liquidity is not None and liquidity<.8,
               cash=ratios[0]<=0 or ratios[0]-ratios[1]<-.06,
               accrual=profit>0 and ocf<.7*profit,loss=profit<=0)
    m=sum(moat.values())
    w=sum(risks.values())
    vector=[clip(ratios[0]),clip(median(ratios)),clip(ratios[0]-ratios[1]),clip(pstdev(ratios)),
            clip(ocf/a),clip((ocf-flows[0])/a),clip(profit/a),clip(capital),clip(margins[0] or 0),
            clip(trend or 0),clip(growth or 0),clip(eq/a,-1,1),clip(liquidity if liquidity is not None else 1,0,5),
            log(a),int(growth is None),int(margins[0] is None),m,w,int(10<=sic<=14),
            int(20<=sic<=39),int(sic>=70)]
    return dict(vector=vector,assets=a,flow=flows[0],typical=median(ratios)*a,moat=m,warnings=w,
                evidence=[k for k,v in moat.items() if v],flags=[k for k,v in risks.items() if v],
                equity=eq/a,profit=profit,operating=x.get("operating"))


def collapse(last,actual):
    return int(actual<0 or (actual<.6*last and last-actual>.02))


def pairs(annual,features_by_id):
    """Never require a future filing to enter the investable panel."""
    companies=defaultdict(dict)
    for f in annual:
        companies[f["cik"]].setdefault(f["end"],f)
    labels={}
    for reports in companies.values():
        timeline=sorted(reports.values(),key=lambda x:x["end"])
        for x,y in zip(timeline,timeline[1:]):
            data=features_by_id[x["acc"]]
            if isinstance(data,str) or not 330<=gap(x["end"],y["end"])<=400 or y["filed"]<=x["filed"]:
                continue
            realized=cashflow(y["years"][0])
            if realized is None or abs(realized)>2*data["assets"]:
                continue
            actual=realized/data["assets"]
            labels[x["acc"]]=dict(filed=y["filed"],target=y["acc"],actual=actual,
                miss=collapse(data["flow"]/data["assets"],actual))
    return labels


def solve(matrix):
    # Positive ridge on all columns except the separately centered intercept.
    for i,row in enumerate(matrix):
        pivot=row[i]
        if pivot<=0:
            raise ValueError("singular regression")
        matrix[i]=[v/pivot for v in row]
        for j,r in enumerate(matrix):
            if i!=j:
                weight=r[i]
                matrix[j]=[v-weight*b for v,b in zip(r,matrix[i])]
    return [r[-2:] for r in matrix]


def fit(data,labels,cutoff):
    keys=sorted(k for k,r in labels.items() if r["filed"]<cutoff)
    meta=dict(cutoff=cutoff,n=len(keys),last=max((labels[k]["filed"] for k in keys),default=None))
    if len(keys)<MIN_FIT:
        return dict(**meta,mode="fallback")
    cols=list(zip(*(data[k]["vector"]+[clip(labels[k]["actual"]),labels[k]["miss"]] for k in keys)))
    mu=[fmean(c) for c in cols]
    sd=[max(1e-5,pstdev(c)) for c in cols[:-2]]+[1.,1.]
    z=[[(v-m)/s for v in c] for c,m,s in zip(cols,mu,sd)]
    matrix=[[fmean(a*b for a,b in zip(r,c))+(PENALTY if i==j else 0)
             for j,c in enumerate(z)] for i,r in enumerate(z[:-2])]
    return dict(**meta,mode="ridge",coef=solve(matrix),mu=mu,sd=sd)


def predict(fit,x):
    if fit["mode"]=="fallback":
        return x["typical"]/x["assets"],min(1.,x["warnings"]/4)
    z=[(v-m)/s for v,m,s in zip(x["vector"],fit["mu"],fit["sd"])]
    result=[fit["mu"][-2+j]+sum(a*b[j] for a,b in zip(z,fit["coef"])) for j in range(2)]
    return clip(result[0]),clip(result[1],0,1)
