"""Publish aggregate research only. Do not copy orders, paper ledgers or raw prices."""
import csv
from statistics import fmean
from foundation.ingest import read,save
from research_export import table
from . import study, risk, paper


def diagnose():
    rows={}
    with (study.RUN/"main-decisions.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows[r["day"]]=r
    nav={k:{} for k in ("v16","v17")}
    with (study.RUN/"main-daily.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["arm"] in nav:
                nav[r["arm"]][r["day"]]=float(r["nav"])
    events=[]
    dates=list(rows)
    for e in study.snapshot()["samples"]["main"]["events"]:
        start=dates.index(e["trough"])+1
        window=[rows[d] for d in dates[start:start+63]]
        if len(window)!=63:
            continue
        caps=[]
        for r in window:
            x={k:float(r[k]) for k in ("dd","r5","r20","breadth")}
            x.update({k:r[k]=="True" for k in ("above20","above10")})
            caps.append(risk.bounds(x))
        gains={f"{k}_{n}":v[dates[start+n-1]]/v[e["trough"]]-1 for k,v in nav.items() for n in (5,21,63)}
        events.append(dict(trough=e["trough"],**gains,capped=sum(a<1 for a,b in caps),
            veto=sum(a<b for a,b in caps),**{k:fmean(float(r[k]) for r in window)
            for k in ("v16","v17","restore","brake","monthly")}))
    return events


def publish():
    report=paper.load(study.RUN/"mentors.json")["payload"]
    target=study.PUBLIC.parent
    study.snapshot()
    save(study.PUBLIC,read(study.RUN/"result.json"))
    diag=diagnose()
    save(target/"v17-evidence.json",dict(diagnostic=diag,tests=report["tests"],summary=report["summary"],
         inputs=report["inputs"]))
    table(study.RUN/"diagnostic.csv",diag)
    names=["annual","metrics","monthly","events","diagnostic","mentors","filings"]
    if (study.RUN/"release.json").exists():
        if paper.load(study.RUN/"release.json")["payload"]["parent"]!=study.snapshot()["signature"]:
            raise ValueError("release study mismatch")
        names.append("release")
    for name in names:
        path=study.RUN/(name+".csv")
        (target/("v17-"+path.name)).write_text(path.read_text(encoding="utf-8-sig"),encoding="utf-8")
