"""Read-only release verification, proposal ancestry, masked review and paired company errors."""
from collections import Counter
import json
from statistics import fmean
from apprentice import study
from apprentice.design import ARMS, LIMIT, DEV, TEST, require, prepare, pool, digest
from apprentice.engine import Notebook, load, memories, exam
from apprentice.score import grade
from evaluation.score import compare
from extras.provenance import Trace, Experiment, Feedback, digest as file_digest

PLAN_SHA = "af53380e62d7fc3c66f876129ad72f0efe8f538cb2380528c5a5d99f270e348a"
ARCHIVE_SHA = "f57df493b364ab370165d0c01d12c16c5007f0272d16d90961178d0003b7aceb"


def pin(path, expected):
    require(file_digest(path)==expected,"unexpected release bytes: "+path.name)


def lineage(trials):
    trace = Trace()
    ids = []
    for trial in trials:
        _,last = trace.get_sota_hypothesis_and_experiment()
        require(trial["parent"]==(last.rules if last else []),"lineage")
        choice = trial["selected"]
        hypothesis = trial["proposals"][("first","second")[choice-1]]["hypothesis"] if choice else ""
        trace.hist.append((Experiment(hypothesis,trial["generation"],trial["next"]),Feedback(bool(choice))))
        _,last = trace.get_sota_hypothesis_and_experiment()
        require(trial["next"]==(last.rules if last else []),"invalid rollback")
        ids.append(last.generation if last else 0)
    return ids


def contrasts(trace):
    groups = {}
    for t in trace:
        groups.setdefault((t["year"],tuple(t["parent"])),{})[t["arm"]]=t["loss"][0]
    return [dict(year=y,parent=list(p),values=v,span=max(v.values())-min(v.values()))
            for (y,p),v in groups.items() if len(v)>1]


def provenance(rows,arm,cutoff,plans):
    """Link each visible row to its own filing and to the source of the feedback after the run."""
    seen = memories(rows,arm,cutoff)
    evidence = []
    for year in sorted({x["year"] for x in rows}):
        batch = [x for x in rows if x["year"]==year and x["reported"] and x["reported"]<cutoff]
        if len(batch)<2:
            continue
        cases = plans[str(year)]["cases"]
        for i,x in enumerate(batch):
            source = batch[(i+int(arm=="E"))%len(batch)] if arm!="C" else None
            visible = seen[len(evidence)]
            tags = source["outcome"] if source else ["hidden"]*3
            require(visible["outcome"]==tags and visible["id"]==x["id"],"memory alignment")
            evidence.append(dict(acc=cases[x["id"]-1]["acc"],reported=x["reported"],seen=visible,
                                 actual_tags=x["outcome"],source_acc=cases[source["id"]-1]["acc"] if source else None))
    require(len(seen)==len(evidence),"missing record")
    return evidence


def diagnostic(r,plans,records):
    """Rebuild the exact development memory and count identical outcome triples after rotation."""
    idx = {x["acc"]:x for x in pool() if x["year"] in DEV}
    history = []
    for y in DEV[:2]:
        history.extend(grade(y,plans[str(y)],records[f"seed-{y}"]["reply"]["rows"],"2017-01-01",idx)[1])
    by_arm = {a:list(history) for a in ARMS}
    for t in r["trace"]:
        y,a = t["year"],t["arm"]
        previous = by_arm[a]
        t["examples"] = provenance(previous,a,t["cutoff"],plans)
        visible = memories(previous,a,t["cutoff"])
        truth = memories(previous,"D",t["cutoff"])
        require(len(visible)==t["memory"],"memory count")
        if a=="E":
            t["identical"]=sum(x["outcome"]==y["outcome"] for x,y in zip(visible,truth))
        key = f'dev-{y}-{a}-{t["selected"]}'
        _,batch = grade(y,plans[str(y)],records[key]["reply"]["rows"],t["evaluation_before"],idx)
        t["new_errors"]=dict(Counter(tag for row in batch for tag in row["outcome"]))
        by_arm[a].extend(batch)
    for a in ARMS:
        trials = [t for t in r["trace"] if t["arm"]==a]
        for t,source in zip(trials,lineage(trials)):
            t["ancestor"]=source
    return by_arm


def support(r,records):
    review = {}
    for y in TEST:
        keys = [x["key"] for x in exam(r["policies"]) if x["year"]==y]
        keys.sort(key=lambda key:digest(["blind-review",key]))
        for k,v in zip(keys,records[f"review-{y}"]["reply"]["rows"]):
            j = int(digest([y,int(k[-1])])[:8],16)%10
            review[k,j]=v["verdict"]
    return review


def dashboard(full=False):
    pin(study.PLAN,PLAN_SHA)
    pin(study.RELEASE,ARCHIVE_SHA)
    r = study.audit()
    p = load(study.PLAN)["payload"]
    archive = load(study.RELEASE)["payload"]
    plans = p["years"]
    records = archive["records"]
    if full:
        source,blind = prepare()
        require(source==plans,"raw evidence changed")
        book = Notebook(plans,blind,archive)
        require(study.evaluate(p,book)==r,"local prompt verification")
    diagnostic(r,plans,records)
    r["same_parent"]=contrasts(r["trace"])
    verdicts = support(r,records)
    for i,x in enumerate(r["cases"]):
        j,y = i%10,x["year"]
        case = plans[str(y)]["cases"][j]
        require(x["acc"]==case["acc"],"company")
        x.update(filed=case["filed"],cik=case["cik"],evidence={k:case[k] for k in ("pos","neg")})
        x["prior"] = case["base"]["prior"]
        x["claims"] = {}
        for a in "BCDE":
            keys = [f"test-{y}-{a}-{t}" for t in (1,2,3)]
            x["claims"][a] = [dict(**records[k]["reply"]["rows"][j],review=verdicts.get((k,j))) for k in keys]
        if x["actual"] is None:
            x.update(delta=None,loss=None)
            continue
        x["loss"] = {a:fmean(compare(case["base"]["baseline"],point,x["actual"])["loss"] for point in pts)
                     for a,pts in x["points"].items()}
        x["delta"]=x["loss"]["D"]-x["loss"]["C"]
    r["counts"] = dict(Counter("unresolved" if x["delta"] is None else
                               "win" if x["delta"] < -1e-12 else "loss" if x["delta"] > 1e-12 else "tie"
                               for x in r["cases"]))
    r["leave_company_out"] = {
        x["acc"]:r["delta"]+(f["loss"]["D"]-f["loss"]["C"]-x["delta"])/(f["n"]-1)/len(TEST)
        for f in r["folds"] for x in r["cases"] if x["year"]==f["year"] and x["delta"] is not None}
    return r


def command(args):
    if args.task in ("prepare","infer"):
        if study.RELEASE.exists():
            raise SystemExit("V24 已揭晓。本轮只允许复算，请用 learn audit。")
        if args.task=="prepare":
            return study.freeze()
        pin(study.PLAN,PLAN_SHA)
        return study.run()
    data = dashboard(args.task=="verify")
    if args.task=="inspect":
        case = next((x for x in data["cases"] if x["acc"]==args.acc),None)
        if not case:
            raise SystemExit("请使用 --acc 指定预留样本申报编号")
        data = case
    elif args.task=="memory":
        data = next(t["examples"] for t in data["trace"] if t["arm"]==args.arm and t["generation"]==args.generation)
    elif args.task=="trace":
        data = [{k:v for k,v in t.items() if k!="examples"} for t in data["trace"] if t["arm"]==args.arm]
    elif args.task!="export":
        data = {k:v for k,v in data.items() if k not in ("cases","trace","policies","folds","leave_company_out")}
    print(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))
