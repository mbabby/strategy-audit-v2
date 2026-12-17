"""Independent local ledger audit. No imports from the platform or model access."""
import csv
from collections import defaultdict, Counter
import json
from math import isclose
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1] / "core/runs/factors"


def read_csv(name):
    with (ROOT/name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def check(ok, label):
    if not ok:
        raise ValueError(label)


def leg(stocks, spec):
    name, side = spec
    values = {s: float(r[name]) for s, r in stocks.items()}
    lookup = {}
    i = 0
    for v, count in sorted(Counter(values.values()).items()):
        p = (i+count/2)/len(stocks)
        lookup[v] = p if side == "high" else 1-p
        i += count
    return {s: lookup[v] for s, v in values.items()}


def winners(scores):
    return sorted(sorted(scores), key=scores.get, reverse=True)[:len(scores)//5]


def verify():
    obs = defaultdict(dict)
    for r in read_csv("observations.csv"):
        check(not r["filed"] or r["filed"] < r["signal"], "future filing")
        check(r["symbol"] not in obs[r["signal"]], "duplicate")
        obs[r["signal"]][r["symbol"]] = r
    final = json.loads((ROOT/"result.json").read_text())["payload"]
    expected = {r["id"]: r for r in final["results"] if "idea" in r}
    months = read_csv("monthly.csv")
    seen = set()
    spread = defaultdict(list)
    subset = defaultdict(list)
    extra = json.loads((ROOT.parents[1]/"data/factors/prices.json").read_text())["files"]
    for row in months:
        key = row["id"], row["signal"]
        check(key not in seen, "duplicate month")
        seen.add(key)
        result = expected[key[0]]
        idea = result["idea"]
        stocks = {s: o for s, o in obs[key[1]].items() if result["arm"] == "price" or o["filed"]}
        a, b = (leg(stocks, x) for x in idea["legs"])
        joint = {s: dict(weakest=min(a[s], b[s]), product=a[s]*b[s],
                         mean=(a[s]+b[s])/2)[idea["operation"]] for s in stocks}
        chosen = winners(joint)
        check(chosen == json.loads(row["symbols"]), ("basket", key))

        def income(s, late, cost):
            item = stocks[s]
            r = float(item["late" if late else "now"])
            state = item["late_state" if late else "state"]
            if state == "ok":
                return r-(1+r)*2*cost/(10000+cost)
            return {"lost": -1., "cash": 0.}[state]

        for column, basket, cost in (("net", chosen, 10), ("double", chosen, 20),
             ("baseline", stocks, 0), ("late", chosen, 10), ("late_base", stocks, 0),
             ("left", winners(a), 10), ("right", winners(b), 10)):
            actual = fmean(income(s, column.startswith("late"), cost) for s in basket)
            check(isclose(actual, float(row[column]), abs_tol=1e-12), (key, column))
        # Post hoc sensitivity only. Hold membership timing fixed, remove supplementary prices.
        if result["arm"] == "price":
            original = {s: o for s, o in stocks.items() if s not in extra}
            x, y = (leg(original, field) for field in idea["legs"])
            values = {s: dict(weakest=min(x[s], y[s]), product=x[s]*y[s],
                              mean=(x[s]+y[s])/2)[idea["operation"]] for s in original}
            edge = (fmean(income(s, False, 10) for s in winners(values))
                    - fmean(income(s, False, 0) for s in original))
            subset[key[0], row["period"]].append(edge)
        spread[key[0], row["period"]].append(float(row["net"])-float(row["baseline"]))
    check(seen == {(k, d) for k in expected for d in obs}, "incomplete ledger")
    for (k, phase), values in spread.items():
        check(isclose(fmean(values), expected[k]["report"][phase]["excess"], abs_tol=1e-12), (k, phase))
    for k, values in sorted(subset.items()):
        print("without / with supplementary prices (bp)", k, round(fmean(values)*1e4, 2),
              round(fmean(spread[k])*1e4, 2))
    print("verified", len(seen), "portfolio months,", len(spread), "period means")


if __name__ == "__main__":
    verify()
