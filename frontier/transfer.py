"""Separate transfer probes. Their results are never used for training or admission."""
from math import ceil, prod
from statistics import fmean
from portfolio import engine
from portfolio.report import periods
from .policy import Planner


def crypto(p,rounds,final=False):
    pl=Planner(p)
    span=pl.span(2026,2026) if final else pl.span(2019,2025)
    invest={}
    for r in ([rounds[-1]] if final else rounds):
        year=2026 if final else r["year"]
        if year>=2019:
            invest.update(pl.manager(r["ai"]["rule"],pl.span(year,year),spot=True))
    schedules=dict(ai=invest,equal={i:[.5,.5] for i in invest},
                   matched={i:[sum(w)/2]*2 for i,w in invest.items()})
    paths={k:engine.ledger(p,span,s,detail=True) for k,s in schedules.items()}
    stats={}
    for k,rows in paths.items():
        stats[k]=dict(**engine.risk(rows),fees=sum(x["fee"] for x in rows),
                      total=rows[-1]["nav"]-1,days=len(rows),exposure=fmean(x["exposure"] for x in rows))
        stats[k]["cagr"]=rows[-1]["nav"]**(365/len(rows))-1
    return dict(stats=stats,annual={k:periods(rows,4) for k,rows in paths.items()},
                first=paths["ai"][0]["day"],last=paths["ai"][-1]["day"]),paths


def rank(x,key):
    if key=="momentum":
        return x["momentum"]
    if key=="reversal":
        return -x["bounce"]
    if key=="breakout":
        return x["high"]
    if key=="strength":
        return x["momentum"]/max(1e-8,x["noise"])
    if key=="calm":
        return -x["noise"]
    raise ValueError("unknown signal")


def stocks(months,rounds):
    # Fixed V13 factor definitions. Only the ranking family transfers.
    choices={r["year"]:r["ai"] for r in rounds}
    record=[]
    for m in months:
        year=int(m["entry"][:4])
        if year not in choices:
            continue
        items=m["stocks"]
        if not m["signal"]<m["entry"]<m["exit"] or any(v["filed"]>m["signal"] for v in items.values()):
            raise ValueError("late signal")
        signal=choices[year]["rule"]["selection"]
        order=sorted(items,key=lambda s:(-rank(items[s]["x"],signal),s))
        if choices[year]["key"]=="cash":
            continue
        chosen=order[:ceil(len(order)*.1)]
        def net(keys,mode="r"):
            # Same round trip applied to each monthly independent basket.
            return (1+fmean(items[s]["now"][mode] for s in keys))*.999/1.001-1
        record.append(dict(month=m["entry"][:7],count=len(items),selected=len(chosen),
                           ai=net(chosen),equal=net(order),stress=net(chosen,"stress"),
                           stressed_equal=net(order,"stress"),
                           unresolved=sum(items[s]["now"]["state"]=="unresolved" for s in chosen)))
    if not record:
        return dict(months=[],summary={})
    return dict(months=record,summary={k:dict(mean=fmean(v[k] for v in record),
                compounded=prod(1+v[k] for v in record)-1)
                for k in ("ai","equal","stress","stressed_equal")})
