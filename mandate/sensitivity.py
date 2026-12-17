"""Ex-post timing audit. Does not change the historical or prospective policy."""
from itertools import combinations, product
from math import comb
from statistics import median
from frontier import data, policy
from portfolio import engine
from . import study


def eligible_groups(records,restricted):
    groups=[]
    for y in sorted(set(r["date"][:4] for r in records)):
        subset=[r for r in records if r["date"][:4]==y]
        choices=[r["date"] for r in subset if not restricted or r["flags"]["risk"]]
        count=sum(r["active"] for r in subset)
        groups.append((choices,count))
    return groups


def run():
    p,_,sha=data.load()
    value=study.snapshot()
    if value["published"] or study.digest(study.protocol(sha))!=value["protocol"]:
        raise ValueError("verify local experiment first")
    main=value["samples"]["main"]
    pl=policy.Planner(p)
    span=pl.span(2016,2025)
    records,plans,chain=study.lock_choices(pl,study.YEARS,value["protocol"],True)
    if chain!=main["chain"] or records!=main["records"]:
        raise ValueError("decision mismatch")
    actual=main["stats"]["ai"]["cagr"]
    memo={}
    for restricted in (False,True):
        parts=eligible_groups(records,restricted)
        size=1
        for keys,k in parts:
            size*=comb(len(keys),k)
        if not 1<=size<=5000:
            raise ValueError("too many combinations for exact enumeration")
        scores=[]
        for subset in product(*(combinations(keys,k) for keys,k in parts)):
            selected=frozenset(d for group in subset for d in group)
            if selected not in memo:
                w={i:plans["always" if p["dates"][i] in selected else "passive"][i]
                   for i in plans["ai"]}
                memo[selected]=engine.annual(engine.ledger(p,span,w))
            scores.append(memo[selected])
        print("risk only" if restricted else "all",size,"median",median(scores),
              "strictly better",sum(x>actual+1e-12 for x in scores),flush=True)
