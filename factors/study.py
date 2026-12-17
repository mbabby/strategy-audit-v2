"""Freeze both research arms before evaluation. Verification never invokes a model."""
from pathlib import Path
from statistics import fmean

from research_export import table
from . import ideas, panel, filings, evaluate
from .data import RUN, market, catalog, read, save, digest, prices

ARMS = ("price", "financial")
FREEZE = RUN / "frozen.json"
FINAL = RUN / "result.json"


def protocol(source):
    root = Path(__file__).parent
    code = {p.name: market.sha(p.read_bytes()) for p in root.glob("*.py")}
    return dict(inputs=source[0], code=code, periods=panel.PERIODS, budget=evaluate.TRIALS,
                model=ideas.MODEL, draws=evaluate.DRAWS, min_coverage=.95, fee_bps=10)


def seal(path, payload, verify):
    value = digest(payload)
    if path.exists():
        obj = read(path)
        if obj["sha"] != value or digest(obj["payload"]) != value:
            raise ValueError("archive changed: " + path.name)
    elif verify:
        raise FileNotFoundError(path)
    else:
        save(path, dict(sha=value, payload=payload))
    return value


def audit(source, months):
    _, hist, _, base, p, reports = source
    coverage = []
    for m in months:
        stocks = m["stocks"]
        coverage.append(dict(signal=m["signal"], period=m["period"], member_date=m["member_date"],
            entry=m["entry"], exit=m["exit"], members=m["count"], prices=len(stocks),
            additional=sum("US."+s not in base for s in stocks),
            reports=sum(bool(r["report"]) for r in stocks.values()),
            no_entry=sum(r["now"][1]=="cash" for r in stocks.values()),
            no_exit=sum(r["now"][1]=="lost" for r in stocks.values())))
    ratios = [r["prices"]/r["members"] for r in coverage]
    summary = dict(first=coverage[0]["signal"], last=coverage[-1]["exit"], history_end=max(hist),
                   extra=len(p["files"]), missing=len(p["failures"]), issuers=reports["issuers"],
                   reporting=len(reports["records"]), filings=sum(map(len, reports["records"].values())),
                   floor=min(ratios), mean=fmean(ratios), months=len(months),
                   available=sum(r["prices"] for r in coverage), possible=sum(r["members"] for r in coverage),
                   added=sum(r["additional"] for r in coverage), matched=sum(r["reports"] for r in coverage),
                   no_exit=sum(r["no_exit"] for r in coverage), no_entry=sum(r["no_entry"] for r in coverage))
    return summary, coverage


def experiment(verify=False):
    if FINAL.exists() and not verify:
        raise ValueError("已开封，仅允许 factors verify")
    source = panel.inputs()
    previous = verify or FREEZE.exists()
    if verify and not FINAL.exists():
        raise FileNotFoundError(FINAL)
    design = protocol(source)
    seal(RUN/"protocol.json", design, previous)
    train = panel.build(source, ["train"])
    proposals = {}
    for arm in ARMS:
        context = ideas.discover(train, arm == "financial")
        path = RUN / (arm+".json")
        if previous or path.exists():
            answer = read(path)["payload"]["answer"]
        else:
            print("propose", arm, flush=True)
            answer = ideas.propose(context)
        record = dict(context=context, answer=answer, design=digest(design))
        seal(path, record, previous)
        proposals[arm] = record
    frozen = seal(FREEZE, proposals, previous)
    print("frozen", frozen, flush=True)
    months = train + panel.build(source, ["check", "test"])
    summary, coverage = audit(source, months)
    results, ledger = [], []
    for arm, record in proposals.items():
        for i, idea in enumerate(ideas.validated(record["answer"], record["context"]), 1):
            key = arm[0].upper()+str(i)
            if not idea:
                results.append(dict(id=key, arm=arm, failed=["重复或无效"], passed=False))
                continue
            outcome, rows = evaluate.assess(months, idea, arm == "financial")
            ledger.extend(dict(id=key, **r) for r in rows)
            results.append(dict(id=key, arm=arm, idea=idea, **outcome))
    result = dict(summary=summary, coverage=coverage, results=results, frozen=frozen,
                  panel=digest(months), ledger=digest(ledger))
    signature = seal(FINAL, result, verify)
    table(RUN/"coverage.csv", coverage)
    table(RUN/"monthly.csv", ledger)
    table(RUN/"observations.csv", [dict(signal=m["signal"], symbol=s, **r["x"],
          filed=(r["report"] or {}).get("filed"), accession=(r["report"] or {}).get("accession"),
          now=r["now"][0], state=r["now"][1], late=r["late"][0], late_state=r["late"][1])
          for m in months for s, r in m["stocks"].items()])
    table(RUN/"summary.csv", [dict(id=r["id"], arm=r["arm"], phase=p, **v,
          failed=r["failed"], passed=r["passed"]) for r in results for p,v in r.get("report", {}).items()])
    print("verified" if verify else "sealed", signature, summary)
    for row in results:
        print(row["id"], row.get("report", {}).get("test"), row["failed"])


def view():
    if not FINAL.exists():
        return {}
    obj = read(FINAL)
    payload = obj["payload"]
    if digest(payload) != obj["sha"] or seal(FREEZE, read(FREEZE)["payload"], True) != payload["frozen"]:
        raise ValueError("invalid archive")
    return dict(signature=obj["sha"], **payload)


def run(task):
    with catalog.lock():
        if task == "build":
            prices()
            reports = filings.build_reports()
            print("issuers", reports["issuers"], "with usable reports", len(reports["records"]))
        else:
            experiment(task == "verify")
