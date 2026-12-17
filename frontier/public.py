"""Read-only checks for published aggregates. Never substitute them for a local run."""
from math import prod, isclose, log
from pathlib import Path
from factors.data import digest
from foundation.ingest import read
from . import report, policy

FILE=Path(__file__).resolve().parents[1]/"docs/v15-snapshot.json"


def public_view():
    obj=read(FILE)
    if digest(obj["payload"])!=obj["sha"]:
        raise ValueError("snapshot checksum")
    value=obj["payload"]
    result={k:v for k,v in value.items() if k not in ("stocks","signature")}
    if digest(result)!=value["signature"]:
        raise ValueError("result checksum")
    return dict(**value,published=True)


def view():
    return report.view() or public_view()


def audit():
    v=public_view()
    main=v["samples"]["main"]
    def check(ok):
        if not ok:
            raise ValueError("aggregate mismatch")
    def same(a,b):
        check(isclose(a,b,abs_tol=1e-11,rel_tol=1e-11))
    check([r["year"] for r in v["rounds"]]==list(range(2016,2026)))
    for sample in v["samples"].values():
        for name,m in sample["stats"].items():
            annual=sample["annual"][name]
            days=365 if "monthly" not in sample else 252
            end=prod(1+x for x in annual.values())
            same(end-1,m["total"])
            same(end**(days/m["days"])-1,m["cagr"])
            if "monthly" in sample:
                for year,val in annual.items():
                    same(prod(1+x for d,x in sample["monthly"][name].items() if d[:4]==year)-1,val)
    for r in v["rounds"]:
        year=str(r["year"])
        check(r["train_end"]<year and len(r["passive"])==81)
        check(policy.frontier(r["passive"])==r["curve"])
        check(policy.best({k:r["passive"][k] for k in r["curve"]})==r["front"])
        check(policy.nearest(r["passive"],r["ai"])==r["matched"])
        check(policy.best(r["candidates"])==r["chosen"])
        check(r["ai"]==r["candidates"][r["chosen"]])
        t=main["attribution"]["annual"][year]
        same(sum(t[k] for k in policy.SKILLS)+t["anchor_gap"],t["total"])
        same(log((1+main["annual"]["ai"][year])/(1+main["annual"]["front"][year])),t["total"])
    print("Public aggregates checked",v["signature"])
    for k,m in main["stats"].items():
        print(k,"annual",format(m["cagr"],".2%"),"drawdown",format(m["drawdown"],".2%"))
