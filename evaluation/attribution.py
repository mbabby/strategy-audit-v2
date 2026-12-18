"""Matched contrasts on frozen historical cohorts, never on live accounts."""
import csv
from pathlib import Path
from statistics import fmean
from recovery.paper import load
from .design import DOC, RUN, read, require


def table(name):
    with (DOC / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cohorts(version):
    rows = table(f"v{version}-cohorts.csv")
    index = {(int(r["h"]),int(r["i"]),r["arm"]):r for r in rows}
    require(len(rows) == len(index), "duplicate cohorts")
    return index


def portfolios():
    old, new = cohorts(19), cohorts(21)
    summaries, paired = {}, []
    for h in (1,3,12,36):
        pairs = []
        for i in range(120):
            a = old[h,i,"quality"]
            b = new[h,i,"legacy"]
            require(all(a[k] == b[k] for k in ("entry","exit","net","stress","delay","loss")), "V19 changed")
            def get(source, arm):
                row = source[h,i,arm]
                require((a["entry"],a["exit"]) == (row["entry"],row["exit"]), "misaligned dates")
                return float(row["net"])
            base = float(a["net"])
            stock = new[h,i,"learned"]
            pairs.append(dict(h=h, i=i, entry=a["entry"], exit=a["exit"], v19=base,
                              spy=get(old,"spy"), v21=get(new,"learned"),
                              selection=base-get(old,"universe"),
                              valuation=get(old,"fixed")-get(old,"fixed_matched"),
                              timing=get(old,"matched")-base,
                              sizing=get(new,"learned")-base,
                              missing=int(stock["missing"]), unresolved=int(stock["unresolved"])))
        paired.extend(pairs)
        out = {k:fmean(p[k] for p in pairs) for k in ("v19","spy","v21","selection","valuation","timing","sizing")}
        for k in ("missing","unresolved"):
            out[k] = sum(p[k] for p in pairs)
        summaries[str(h)] = out
    metrics = {r["arm"]:{k:float(r[k]) for k in ("cagr","drawdown","underwater","turnover")}
               for r in table("v17-metrics.csv") if r["sample"] == "main"}
    history = [dict(year=int(r["period"]), risk=float(r["v17"])-float(r["v16"]),
                    active=float(r["v17"])-float(r["passive"]))
               for r in table("v17-annual.csv") if r["sample"] == "main"]
    require(len(history) == 10, "risk years")
    return dict(horizons=summaries, risk=metrics, history=history), paired


def positions():
    """Link a prior simulated target to its exact filing only. Never infer a missing position."""
    path = RUN.parents[1] / "runs/reading"
    if not (path / "round-01.json").exists():
        return None
    snap = load(DOC / "v21-snapshot.json")["payload"]
    head = snap["protocol"]
    result = []
    for y in range(1,11):
        batch = load(path / f"round-{y:02}.json")
        require(head == batch["payload"]["previous"], "position chain")
        head = batch["sha"]
        for t in batch["payload"]["targets"]:
            legacy = dict(t["orders"]["legacy"])
            for ticker, weight in t["orders"]["learned"]:
                p = t["positions"].get(ticker)
                if p:
                    result.append((t["i"],p["acc"],p["signal"],ticker,legacy[ticker],weight))
    require(head == snap["head"], "position seal")
    return result


def paper():
    """Read only a locally specified pair of registered simulation journals."""
    settings = RUN / "paper.local"
    if not settings.exists():
        return {}
    result = {}
    for k, book in (("v16","ai"),("v17","v17")):
        spec = read(settings)[k]
        path = Path(spec["path"])
        reg = load(path / "registration.json")
        prev = reg["payload"]
        require(reg["sha"] == spec["sha"] and prev["simulation"] is True, "paper identity")
        chain = [reg["sha"]]
        for day in sorted((path / "days").glob("*.json")):
            obj = load(day)
            row = obj["payload"]
            require(row["previous"] == chain[-1] and row["end"] == day.stem == prev["pending"]["day"]
                    and row["end"] > prev["end"], "paper sequence")
            chain.append(obj["sha"])
            prev = row
        cp = load(path / "checkpoint.json")["payload"]
        require(0 <= cp["count"] < len(chain) and chain[cp["count"]] == cp["head"], "paper tail")
        result[k] = dict(n=len(chain)-1, end=prev["end"], nav=prev["states"][book]["nav"])
    return result
