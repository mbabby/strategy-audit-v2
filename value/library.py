"""Source-linked research interpretations. No numerical threshold is attributed to an investor."""
from pathlib import Path
from foundation.ingest import read
from .engine import FLOOR

CARDS=read(Path(__file__).with_name("library.json"))


def explain(ticker,month,x,threshold=FLOOR):
    failures=[k for k,v in x["check"].items() if not v]
    m=x["margin"]
    decision="skip" if failures or m is None else "wait" if m<threshold else "eligible"
    ids=["cash","price","peak","risk","capital","quality","limits","patient","list"]
    if not set(ids)<=set(c["id"] for c in CARDS):
        raise ValueError("missing evidence")
    return dict(ticker=ticker,signal=month["signal"],next_open=month["entry"],decision=decision,
                failures=failures,threshold=threshold,ceiling=x["value"]*(1-threshold) if x["value"] else None,
                survives=x["low"] is not None and x["price"]<=x["low"]*(1-threshold),
                sources=ids,**x)


def inspect(ticker,asof):
    from datetime import date
    from .panel import load
    date.fromisoformat(asof)
    months=[m for m in load()[0]["months"] if "stocks" in m]
    if asof<months[0]["signal"] or asof>months[-1]["signal"]:
        raise ValueError("as-of date outside valuation archive")
    m=next(m for m in reversed(months) if m["signal"]<=asof)
    x=m["stocks"].get(ticker)
    if x is None:
        return dict(ticker=ticker,signal=m["signal"],decision="unavailable")
    return explain(ticker,m,x)
