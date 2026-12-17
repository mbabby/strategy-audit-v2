"""Post hoc passive allocation grid. Never available to the proposal loop."""
from . import engine, data, report
from .data import RUN
from factors.study import seal
from foundation.ingest import read
from research_export import table

GRID=RUN/"passive.json"


def dominates(x,y):
    diff=[x["cagr"]-y["cagr"],y["drawdown"]-x["drawdown"],y["tail"]-x["tail"]]
    return min(diff)>=0 and max(diff)>0


def compare():
    result=report.view()
    p=data.load("main")
    if p["sha"]!=read(report.study.PROTOCOL)["payload"]["source"]:
        raise ValueError("unexpected data for comparison")
    pl=engine.Planner(p)
    rows=[]
    for key,span in (("main",pl.span(2016,2025)),("main_final",pl.span(2026,2026))):
        benchmark=result["samples"][key]["stats"]["E"]
        dates=pl.plan([engine.FIXED],span)
        for pct in range(0,101,5):
            plan={d:[pct/100]+[0.]*(len(p["symbols"])-1) for d in dates}
            account=engine.ledger(p,span,plan)
            m=engine.risk(account)
            rows.append(dict(sample=key,spy=pct,**m,total=account[-1]["nav"]-1,
                             dominates=dominates(m,benchmark),dominated=dominates(benchmark,m)))
    seal(GRID,dict(source=result["signature"],rows=rows),False)
    table(RUN/"passive.csv",rows)
    print("Passive weights dominating E in retrospective check:",
          [(x["sample"],x["spy"]) for x in rows if x["dominates"]])


def view():
    result=report.view()
    if result and GRID.exists():
        grid=read(GRID)["payload"]
        seal(GRID,grid,True)
        if grid["source"]!=result["signature"]:
            raise ValueError("passive grid mismatch")
        result["passive"]=grid["rows"]
    return result
