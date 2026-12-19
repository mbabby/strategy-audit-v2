"""Post hoc influence diagnostics. Preserve each slot and change no model weights."""
from statistics import fmean
from collections import Counter
from .policy import SIZE,RULES,HORIZONS
from .evaluate import UNKNOWN,early,hit

def comparable(hold,sell):
    if any(x["state"] in UNKNOWN for x in (hold,sell)):
        return None
    return sell["net"]-hold["net"]


def stress(ms,tape):
    report={}
    for h in HORIZONS:
        changes={k:[] for k in RULES[1:]}
        early_names=Counter()
        leaders=Counter()
        missing=Counter()
        slots=[]
        for m,y in zip(ms,tape):
            if str(h) not in y["periods"]:
                continue
            t=y["periods"][str(h)]
            for j in m["chosen"]["full"]:
                x=m["pool"][j]
                s=x["symbol"]
                hold=t["legs"][s]
                if hold["state"] in UNKNOWN:
                    missing[s]+=1
                if early(x) and hit(hold,h):
                    early_names[s]+=1
                leaders[s]+=hold["net"]
                slots.append((s,hold["net"]-t["legs"]["SPY"]["net"]))
                for k in changes:
                    changes[k].append((s,comparable(hold,t["exits"][s][k])))
        n=len(slots)
        best=[k for k,_ in leaders.most_common(5)]
        report[str(h)]=dict(unknown=missing,early=early_names,top=best,
            active_ex_top1=sum(v for s,v in slots if s!=best[0])/n-.0228*h/12,
            active_ex_top5=sum(v for s,v in slots if s not in best)/n-.0228*h/12,
            **{k:dict(comparable=sum(v or 0 for s,v in a)/n,
                      no_top1=sum(v or 0 for s,v in a if s!=best[0])/n,
                      no_top5=sum(v or 0 for s,v in a if s not in best)/n)
               for k,a in changes.items()})
    return report
