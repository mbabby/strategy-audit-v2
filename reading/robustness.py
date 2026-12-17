"""Post-hoc attribution. Restore one company's active weight to V19, offset with SPY."""
from collections import defaultdict
from statistics import fmean
from recovery.paper import load as checked
from earning import panel,policy
from research_export import table
from .sources import RUN
from .study import H


def attribution():
    data,p,base=panel.load()
    rule=checked(RUN/"protocol.json")["payload"]
    if rule["base"]!=base:
        raise ValueError("old panel")
    p["rights"]=rule["rights"]
    score=policy.Settlement(p,rule["events"])
    items={h:defaultdict(float) for h in H}
    for n in range(1,11):
        for t in checked(RUN/f"round-{n:02}.json")["payload"]["targets"]:
            i=t["i"]
            for h in H:
                spy=score.returns(i,h,[("SPY",1.)])["net"]
                for s,w in t["orders"]["learned"]:
                    if abs(w-.05)<1e-12:
                        continue
                    key=t["positions"][s]["cik"]
                    net=score.returns(i,h,[(s,1.)])["net"]
                    items[h][key]+=(w-.05)*(net-spy)/120
    rows=[]
    d=checked(RUN/"result.json")["payload"]
    for h,values in items.items():
        total=sum(values.values())
        if abs(total-d["metrics"][str(h)]["tests"]["learned_legacy"]["gap"])>1e-10:
            raise ValueError("contribution")
        ranked=sorted(values,key=values.get,reverse=True)
        rows.append(dict(h=h,gap=total,issuers=len(ranked),highest=ranked[0],best=values[ranked[0]],
            without_best=total-values[ranked[0]],without_top3=total-sum(values[k] for k in ranked[:3]),
            lowest=ranked[-1],worst=values[ranked[-1]],without_worst=total-values[ranked[-1]]))
    table(RUN/"attribution.csv",rows)
