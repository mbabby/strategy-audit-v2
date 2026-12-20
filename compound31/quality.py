"""Post-selection test of operating persistence using the next three 10-Ks."""
from collections import defaultdict
from earning import accounts
from value.engine import cashflow
from winner30.inputs import ANNUAL
from .rules import days
from .market import DOC

QUALITY=DOC/"v31-forward.json.gz"


def realized(fs,acc):
    a=next(x for x in fs if x["acc"]==acc)
    following=sorted((x for x in fs if x["end"]>a["end"] and x["filed"]>a["filed"]),
                     key=lambda x:x["end"])[:3]
    history=[a]+following
    if len(history)!=4 or any(not 345<=days(y["end"],x["end"])<=385 for x,y in zip(history,history[1:])):
        return
    values=[x["years"][0] for x in history]
    if any("operating" not in x or x.get("assets",0)<=0 or cashflow(x) is None for x in values):
        return
    return dict(acc=[x["acc"] for x in following],last=following[-1]["filed"],
                floor=round(min(x["operating"]/x["assets"] for x in values[1:]),8),
                cash=sum(cashflow(x)>0 for x in values[1:]),
                improved=values[-1]["operating"]>values[0]["operating"])


def forward(panels):
    annual,h=accounts.load("annual")
    if h["sha"]!=ANNUAL:
        raise ValueError("annual input")
    fs=defaultdict(list)
    for f in annual:
        fs[f["cik"]].append(f)
    return {x["acc"]:realized(fs[x["cik"]],x["acc"]) for p in panels for x in p["pool"]}


def durable(x):
    return None if not x else x["cash"]==3 and x["floor"]>=.1 and x["improved"]
