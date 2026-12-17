"""Audit aggregates without distributing source prices, personal ledgers or positions."""
from math import isclose,prod
from foundation.ingest import save,read
from . import study,learn
from .sources import RUN

FILES=("annual","monthly","stats","diagnostics","training","managers","filings","candidates")


def export():
    study.snapshot()
    save(study.DOC/"v18-snapshot.json",read(RUN/"result.json"))
    for name in FILES:
        (study.DOC/("v18-"+name+".csv")).write_text((RUN/(name+".csv")).read_text(encoding="utf-8-sig"),
                                                    encoding="utf-8")
    audit()


def audit():
    item=study.snapshot(True)
    s=item["samples"]["main"]
    for arm in study.ARMS:
        for field,n in (("annual",10),("monthly",120)):
            r=s[field][arm]
            if len(r)!=n or not isclose(prod(1+x for x in r.values())-1,s["stats"][arm]["total"],abs_tol=1e-10):
                raise ValueError("return mismatch")
        if arm!="F" and study.score(s,arm)!=s["contrasts"][arm]:
            raise ValueError("comparison mismatch")
    if s["passed"]!=all(s["contrasts"][k]["passed"] for k in ("A","B")):
        raise ValueError("gate")
    if {(x["arm"],x["year"]) for x in item["training"]}!={(k,y) for y in study.YEARS for k in "CDEF"}:
        raise ValueError("training coverage")
    for rec in item["training"]:
        if rec["end"]>=str(rec["year"]) or rec["candidates"]!=learn.BUDGET:
            raise ValueError("training record")
    c=item["coverage"]
    for k in ("used","eligible","valid"):
        if sum(m[k] for m in item["managers"])!=c[k]:
            raise ValueError("manager summaries")
    print("audited",item["signature"],s["passed"])
