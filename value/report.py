"""Public, offline checks. Supplementary tests do not change the sealed selection."""
import csv
from statistics import fmean
from math import isclose
from factors.data import digest
from foundation.ingest import read
from recovery.paper import load as checked
from research_export import table
from .accounts import DOC,RUN,HOME
from . import study,panel,portfolio,library

FILES=("cohorts","choices","rounds","coverage","metrics","comparisons","diagnostics","calibration")


def snapshot(public=False):
    path=RUN/"result.json"
    local=not public and path.exists()
    obj=checked(path if local else DOC/"v19-snapshot.json")
    return dict(**obj["payload"],sha=obj["sha"],local=local)


def require(condition,label):
    if not condition:
        raise ValueError("V19 validation: "+label)


def ledger(path):
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            yield {k:(v if k in ("entry","exit","arm") else int(v) if k in
                    ("round","h","i","count","missing","mergers","unresolved")
                    else float(v)) for k,v in r.items()}


def audit():
    d=snapshot(True)
    manifest=read(DOC/"v19-checksums.json")
    require(d["sha"]==manifest["result"] and d["cards"]==library.CARDS,"archive")
    from evolution.sources import checksum
    inputs=read(DOC/"v19-inputs.json")
    for record in inputs.values():
        require(digest(record["payload"])==record["sha"],"input hashes")
    protocol=inputs["protocol"]["payload"]
    require(inputs["protocol"]["sha"]==d["protocol"] and protocol["panel"]==inputs["panel"]["sha"]
            and inputs["panel"]["payload"]["source"]==inputs["annual"]["sha"]
            and protocol["sources"]==digest(library.CARDS) and protocol["terms"]==portfolio.deals.TERMS,"inputs")
    for name in FILES:
        require(checksum(DOC/f"v19-{name}.csv")==manifest[name],name)
    rows=list(ledger(DOC/"v19-cohorts.csv"))
    require(digest(rows)==d["ledger"],"ledger")
    require(len(d["coverage"])==120 and len(d["choices"])==len(d["years"])==40,"periods")
    for h in panel.HORIZONS:
        sample=d["samples"][str(h)]
        decisions=[x for x in d["choices"] if x["h"]==h]
        years=[x for x in d["years"] if x["h"]==h]
        require(len(decisions)==len(years)==10,"rounds")
        for n,(r,y) in enumerate(zip(decisions,years)):
            require(r["round"]==y["round"]==n+1 and r["cutoff"]==d["coverage"][n*12]["day"],"signal")
            history=[v for v in rows if v["arm"]=="spy" and v["h"]==h and v["exit"]<r["cutoff"]][-60:]
            require(r["n"]==len(history) and r["end"]==(history[-1]["exit"] if history else None),"maturity")
            expected="25" if r["n"]<12 else max(portfolio.LEVELS,key=r["scores"].get)
            require(r["chosen"]==expected,"choice")
        cohort=[r for r in rows if r["h"]==h]
        for name in study.NAMES:
            group=[r for r in cohort if r["arm"]==name]
            require([r["i"] for r in group]==list(range(120)),name)
            for y in years:
                values=[r["net"] for r in group if r["round"]==y["round"]]
                require(len(values)==12 and isclose(y[name],fmean(values),abs_tol=1e-12),"round mean")
        require(study.analysis(cohort,h)==sample,"metrics")
    print("V19 audit OK",len(rows),"returns",d["sha"])


def diagnose():
    # Invest unused slots in SPY, selling at the later stock entry or at expiry.
    # Match both entry dates and budgets, charging both sides on each SPY leg.
    p,sha=panel.load()
    protocol=checked(RUN/"protocol.json")
    require(sha==protocol["payload"]["panel"],"panel")
    p["rights"]=protocol["payload"]["events"]
    scorer=portfolio.Scorer(p)
    m=p["months"]
    fee=(1-portfolio.FEE)/(1+portfolio.FEE)
    def index(a,b):
        return 1 if a==b else fee*p["quotes"]["SPY"][b][0]/p["quotes"]["SPY"][a][0]
    chain=protocol["sha"]
    output=[]
    for y in range(1,11):
        batch=checked(RUN/f"batch-{y:02}.json")
        require(batch["payload"]["previous"]==chain,"chain")
        chain=batch["sha"]
        for t in batch["payload"]["targets"]:
            i,h=t["i"],t["h"]
            start,end=m[i]["entry"],m[i+h]["entry"]
            for key in ("spy","quality","fixed","fixed_matched","learned","matched"):
                total=index(start,end)
                for j,s,w in t["paths"][key]:
                    buy=m[j]["entry"]
                    factor,status=scorer.gross(s,buy,end)
                    if factor is not None:
                        total+=w*(index(start,buy)*factor*fee-index(start,end))
                output.append(dict(round=y,h=h,i=i,arm=key,net=total-1))
    require(chain==snapshot()["head"],"batch head")
    diagnostics=[]
    for h in panel.HORIZONS:
        groups={k:[r for r in output if r["h"]==h and r["arm"]==k] for k in {r["arm"] for r in output}}
        for k,b in (("quality","spy"),("fixed","spy"),("learned","spy"),("learned","matched"),("fixed","fixed_matched")):
            diagnostics.append(dict(h=h,arm=k,base=b,net=fmean(r["net"] for r in groups[k]),
                    **study.paired(groups[k],groups[b],h)))
    from .calibration import check
    table(RUN/"calibration.csv",check(p,scorer))
    table(RUN/"diagnostics.csv",diagnostics)
    print("SPY idle capital sensitivity",len(diagnostics))


def export():
    from evolution.sources import checksum
    d=snapshot()
    require(d["local"],"local result missing")
    diagnose()
    (DOC/"v19-snapshot.json").write_bytes((RUN/"result.json").read_bytes())
    sums={"result":d["sha"]}
    for name in FILES:
        path=DOC/f"v19-{name}.csv"
        path.write_text((RUN/f"{name}.csv").read_text(encoding="utf-8-sig"),encoding="utf-8")
        sums[name]=checksum(path)
    from foundation.ingest import save
    save(DOC/"v19-checksums.json",sums)
    save(DOC/"v19-inputs.json",dict(protocol=checked(RUN/"protocol.json"),
        annual=checked(HOME/"source.json"),panel=checked(HOME/"panel.json")))
    audit()
