"""Exploratory stock-selection audit, isolated from the ETF admission model."""
from math import ceil
from statistics import fmean
from evolution import panel
from factors.study import seal
from factors.data import digest
from foundation.ingest import read
from research_export import table
from . import study


def month(m,active):
    universe=m["stocks"]
    if not m["signal"]<m["entry"]<m["exit"] or any(
            r["filed"]>m["signal"] for r in universe.values()):
        raise ValueError("unexpected filing date")
    n=ceil(.1*len(universe))
    def ranks(key):
        order=sorted(universe,key=lambda s:universe[s]["x"][key])
        out={}
        for i,s in enumerate(order):
            score=universe[s]["x"][key]
            out.setdefault(score,i)
        return {s:out[v["x"][key]] for s,v in universe.items()}
    cash,equity,mom,vol=map(ranks,("cash","equity","momentum","noise"))
    price=sorted(universe,key=lambda s:(vol[s]-mom[s],s))[:n]
    both=sorted(universe,key=lambda s:(vol[s]-mom[s]-cash[s]-equity[s],s))[:n]
    result=dict(month=m["entry"][:7],n=len(universe),selected=n,active=active,
                unresolved=sum(universe[s]["now"]["state"]=="unresolved" for s in both))
    for mode in ("r","stress"):
        def net(keys):
            return (1+fmean(universe[s]["now"][mode] for s in keys))*.999/1.001-1
        for label,keys in (("pool",universe),("price",price),("both",both)):
            result[mode+"_"+label]=net(keys)
        baseline=net(universe)
        result[mode+"_gate"]=baseline+(.25 if active else 0.)*(net(both)-baseline)
    return result


def run():
    v=study.snapshot()
    ix={r["date"][:7]:r for r in v["samples"]["main"]["records"]}
    months=panel.load()
    rows=[]
    for m in months:
        key=m["entry"][:7]
        if key not in ix:
            continue
        if ix[key]["cutoff"]!=m["signal"] or ix[key]["date"]!=m["entry"]:
            raise ValueError("unaligned decision and entry")
        rows.append(month(m,ix[key]["active"]))
    seal(study.RUN/"stocks.json",dict(panel=digest(months),result=v["signature"],rows=rows),False)
    table(study.RUN/"stocks.csv",rows)
    print("months",len(rows),"active",sum(r["active"] for r in rows),
          "unresolved",sum(r["unresolved"] for r in rows))
    for mode in ("r","stress"):
        for k in ("price","both","gate"):
            diffs=[r[mode+"_"+k]-r[mode+"_pool"] for r in rows]
            print(mode,k,"monthly bp",round(fmean(diffs)*10000,3))
