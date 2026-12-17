"""Re-rank the frozen observations with only the standard library. No model calls."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from math import isclose
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1]/"core"
RUN = ROOT/"runs/evolution"


def check(value, msg):
    if not value:
        raise ValueError(msg)


def leg(stocks, code):
    side, field = code.split("_",1)
    x = {s:r["x"][field] for s,r in stocks.items()}
    i, lookup = 0, {}
    for value,n in sorted(Counter(x.values()).items()):
        percentile = (i+n/2)/len(x)
        lookup[value] = percentile if side=="high" else 1-percentile
        i += n
    return {s:lookup[v] for s,v in x.items()}


def pick(scores):
    return sorted(sorted(scores),key=scores.get,reverse=True)[:len(scores)//5]


def audit(row, stocks, rule):
    a,b = [leg(stocks,rule[k]) for k in ("first","second")]
    values = {s:{"product":a[s]*b[s],"weakest":min(a[s],b[s]),
                 "mean":(a[s]+b[s])/2}[rule["op"]] for s in a}
    chosen = pick(values)
    check(chosen == json.loads(row["symbols"]), "selection mismatch")

    def mean(names, fee=10, period="now", adverse=False):
        def net(v):
            if v["state"]=="cash":
                return 0.
            r = v["stress" if adverse else "r"]
            return r-(1+r)*2*fee/(10000+fee)
        return fmean(net(stocks[s][period]) for s in names)

    peers = defaultdict(list)
    for s,r in stocks.items():
        peers[r["sic"][:2]].append(s)
    paired = []
    for s in chosen:
        basket = sorted((v for v in peers[stocks[s]["sic"][:2]] if v!=s),
                 key=lambda v:(abs(stocks[v]["beta"]-stocks[s]["beta"]),v))[:3]
        if basket:
            paired.append(mean([s])-mean(basket,0))
    net, base = mean(chosen), mean(stocks,0)
    metrics = dict(net=net,base=base,excess=net-base,first=net-mean(pick(a)),
            second=net-mean(pick(b)),matched=fmean(paired) if paired else 0.,
            paired=len(paired)/len(chosen),double=mean(chosen,20)-base,
            delayed=mean(chosen,10,"late")-mean(stocks,0,"late"),
            adverse=mean(chosen,adverse=True)-mean(stocks,0,adverse=True))
    for key,v in metrics.items():
        check(isclose(v,float(row[key]),abs_tol=1e-12,rel_tol=0),key)
    return net-base


def main():
    months = json.loads(gzip.decompress((ROOT/"data/evolution/months.json.gz").read_bytes()))
    for m in months:
        for r in m["stocks"].values():
            check(max(r["filed"],r["link"]) < m["signal"] < m["entry"] < m["exit"],"future data")
    test = {m["signal"]:m["stocks"] for m in months if m["signal"]>="2023"}
    generations = json.loads((RUN/"frozen.json").read_text())["payload"]["generations"]
    result = json.loads((RUN/"result.json").read_text())["payload"]
    seen, edges = set(), defaultdict(list)
    with (RUN/"holdings.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            g, name, slot, d = int(row["g"]), row["arm"], row["slot"], row["signal"]
            key = g,name,slot
            check((key,d) not in seen,"duplicate")
            seen.add((key,d))
            rule = generations[g-1]["children"][name][slot]["rule"]
            edges[key].append(audit(row,test[d],rule))
    check(len(seen)==len(test)*len(result["trials"])==816, "missing months")
    for trial in result["trials"]:
        values = edges[trial["g"],trial["arm"],trial["slot"]]
        check(len(values)==34 and isclose(fmean(values),trial["excess"],abs_tol=1e-12), "trial mean")
    print("replayed",len(seen),"baskets",len(edges),"trial means")
    slots = sorted({k[2] for k in edges})
    def gap(included):
        def average(arm):
            return fmean(fmean(v) for (_,a,s),v in edges.items() if a==arm and s in included)
        return 10000*(average("learning")-average("control"))
    for slot in slots:
        print(slot,"own / without (bp)",round(gap([slot]),2),round(gap(set(slots)-{slot}),2))
    check(isclose(gap(slots),result["overall"]["difference"]*10000,abs_tol=1e-9),"paired effect")


if __name__=="__main__":
    main()
