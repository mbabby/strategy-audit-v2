"""Time and issuer partitions. No labels are used to assign a company."""
from pathlib import Path
from evaluation import design as old
from evaluation.score import DESIGN
from cognition import forecast, panel
from cognition.archive import DOC, HOME, read, save, digest
from earning import accounts
from evolution.sources import checksum

ROOT = Path(__file__).resolve().parent
RUN = HOME.parent / "apprentice"
MODEL = "gpt-6.3-astra"
DEV = (2014,2015,2016,2017,2018)
TEST = (2020,2021,2022,2023)
AXES = ("evidence","direction","magnitude")
ARMS = "CDE"
REPEATS = 3
LIMIT = old.LIMIT
SOURCE = ("v22-training.json","v22-inputs.json","v23-design.json","v19-cohorts.csv")


def require(ok, reason):
    if not ok:
        raise ValueError("V24 "+reason)


def pool():
    meta = read(DOC / SOURCE[2])
    require(digest(meta)==DESIGN,"V23 changed")
    for name in (SOURCE[0],SOURCE[1],SOURCE[3]):
        require(checksum(DOC/name)==meta["files"][name],"source changed")
    return read(DOC/SOURCE[0])


def training(rows, excluded, cutoff):
    return [r for r in rows if r["cik"] not in excluded and r["reported"]
            and r["filed"] < r["reported"] < cutoff]


def cohorts():
    rows = pool()
    idx = {r["acc"]:r for r in rows}
    prior = read(DOC/SOURCE[1])["sample"]["payload"]["ids"]
    old_years = read(DOC/SOURCE[2])["rounds"]
    seen = {idx[a]["cik"] for a in prior}
    seen.update(idx[r["acc"]]["cik"] for y in old_years.values() for r in y["rows"])
    excluded = {r["cik"] for r in rows} - seen
    groups = {y:[idx[r["acc"]] for r in old_years[str(y)]["rows"]] for y in DEV}
    used = set()
    options = {y:{r["cik"] for r in rows if r["year"]==y} & excluded for y in TEST}
    for y in sorted(TEST,key=lambda y:(len(options[y]),y)):
        # The published capacity check used this issuer ordering, before scoring.
        import hashlib
        ordered = sorted(options[y]-used,key=lambda c:hashlib.sha256(f"feasibility:{y}:{c}".encode()).digest())
        require(len(ordered)>=10,"not enough issuers")
        groups[y] = [min((x for x in rows if x["cik"]==c and x["year"]==y),
                         key=lambda x:(x["filed"],x["acc"])) for c in ordered[:10]]
        used.update(ordered[:10])
    require(len(excluded)==99 and len(used)==40 and not used & seen,"issuer leakage")
    return groups, excluded


def inputs(i, r, baseline):
    return dict(id=i,prior=old.bp(r["trend"]),margin=old.bp([r["level"][1]])[0],
                fcf_assets=old.bp([r["level"][2]/r["assets"]])[0],baseline=old.bp(baseline))


def assemble():
    rows = pool()
    groups, excluded = cohorts()
    plans = {}
    for year in DEV+TEST:
        cutoff = f"{year}-01-01"
        known = training(rows,excluded,cutoff)
        model = forecast.train(known,cutoff)
        require(model["n"]==len(known) and all(r["cik"] not in excluded for r in known),"fit")
        cases = []
        for i,r in enumerate(groups[year],1):
            require(r["filed"][:4]==str(year),"signal")
            cases.append(dict(acc=r["acc"],cik=r["cik"],filed=r["filed"],
                              base=inputs(i,r,forecast.numeric(r,model))))
        plans[str(year)] = dict(n=len(known),latest=model["last"],
            training=digest([r["acc"] for r in known]),cases=cases)
    return plans


def prepare():
    plans = assemble()
    annual, meta = accounts.load("annual")
    source = read(DOC/SOURCE[1])["sample"]["payload"]
    parts = read(HOME/"passages.json")["rows"]
    require(meta["sha"]==source["source"] and digest(parts)==source["passages"],"archive")
    by_acc = {x["acc"]:x for x in annual}
    facts = {r["acc"]:r for r in pool()}
    blind = {}
    for y,plan in plans.items():
        packets = []
        for info in plan["cases"]:
            acc = info["acc"]
            f, r = by_acc[acc], facts[acc]
            require(f["cik"]==r["cik"] and panel.features(f)==
                    {k:r[k] for k in ("level","assets","trend","typical")},"facts")
            x = info["base"].copy()
            info.update(name=f["name"],sic=f["sic"])
            for key,role in (("pos","main"),("neg","bear")):
                excerpts = parts[acc][role][:2]
                x[key] = [panel.clean(p["text"],f["name"]) for p in excerpts]
                require(excerpts and all(x[key]), "no evidence")
                info[key] = [dict(section=p["section"],sha=digest(p)) for p in excerpts]
            packets.append(x)
        blind[y] = packets
        plan["blind"] = digest(packets)
    return plans,blind


def code():
    sources = list(ROOT.glob("*.py")) + [ROOT.parent / f for f in (
        "evaluation/design.py","evaluation/score.py","evaluation/infer.py",
        "cognition/forecast.py","cognition/panel.py","earning/model.py","factors/study.py")]
    return {str(p.relative_to(ROOT.parent)):checksum(p) for p in sources}


def protocol(plans):
    return dict(model=MODEL,effort="medium",axes=list(AXES),generations=3,
        dev=list(DEV),test=list(TEST),repeats=REPEATS,arms="ABCDE",limit=LIMIT,
        primary="D minus C, lower equal-year normalized absolute loss is better",
        gate="38/40, D >=3% lower vs C and B, below A and E, >=3 years vs C, no metric >1.05 B",
        memory="matured before next January boundary; E rotates complete outcome triples within year",
        schedule="2014-15 seed; validation 2016-18 selected after next fiscal disclosure; freeze Jan 2020",
        budget=dict(seed=2,proposal=9,development=27,heldout=48,review=4),
        data={p:checksum(DOC/p) for p in SOURCE},code=code(),years=plans)
