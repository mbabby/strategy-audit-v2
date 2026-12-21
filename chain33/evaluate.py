"""Predeclared financial, forecasting and portfolio comparisons."""
from statistics import fmean,median
from compound31.rules import ranks
from compound31.study import FRICTION
from .source import POLICY


def fuse(a,b):
    return {k:(a[k]+b[k])/2 for k in ("growth","margin","risk")}


def rank(pool,by):
    # Only information at the signal date and signed blind answers.
    def meanrank(cols):
        return list(map(fmean,zip(*(ranks(c) for c in cols))))
    base=meanrank([[x["fin"][j] for x in pool] for j in (2,4,7,8)])
    scores={"base":base}
    for key in ("plain","chain","placebo","bear","dual"):
        vals=[by[x["cik"]][key] for x in pool]
        signal=meanrank([[v[k]*s for v in vals] for k,s in (("growth",1),("margin",1),("risk",-1))])
        scores[key]=[(a+b)/2 for a,b in zip(base,signal)]
    return {k:[x["cik"] for _,x in sorted(zip(values,pool),key=lambda pair:(-pair[0],pair[1]["cik"]))[:2]]
            for k,values in scores.items()}


def errors(v,y):
    # Model margin units are 0.1 percentage point.
    bad=y["growth"]<0 or y["margin"]<=-.02
    return dict(growth=abs(v["growth"]-100*y["growth"]),
                margin=abs(v["margin"]/10-100*y["margin"]),
                brier=(v["risk"]/100-bad)**2,
                direction=int((v["growth"]<0)==(y["growth"]<0)))


def triggered(key,fin,y):
    if key=="sales_accelerate":
        return y["growth"]>fin[0]
    if key=="sales_decline":
        return y["growth"]<0
    if key=="margin_down_2pp":
        return y["margin"]<=-.02
    if key=="margin_up_2pp":
        return y["margin"]>=.02
    return y.get(key)
