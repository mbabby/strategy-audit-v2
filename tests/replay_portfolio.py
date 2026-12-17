"""Independent accounting reconciliation. No strategy-engine imports or model access."""
import csv
from datetime import date
import json
from math import isclose, ceil
from pathlib import Path
from statistics import fmean
import sys

CORE=Path(__file__).resolve().parents[1]/"core"
RUN=CORE/"runs/portfolio"


def require(ok,label):
    if not ok:
        raise ValueError(label)


def same(a,b):
    return isclose(a,b,rel_tol=1e-10,abs_tol=1e-11)


def check(scope,symbols,db,rates,archive):
    quotes={}
    for s,d,o,c,a in db.execute("""
        select ticker,date::date,open,close,adj_close from prices where ticker in
        (select unnest(?)) and date >= '2015-01-01' order by date""",[symbols]).fetchall():
        quotes.setdefault(d.isoformat(),{})[s]=(o*a/c,a)
    return reconcile(scope,symbols,quotes,rates,archive,RUN,252)


def reconcile(scope,symbols,quotes,rates,archive,folder,annual_days):
    dates=sorted(quotes)
    sample=archive["samples"][scope]
    days=[d for d in dates if sample["first"]<=d<=sample["last"]]
    offsets={d:i for i,d in enumerate(dates)}
    states={}
    with (folder/(scope+"-daily.csv")).open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            arm,d=r["arm"],r["day"]
            state=states.setdefault(arm,dict(shares=[0.]*len(symbols),cash=1.,values=[],peak=1.,
                                             ret=[],dd=0.,fees=0.))
            prices=quotes[d]
            j=len(state["values"])
            require(d==days[j],"missing or duplicate day")
            free=0.
            if j and rates is not None:
                lag=offsets[d]-2
                gap=(date.fromisoformat(d)-date.fromisoformat(days[j-1])).days
                free=rates[dates[lag]]*gap/36000
            require(same(free,float(r["rf"])),"cash benchmark")
            state["cash"]*=1+free
            before=state["cash"]+sum(q*prices[s][0] for q,s in zip(state["shares"],symbols))
            positions=json.loads(r["positions"])
            require(len(positions)==len(symbols) and min(positions)>=0,"invalid position")
            qty=[positions[i]/prices[s][1] for i,s in enumerate(symbols)]
            flows=[(v-u)*prices[s][0] for u,v,s in zip(state["shares"],qty,symbols)]
            traded=sum(map(abs,flows))
            cost=traded*.001
            state["fees"]+=cost
            state["cash"]-=sum(flows)+cost
            require(same(float(r["cash"]),state["cash"]) and same(cost,float(r["fee"])),"trade cash")
            if r["target"]:
                w=json.loads(r["target"])
                require(len(w)==len(symbols) and min(w)>=0 and sum(w)<=1+1e-10,"no leverage")
                for s,x,q in zip(symbols,w,qty):
                    require(same(x*(before-cost),q*prices[s][0]),"target mismatch")
            else:
                require(same(traded,0.),"unplanned trade")
            nav=state["cash"]+sum(positions)
            last=state["values"][-1] if j else 1.
            require(same(nav,float(r["nav"])) and same(nav/last-1,float(r["r"])),"nav")
            require(same(traded/last,float(r["turnover"])),"turnover")
            state["peak"]=max(state["peak"],nav)
            state["dd"]=max(state["dd"],1-nav/state["peak"])
            state["ret"].append(nav/last-1)
            state["values"].append(nav)
            state["shares"]=qty
    require(set(states)==set(sample["stats"]),"missing arm")
    for key,s in states.items():
        n=len(s["ret"])
        require(n==len(days),"coverage")
        actual=dict(total=s["values"][-1]-1,cagr=s["values"][-1]**(annual_days/n)-1,
                    drawdown=s["dd"],tail=-fmean(sorted(s["ret"])[:ceil(n*.05)]),fees=s["fees"])
        for k,v in actual.items():
            require(same(v,sample["stats"][key][k]),(scope,key,k))
    print(scope,len(states),len(days))
    return len(states)*len(days)


def main():
    sys.path.insert(0,str(CORE/"data/pydeps"))
    import duckdb
    with (CORE/"data/portfolio/DFF.csv").open(encoding="utf-8-sig") as f:
        rates={r["observation_date"]:float(r["DFF"]) for r in csv.DictReader(f) if r["DFF"]!="."}
    design=json.loads((RUN/"protocol.json").read_text())["payload"]
    results=json.loads((RUN/"results.json").read_text())["payload"]
    total=0
    with duckdb.connect() as db:
        db.read_parquet(str(CORE/"data/evolution/prices.parquet")).create_view("prices")
        for scope in ("main","transfer","main_final","transfer_final"):
            symbols=["SPY"]+design["universe"][scope.split("_")[0]].split()
            total+=check(scope,symbols,db,rates,results)
    print("reconciled",total,"daily account rows")


if __name__=="__main__":
    main()
