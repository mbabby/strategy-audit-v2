"""Point forecasts use changes, not price returns. All calibration data must be mature."""
from statistics import fmean,median,pstdev
from math import tanh
from earning.model import solve
from .analyst import TASKS

SCALE=(.10,.03,.05)
ARMS=("flat","trend","drift","numeric","guidance","analyst","debate","adaptive")
CONTROLS=("flat","trend","drift","numeric")


def clip(x,b=3):
    return max(-b,min(x,b))


def vector(x):
    return [clip(v/s) for kind in ("trend","typical") for v,s in zip(x[kind],SCALE)]+[
        clip(x["level"][1]/.15),clip(x["level"][2]/x["assets"]/.1),clip(x["level"][0]/x["assets"])]


def train(pool,day):
    ready=[x for x in pool if x["reported"] and x["filed"]<x["reported"]<day]
    meta=dict(n=len(ready),last=max((x["reported"] for x in ready),default=None),cutoff=day)
    if len(ready)<40:
        return dict(**meta,drift=[0.]*3,coeff=[])
    targets=list(zip(*(x["actual"] for x in ready)))
    cols=list(zip(*(vector(x) for x in ready)))
    means=list(map(fmean,cols))
    z=[[v-m for v in c] for c,m in zip(cols,means)]
    matrix=[[fmean(i*j for i,j in zip(a,b))+(.15 if k==l else 0.) for l,b in enumerate(z)] for k,a in enumerate(z)]
    coeff=[]
    for col,s in zip(targets,SCALE):
        y=[clip(v/s) for v in col]
        beta=solve([a+[fmean(i*j for i,j in zip(b,y)),0.] for a,b in zip(matrix,z)])
        coeff.append([fmean(y)]+[v[0] for v in beta])
    return dict(**meta,drift=list(map(median,targets)),coeff=coeff,means=means)


def numeric(x,fit):
    if not fit["coeff"]:
        return list(fit["drift"])
    z=[v-u for v,u in zip(vector(x),fit["means"])]
    return [clip(c[0]+sum(a*b for a,b in zip(c[1:],z)),2)*s for c,s in zip(fit["coeff"],SCALE)]


def correction(x):
    # Expect partial pass-through of a change in management's capex budget, all else equal.
    if x["plan"] is None or x["spent"] is None:
        return 0.
    history=x["history"]
    reliability=(2+history["near"])/(4+history["n"])
    return -.5*reliability*clip(x["plan"]-x["spent"],.1)


def calibrated(estimate,errors):
    if len(errors)<20:
        return None
    errors=sorted(errors)
    n=len(errors)
    return dict(low=estimate+errors[int(.1*n)],high=estimate+errors[int(.9*n)],
                probability=(1+sum(estimate+e>0 for e in errors))/(n+2))


def learn(previous,day):
    mature=[r for r in previous if r["reported"] and r["reported"]<day]
    by_metric=[]
    for j,s in enumerate(SCALE):
        # Shrink towards no text adjustment. Estimate two slopes from previous errors only.
        matrix=[[10.,0.,0.,0.],[0.,10.,0.,0.]]
        errors={k:[] for k in ARMS}
        for r in mature:
            signals=[r["signals"][k][j] for k in ("main","bear")]
            residual=clip((r["actual"][j]-r["points"]["guidance"][j])/s,2)
            for i,a in enumerate(signals):
                for l,b in enumerate(signals):
                    matrix[i][l]+=a*b
                matrix[i][2]+=a*residual
            for k in ARMS:
                errors[k].append(r["actual"][j]-r["points"][k][j])
        slopes=[clip(c[0],.25) for c in solve(matrix)] if len(mature)>=20 else [.10,.10]
        by_metric.append((slopes,errors))
    return dict(n=len(mature),last=max((x["reported"] for x in mature),default=None),
                slopes=[a for a,b in by_metric],errors=[b for a,b in by_metric])


def predict(x,fit,learning,signals):
    base=numeric(x,fit)
    plan=base.copy()
    plan[2]+=correction(x)
    points=dict(flat=[0.]*3,trend=list(x["trend"]),drift=fit["drift"],numeric=base,guidance=plan)
    for k in ("analyst","debate","adaptive"):
        out=[]
        for j,s in enumerate(SCALE):
            a,b={"analyst":(.2,0),"debate":(.1,.1),"adaptive":learning["slopes"][j]}[k]
            out.append(plan[j]+s*(a*signals["main"][j]+b*signals["bear"][j]))
        points[k]=out
    intervals={k:[calibrated(p,learning["errors"][j][k]) for j,p in enumerate(v)] for k,v in points.items()}
    return dict(points=points,intervals=intervals,signals=signals)
