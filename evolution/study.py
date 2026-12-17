"""Lock both model replies before each window and all generations before final scoring."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean

from foundation import catalog
from foundation.ingest import market, read
from factors.data import digest
from factors.study import seal
from research_export import table
from .sources import RUN
from . import panel, learning as ai, evaluate as ev

RESULT = RUN/"result.json"
LOCKED = RUN/"frozen.json"


def design():
    files = list(Path(__file__).parent.glob("*.py"))
    files.extend(Path(__file__).parents[1]/"factors"/f for f in
                 ("ideas.py","panel.py","study.py","evaluate.py","filings.py","data.py"))
    return dict(inputs=digest(read(panel.META)), model=ai.MODEL, periods=ev.STAGES,
                budget=ev.BUDGET, parents=ai.seeds(),
                code={p.parent.name+"/"+p.name:market.sha(p.read_bytes()) for p in files})


def coverage(months):
    rows = []
    issuers = set()
    for m in months:
        stocks = m["stocks"]
        issuers.update(v["cik"] for v in stocks.values())
        states = [v["now"]["state"] for v in stocks.values()]
        rows.append(dict(signal=m["signal"], members=m["members"], price=m["price"],
                         identified=m["identified"], joint=len(stocks), cash=states.count("cash"),
                         merger=states.count("merger"), unresolved=states.count("unresolved")))
    info = read(panel.META)["info"]
    stats = {k:sum(x[k] for x in rows) for k in rows[0] if k!="signal"}
    stats.update(issuers=len(issuers), records=info["matched_records"],
                 labels=len(info["inventory"]), months=len(rows))
    for field in ["price","joint"]:
        fractions = [x[field]/x["members"] for x in rows]
        stats["min_"+field], stats["mean_"+field] = min(fractions), fmean(fractions)
    return stats, rows


def ask(path, context, locked, parent):
    if path.exists() or locked:
        answer = read(path)["payload"]["answer"]
    else:
        answer = ai.propose(context)
    payload = dict(context=context, answer=answer, parent=parent)
    seal(path, payload, locked)
    return payload


def run_rules(prepared, rules):
    return {s:[ev.portfolio(m, rules[s]) for m in prepared] for s in ai.SLOTS}


def memories(rows, stage):
    if not 0 <= stage < ai.ROUNDS:
        raise ValueError("only completed development windows can enter memory")
    return dict(period=ev.STAGES[stage], scores={s:ev.feedback(rows[s]) for s in ai.SLOTS})


def evolve(months, protocol, verify):
    locked = verify or LOCKED.exists()
    chain = seal(RUN/"protocol.json",protocol,locked)
    history = {a:[protocol["parents"]] for a in ai.ARMS}
    seeds = run_rules([ev.prepare(m) for m in ev.window(months,0)],protocol["parents"])
    memory = {a:[memories(seeds,0)] for a in ai.ARMS}
    generations = []
    for g in range(1,ai.ROUNDS+1):
        print("generation",g,"inputs through",ev.STAGES[g-1][1],flush=True)
        fixed = locked or (RUN/f"round{g}.json").exists()
        with ThreadPoolExecutor(2) as pool:
            jobs = {a:pool.submit(ask, RUN/f"{a}{g}.json",ai.context(a,history[a],memory[a]),
                                  fixed, chain) for a in ai.ARMS}
            pair = {a:job.result() for a,job in jobs.items()}
        children = {a:ai.validate(pair[a]["answer"],history[a][-1],history[a]) for a in ai.ARMS}
        chain = seal(RUN/f"round{g}.json",dict(pair=pair,children=children),fixed)
        prepared = [ev.prepare(m) for m in ev.window(months,g)]
        rows, changes = {}, {}
        for a in ai.ARMS:
            parents = run_rules(prepared,history[a][-1])
            history[a].append({s:v["rule"] for s,v in children[a].items()})
            rows[a] = run_rules(prepared,history[a][-1])
            changes[a] = {s:ev.summarize(rows[a][s])["excess"]-ev.summarize(parents[s])["excess"]
                          for s in ai.SLOTS}
            if g < ai.ROUNDS:
                memory[a].append(memories(rows[a],g))
        comparison,_ = ev.compare(rows)
        generations.append(dict(g=g,chain=chain,children=children,development=comparison,
                         change=changes, stats={a:{s:ev.summarize(v) for s,v in r.items()}
                                                for a,r in rows.items()}))
    frozen = dict(generations=generations, memory=memory, protocol=digest(protocol))
    return generations,seal(LOCKED,frozen,locked)


def experiment(verify=False):
    if RESULT.exists() and not verify:
        raise ValueError("已开封，仅允许 evolve verify")
    if verify and not RESULT.exists():
        raise FileNotFoundError(RESULT)
    months = panel.build(True) if verify else panel.load()
    protocol = design()
    generations, fingerprint = evolve(months,protocol,verify)
    print("frozen",fingerprint,flush=True)
    stats, coverage_rows = coverage(months)
    test = [ev.prepare(m) for m in ev.window(months,-1)]
    original = run_rules(test,protocol["parents"])
    seed = fmean(ev.summarize(r)["excess"] for r in original.values())
    ledgers, trials, comparison, differences = [], [], [], []
    previous = {a:original for a in ai.ARMS}
    for gen in generations:
        pair = {}
        for arm in ai.ARMS:
            kids = gen["children"][arm]
            pair[arm] = run_rules(test,{s:k["rule"] for s,k in kids.items()})
            for slot,kid in kids.items():
                rows = pair[arm][slot]
                dev = gen["stats"][arm][slot]
                report = ev.grade(rows,dev,kid["valid"],stats)
                parent = ev.summarize(previous[arm][slot])["excess"]
                trials.append(dict(g=gen["g"],arm=arm,slot=slot,valid=kid["valid"],
                     development=dev["excess"],dev_improvement=gen["change"][arm][slot],
                     improvement=report["excess"]-parent,**report))
                ledgers.extend(dict(g=gen["g"],arm=arm,slot=slot,**r) for r in rows)
        previous = pair
        result,delta = ev.compare(pair)
        differences.append(delta)
        comparison.append(dict(g=gen["g"],development=gen["development"],holdout=result))
    paired = [fmean(x) for x in zip(*differences)]
    overall = dict(difference=fmean(paired),interval=ev.confidence(paired),seed=seed,
                   passed=sum(not r["failed"] for r in trials),valid=sum(r["valid"] for r in trials))
    data = dict(frozen=fingerprint,coverage=stats,comparison=comparison,overall=overall,
                trials=trials,ledger=digest(ledgers),coverage_hash=digest(coverage_rows))
    signature = seal(RESULT,data,verify)
    table(RUN/"trials.csv",trials)
    table(RUN/"coverage.csv",coverage_rows)
    table(RUN/"holdings.csv",ledgers)
    table(RUN/"universe.csv",[dict(label=k,**v) for k,v in read(panel.META)["info"]["inventory"].items()])
    table(RUN/"exits.csv",[dict(signal=m["signal"],label=s,accession=r["accession"],**r["now"])
          for m in months for s,r in m["stocks"].items() if r["now"]["state"]!="ok"])
    print("verified" if verify else "sealed",signature,stats,comparison,overall)


def view():
    if not RESULT.exists():
        return {}
    data = read(RESULT)["payload"]
    signature = seal(RESULT,data,True)
    frozen = read(LOCKED)["payload"]
    if digest(frozen)!=data["frozen"]:
        raise ValueError("proposal mismatch")
    return dict(signature=signature,**data,proposals=[g["children"] for g in frozen["generations"]])


def run(task):
    with catalog.lock():
        if task=="build":
            print(coverage(panel.build())[0])
        else:
            experiment(task=="verify")
