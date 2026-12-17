"""One monthly policy anchor, daily risk review. No future prices or trough labels."""
from statistics import fmean
from frontier import policy
from mandate import decision

THRESHOLD=.10
ARMS=("v17","v16","front","brake","restore","monthly","passive","macro","matched")


def anchor(pl,i,template,base,month=None):
    info,plans=decision.decide(pl,i,base,month)
    return dict(template=template,legacy=info["scale"],active=info["active"],base=base,
                mix=[v/info["scale"] for v in plans["ai"]],legacy_target=plans["ai"])


def signal(p,i,w):
    if not 63<=i<=len(p["dates"]):
        raise ValueError("lookback")
    cols=p["close"]
    # Trailing value of the base template with fixed weights as of 62 sessions ago.
    level=[1-sum(w)+sum(x*c[t]/c[i-63] for x,c in zip(w,cols) if x)
           for t in range(i-63,i)]
    spot=level[-1]
    breadth=sum(cols[j][i-1]>fmean(cols[j][i-20:i]) for j in policy.GROUPS[0])
    return dict(dd=1-spot/max(level),r5=spot/level[-6]-1,
                r20=spot/level[-21]-1,above10=spot>fmean(level[-10:]),
                above20=spot>fmean(level[-20:]),breadth=breadth)


def bounds(x):
    # The short drawdown brake always overrides a recovery vote.
    cap=1.
    if x["dd"]>=.12 or x["r5"]<=-.08:
        cap=.40
    elif x["dd"]>=.075 or x["r5"]<=-.05:
        cap=.65
    floor=0.
    if x["above10"] and x["r5"]>0:
        floor=.65
    if x["above20"] and x["breadth"]>=5:
        floor=.85
        if x["dd"]<=.03 and x["r20"]>0:
            floor=1.
    return cap,floor


def review(legacy,previous,x,brake=True,recover=True,block=False):
    cap,floor=bounds(x)
    if not brake:
        cap=1.
    if not recover or block:
        floor=0.
    # Recovery is sticky until weakness returns. No path exceeds the original template.
    carry=previous if recover and not block and (x["above10"] or x["dd"]<.03) else 0.
    target=min(cap,max(legacy,carry,floor))
    # Ignore small changes except for crossing a hard cap or returning to the full template.
    if abs(target-previous)<THRESHOLD-1e-10 and previous<=cap and target<1.:
        target=previous
    return target


def advance(a,last,x,refresh,blocked=False):
    old=a["legacy"]
    values={"v16":old,"front":1.}
    for k in ("v17","brake","restore","monthly","macro"):
        prev=last.get(k,old)
        if k=="monthly" and not refresh:
            values[k]=prev
        else:
            values[k]=review(old,prev,x,k!="restore",k!="brake",k=="macro" and blocked)
    values["passive"]=values["v17"]
    targets={}
    for k,v in values.items():
        if refresh or v!=last.get(k):
            if k=="v16":
                targets[k]=a["legacy_target"]
            else:
                targets[k]=policy.scale(a["base"] if k in ("passive","front") else a["mix"],v)
    return values,targets
