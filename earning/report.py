"""Public summaries, checkable observations and as-of company records."""
import csv
import json
from datetime import date
from statistics import fmean
from evolution.sources import checksum
from factors.data import digest
from foundation.ingest import read,save
from recovery.paper import load as checked
from . import panel,study,policy,validation,exits
from .accounts import HOME,RUN,DOC

FILES=("cases","rounds","forecasts","coverage","cohorts","forecast-test","stats","tests","diagnostics")


def snapshot(public=False):
    path=RUN/"result.json"
    local=not public and path.exists()
    data=checked(path if local else DOC/"v20-snapshot.json")
    return dict(**data["payload"],local=local,sha=data["sha"])


def inspect(ticker,asof):
    date.fromisoformat(asof)
    d=panel.load()[0]
    if not d["months"][0]["signal"]<=asof<=d["months"][-1]["signal"]:
        raise ValueError("outside the historical research window")
    i=max(i for i,m in enumerate(d["months"]) if m["signal"]<=asof)
    m=d["months"][i]
    x=m["stocks"].get(ticker)
    if x is None:
        return dict(signal=m["signal"],ticker=ticker,status="unavailable")
    return dict(**x,signal=m["signal"],ticker=ticker,model=d["fits"][i//12]["cutoff"],
        blocked=policy.blocked(x),forecast_yield=x["pred"]/x["cap"],hurdle=policy.hurdle(m),
        in_gate=ticker in dict(policy.plan(m,True)["cash"]))


def records(key):
    with (DOC/f"v20-{key}.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            yield {k:(s if k in ("arm","entry","exit","acc","signal","filed","target")
                      else s=="True" if k=="blocked" else json.loads(s)) for k,s in row.items()}


def check(condition,reason):
    if not condition:
        raise ValueError("V20 "+reason)


def audit():
    d=snapshot(True)
    meta=read(DOC/"v20-inputs.json")
    check(meta["result"]==d["sha"],"result")
    for k in FILES:
        check(checksum(DOC/f"v20-{k}.csv")==meta["csv"][k],k)
    for name in ("protocol","predictions","annual"):
        check(digest(meta[name]["payload"])==meta[name]["sha"],name)
    p=meta["protocol"]["payload"]
    check(meta["protocol"]["sha"]==d["protocol"] and p["predictions"]==meta["predictions"]["sha"]
          and meta["predictions"]["payload"]["annual"]==meta["annual"]["sha"],"input chain")
    check(study.EVENTS==p["events"] and exits.TERMS==p["terms"],"events")
    rows=list(records("cohorts"))
    errors=list(records("forecasts"))
    check(len(rows)==5760 and digest(rows)==d["ledger"],"return ledger")
    check(digest(errors)==d["errors"] and len({x["acc"] for x in errors})==len(errors),"forecasts")
    check(all(x["filed"]>x["signal"] for x in errors),"future targets")
    check(len(d["rounds"])==40 and len(d["coverage"])==120,"coverage")
    for k in d["validation"]["metrics"]:
        def keep(x):
            return {"all":True,"flagged":x["blocked"],"clear":not x["blocked"],"strong":x["moat"]>=2,
                    "weak":x["moat"]<2,"trained":x["round"]>1}.get(k,str(x["round"])==k)
        check(validation.performance([x for x in errors if keep(x)])==d["validation"]["metrics"][k],"errors")
    for h in study.HORIZONS:
        sample=[x for x in rows if x["h"]==h]
        check(study.analysis(sample,h)==d["metrics"][str(h)],"stats")
        history=[]
        years=[x for x in d["rounds"] if x["h"]==h]
        check(len(years)==10,"round count")
        for n,y in enumerate(years):
            check(y["round"]==n+1 and y["cutoff"]==d["coverage"][n*12]["day"],"cutoff")
            check(not y["fit_last"] or y["fit_last"]<y["cutoff"],"training")
            decision=policy.active(history,y["cutoff"])
            check(all(y[k]==v for k,v in decision.items()),"decision")
            arms={k:[r for r in sample if r["round"]==n+1 and r["arm"]==k] for k in policy.ARMS}
            for k,g in arms.items():
                check(len(g)==12 and fmean(x["net"] for x in g)==y[k],"annual mean")
            for a,b in zip(arms["gate"],arms["spy"]):
                history.append(dict(exit=a["exit"],gap=a["net"]-b["net"]))
    print("V20 audit OK",len(rows),"returns",len(errors),"forecast pairs",d["sha"])


def export():
    d=snapshot()
    check(d["local"],"local results missing")
    from . import diagnose
    with (RUN/"forecasts.csv").open(encoding="utf-8-sig") as f:
        errors=[dict(acc=r["acc"],target=r["target"],miss=int(r["miss"]),
            actual=float(r["actual"]),pred=float(r["pred"]),last=float(r["last"])) for r in csv.DictReader(f)]
    diagnose.run(errors)
    sums={}
    for k in FILES:
        out=DOC/f"v20-{k}.csv"
        out.write_text((RUN/(k+".csv")).read_text(encoding="utf-8-sig"),encoding="utf-8")
        sums[k]=checksum(out)
    save(DOC/"v20-inputs.json",dict(result=d["sha"],csv=sums,protocol=checked(RUN/"protocol.json"),
        predictions=checked(HOME/"predictions.json"),annual=checked(HOME/"annual.json")))
    (DOC/"v20-snapshot.json").write_bytes((RUN/"result.json").read_bytes())
    audit()
