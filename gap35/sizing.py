"""Secondary diagnostic after observing sparse trades. No tuning or replacement of the main rule."""
from statistics import fmean
from .score import group,payoff,ARMS,average
from .panel import DOC

SIZE=DOC/"v35-sizing.json"


def weighted(stock,spy,up):
    if not 0<=up<=100:
        raise ValueError("invalid probability")
    return (up*payoff(stock,spy,True)+(100-up)*payoff(stock,spy,False))/100


def scenario(rows,arm):
    diffs=[]
    for batch in group(rows,"round").values():
        # Descriptive neutralization only. The mean of contemporaneous decisions
        # would not yet be known at the first release within the cohort.
        w=fmean(r["votes"][arm]["up"] for r in batch)
        diffs.append(fmean(weighted(*r["truth"]["holding"],r["votes"][arm]["up"])
                           -weighted(*r["truth"]["holding"],w) for r in batch))
    return dict(exposure=average(rows,lambda r:r["votes"][arm]["up"])/100,
                net=average(rows,lambda r:weighted(*r["truth"]["holding"],r["votes"][arm]["up"])),
                matchedDiff=fmean(diffs),wins=sum(d>1e-10 for d in diffs),deltas=diffs)


def diagnostics(z):
    rows=z["events"]
    return dict(half=average(rows,lambda r:weighted(*r["truth"]["holding"],50)),
                scenarios={k:scenario(rows,k) for k in ARMS})
