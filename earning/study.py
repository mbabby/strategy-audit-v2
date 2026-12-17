"""Ten annual decisions. Archive the entire round before scoring it."""
from pathlib import Path
from statistics import fmean
from collections import Counter
from factors.study import seal
from factors.data import digest
from foundation.catalog import lock
from foundation.ingest import market,read
from recovery.paper import load as checked
from value import portfolio as pf,deals,study as base,engine,panel as old
from evolution import financials
from . import accounts,panel,model,policy,validation,exits
from .accounts import RUN

HORIZONS=(1,3,12,36)
EVENTS=read(Path(__file__).with_name("events.json"))
TESTS=(("adaptive","spy"),("adaptive","legacy"),("adaptive","matched"),("adaptive","cash"),
       ("adaptive","gate"),("gate","guard"),("guard","moat"),("moat","forecast"),
       ("forecast","trailing"),("guard","spy"),("reported","spy"),("pilot","guard"))
REQUIRED=("spy","legacy","matched")


def analysis(rows,h):
    groups={k:[x for x in rows if x["arm"]==k] for k in policy.ARMS}
    if any([x["i"] for x in g]!=list(range(panel.N)) for g in groups.values()):
        raise ValueError("invalid cohorts")
    stats={k:dict(**base.summary(g),active=fmean(v["active"] for v in g),
                   cancelled=sum(v["cancelled"] for v in g)) for k,g in groups.items()}
    tests={k+"_"+b:base.paired(groups[k],groups[b],h) for k,b in TESTS}
    f=stats["adaptive"]
    passed=not (f["missing"] or f["unresolved"]) and all(
        tests["adaptive_"+b]["wins"]>=7 and tests["adaptive_"+b]["low"]>0 and
        all(f[k]>stats[b][k] for k in ("net","loss","stress","delay")) for b in REQUIRED)
    return dict(stats=stats,tests=tests,passed=passed)


def coverage(months):
    out=[]
    for m in months:
        stocks=m["stocks"]
        out.append(dict(day=m["signal"],members=m["members"],old=m["old_count"],covered=len(stocks),
           period_shares=sum(v["units"]=="shares" for v in stocks.values()),
           moat=sum(v["moat"]>=2 for v in stocks.values()),blocked=sum(policy.blocked(v) for v in stocks.values()),
           hurdle=policy.hurdle(m),pilot=m["hurdle"],**m["skips"]))
    return out


def run(verify=False):
    with lock():
        data,p,sha=panel.load()
        modules=(accounts,panel,model,policy,validation,exits,pf,deals,base,engine,old,financials)
        paths=[Path(x.__file__) for x in modules]+[Path(__file__)]
        p["rights"]=exits.rights()
        protocol=dict(predictions=sha,code={"/".join(f.parts[-2:]):market.sha(f.read_bytes()) for f in paths},
            events=EVENTS,terms=exits.TERMS,rights=p["rights"],horizons=HORIZONS,arms=policy.ARMS,tests=TESTS,
            fields=model.FIELDS,penalty=model.PENALTY,min_fit=model.MIN_FIT,risk=policy.RISK,
            cost=pf.FEE,required=REQUIRED,draws=base.GATE["draws"],min_wins=7)
        head=chain=seal(RUN/"protocol.json",protocol,verify)
        score=policy.Settlement(p,EVENTS)
        memory={h:[] for h in HORIZONS}
        months=data["months"]
        rows=[]
        rounds=[]
        for n,fit in enumerate(data["fits"],1):
            start=(n-1)*12
            if fit["cutoff"]!=months[start]["signal"] or (fit["last"] and fit["last"]>=fit["cutoff"]):
                raise ValueError("training date")
            decisions={str(h):policy.active(memory[h],fit["cutoff"]) for h in HORIZONS}
            targets=[]
            for h in HORIZONS:
                for i in range(start,start+12):
                    m=months[i]
                    if any(max(v["filed"],v["linked"])>=m["signal"] for v in m["stocks"].values()):
                        raise ValueError("future information")
                    targets.append(dict(i=i,h=h,orders=policy.plan(m,decisions[str(h)]["enable"])))
            chain=seal(RUN/f"round-{n:02}.json",dict(previous=chain,fit=fit,
                     decisions=decisions,targets=targets),verify)
            for t in targets:
                i,h=t["i"],t["h"]
                results={k:score.returns(i,h,t["orders"][k]) for k in policy.ARMS}
                memory[h].append(dict(exit=results["spy"]["exit"],gap=results["gate"]["net"]-results["spy"]["net"]))
                rows.extend(dict(round=n,h=h,i=i,arm=k,**v) for k,v in results.items())
            for h in HORIZONS:
                rounds.append(dict(round=n,h=h,first=months[start]["entry"],last_entry=months[start+11]["entry"],
                    fit_n=fit["n"],fit_last=fit["last"],**decisions[str(h)],
                    **{k:fmean(r["net"] for r in rows if r["h"]==h and r["round"]==n and r["arm"]==k)
                       for k in policy.ARMS}))
            print(n,chain[:12],flush=True)
        metrics={str(h):analysis([r for r in rows if r["h"]==h],h) for h in HORIZONS}
        validation_data,errors=validation.report(data,EVENTS)
        firms={v["cik"] for m in months for v in m["stocks"].values()}
        result=dict(protocol=head,head=chain,ledger=digest(rows),errors=digest(errors),
            metrics=metrics,validation=validation_data,rounds=rounds,coverage=coverage(months),
            firms=len(firms),cases_in_panel=sum(e["cik"] in firms for e in EVENTS),
            first=months[0]["entry"],last=months[-1]["entry"],end=p["months"][-1]["entry"])
        key=seal(RUN/"result.json",result,verify)
        from research_export import table
        table(RUN/"cohorts.csv",rows)
        table(RUN/"forecasts.csv",errors)
        for k in ("coverage","rounds"):
            table(RUN/(k+".csv"),result[k])
        table(RUN/"cases.csv",validation_data["cases"])
        table(RUN/"forecast-test.csv",[dict(group=k,**v) for k,v in validation_data["metrics"].items()])
        for k in ("stats","tests"):
            table(RUN/(k+".csv"),[dict(h=h,name=name,**v) for h,entry in metrics.items()
                                  for name,v in entry[k].items()])
        print("verified" if verify else "sealed",key,flush=True)
