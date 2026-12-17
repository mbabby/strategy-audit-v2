"""Only anonymous statistics reach the dashboard and public export."""
from pathlib import Path
from evolution import panel
from factors.study import seal
from factors.data import digest
from foundation.catalog import lock
from foundation.ingest import read,market
from research_export import table
from . import data,study,evaluate,transfer
from .data import RUN

RESULT=RUN/"result.json"
AUX=RUN/"stocks.json"


def summaries(rounds):
    for r in rounds:
        yield dict(year=r["year"],train_end=r["train_end"],front=r["front"],matched=r["matched"],
                   curve=r["curve"],passive=r["passive"],ai=r["ai"]["metrics"],
                   candidates=r["ai"]["train"],feasible=r["ai"]["feasible"],
                   chosen=r["ai"]["key"],random=r["random"]["metrics"])


def flat(result):
    samples=result["samples"]
    for period in ("annual","monthly"):
        key="year" if period=="annual" else "month"
        rows=[]
        for name,r in samples.items():
            if period not in r:
                continue
            rows.extend(dict(sample=name,**{key:x},**{k:v[x] for k,v in r[period].items()})
                        for x in r[period]["ai"])
        yield period,rows
    yield "metrics",[dict(sample=n,arm=k,**v) for n,s in samples.items() for k,v in s["stats"].items()]
    yield "skills",[dict(sample=n,period=k,**v) for n in ("main","final")
                   for k,v in samples[n]["attribution"]["annual"].items()]
    yield "frontier",[dict(year=r["year"],cutoff=r["train_end"],candidate=k,efficient=k in r["curve"],
            primary=k==r["front"],matched=k==r["matched"],**m)
            for r in result["rounds"] for k,m in r["passive"].items()]
    yield "candidates",[dict(year=r["year"],proposal=k,chosen=k==r["chosen"],**m)
            for r in result["rounds"] for k,m in r["candidates"].items()]


def report(us,spot,archive,verify):
    samples={}
    for name in ("main","final","crypto","crypto_final"):
        is_spot=name.startswith("crypto")
        result,paths=(transfer.crypto if is_spot else evaluate.run)(
            spot if is_spot else us,archive["rounds"],name.endswith("final"))
        table(RUN/(name+"-daily.csv"),[dict(arm=a,**r) for a,v in paths.items() for r in v])
        samples[name]=dict(**result,ledger=digest(paths))
    code={Path(m.__file__).name:market.sha(Path(m.__file__).read_bytes()) for m in (transfer,evaluate)}
    code["report.py"]=market.sha(Path(__file__).read_bytes())
    result=dict(samples=samples,rounds=list(summaries(archive["rounds"])),frozen=digest(archive),
                gate=study.GATE,report_code=code)
    sha=seal(RESULT,result,verify)
    for key,rows in flat(result):
        table(RUN/(key+".csv"),rows)
    print("verified" if verify else "reported",sha,"pass",samples["main"]["passed"],flush=True)
    if panel.FILE.exists() or AUX.exists():
        stocks=transfer.stocks(panel.load(),archive["rounds"])
        seal(AUX,dict(source=sha,panel=read(panel.META)["panel"],results=stocks),verify and AUX.exists())
        if stocks["months"]:
            table(RUN/"stocks.csv",stocks["months"])
        print("stock test months",len(stocks["months"]))


def view():
    if not RESULT.exists():
        return {}
    obj=read(RESULT)
    result=obj["payload"]
    if digest(result)!=obj["sha"] or seal(study.FROZEN,read(study.FROZEN)["payload"],True)!=result["frozen"]:
        raise ValueError("invalid archive")
    stocks=None
    if AUX.exists():
        extra=read(AUX)["payload"]
        seal(AUX,extra,True)
        if extra["source"]!=obj["sha"]:
            raise ValueError("incompatible auxiliary test")
        stocks=extra["results"]
    return dict(signature=obj["sha"],stocks=stocks,**result)


def run(action):
    with lock():
        us,spot,sha=data.load(action=="build")
        if action=="build":
            print(len(us["dates"]),len(spot["dates"]),sha)
            return
        verify=action=="verify"
        if action=="report" or (not verify and study.FROZEN.exists()):
            archive=study.frozen(sha)
        else:
            archive=study.evolve(us,sha,verify)
        report(us,spot,archive,verify)
