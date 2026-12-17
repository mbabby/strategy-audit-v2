"""Equity cash-flow proxy. Dollar amounts except ratios and per-share values."""
from datetime import date
from math import isfinite,prod
from statistics import median

K=20
RATES=(.08,.10,.12)
FLOOR=.25


def dcf(flow,growth,discount,terminal=.02,n=5):
    if flow<=0 or terminal>=discount or growth<=-1 or discount<=0:
        raise ValueError("invalid DCF assumptions")
    pv=sum(flow*((1+growth)/(1+discount))**i for i in range(1,n+1))
    return pv+flow*((1+growth)/(1+discount))**n*(1+terminal)/(discount-terminal)


def reverse(price,flow,discount):
    lo,hi=-.50,.50
    if flow<=0 or price<=0 or not dcf(flow,lo,discount)<=price<=dcf(flow,hi,discount):
        return None
    for _ in range(36):
        mid=(lo+hi)/2
        if dcf(flow,mid,discount)<price:
            lo=mid
        else:
            hi=mid
    return (lo+hi)/2


def basis(source,close,shares,period,filed,signal,splits):
    # Yahoo raw close is on the final split basis. Restore only the price unit.
    # CRSP, WIKI and Tiingo report the historical traded unit.
    if source not in ("yahoo","tiingo","wiki","crsp") or not period<filed<signal:
        return None
    if any(period<d<=filed for d,k in splits):
        return None  # cannot verify the 10-K share convention in this interval
    factor=prod(k for d,k in splits if period<d<=signal)
    price=close*(prod(k for d,k in splits if d>signal) if source=="yahoo" else 1.)
    if min(factor,price,shares)<=0 or not isfinite(price*shares*factor):
        return None
    return price,shares*factor


def cashflow(y):
    ocf=y.get("ocf",y.get("continuing"))
    cost=y.get("capex",y.get("productive"))
    if ocf is None or cost is None or cost<0:
        return None
    return ocf-cost


def assess(f,signal,source,close,splits):
    years=f["years"]
    x=years[0]
    if 60<=int(f["sic"][:2])<=67:
        return "financial"
    if (date.fromisoformat(signal)-date.fromisoformat(f["end"])).days>500:
        return "stale"
    if not {"assets","equity","shares","operating","earnings","cash"}<=x.keys():
        return "facts"
    if not 0<=x["cash"]<x["assets"] or x["shares"]<=0 or x["assets"]<1e6:
        return "units"
    if "diluted" in x and not .70<=x["diluted"]/x["shares"]<=1.40:
        return "share_mismatch"
    adjusted=basis(source,close,x["shares"],f["end"],f["filed"],signal,splits)
    if adjusted is None:
        return "price_basis"
    price,shares=adjusted
    cap=price*shares
    flows=[cashflow(y) for y in years]
    if None in flows[:2]:
        return "cashflow"
    actual=[v for v in flows if v is not None]
    if not .05<=cap/x["assets"]<=100 or max(abs(v) for v in actual)>x["assets"]*2:
        return "scale"
    # Normalize cyclical highs, allow no forecast for non-positive cash generation.
    flow=min(flows[0],median(actual))
    growth=0.
    if len(actual)==3 and min(actual)>0:
        growth=max(-.05,min(.06,(actual[0]/actual[-1])**.5-1))
    roc=.75*x["operating"]/(x["assets"]-x["cash"])
    equity=x["equity"]/x["assets"]
    checks=dict(profit=x["earnings"]>0,capital=roc>=.08,equity=equity>=.2,
                durable=min(actual)>0,conversion=flow>=.55*x["earnings"])
    v=dict(name=f["name"],cik=f["cik"],sic=f["sic"],accession=f["acc"],filed=f["filed"],
           period=f["end"],price=price,shares=shares,cap=cap,flow=flow,history=actual,
           yield_fcf=flows[0]/cap,pe=cap/x["earnings"] if x["earnings"]>0 else None,
           equity=equity,roc=roc,check=checks,quality=all(checks.values()),growth=growth,
           source=source,alternative=any("ocf" not in y or "capex" not in y for y in years if cashflow(y)!=None),
           value=None,low=None,high=None,margin=None,implied=None)
    if flow>0:
        high,base,low=[dcf(flow,growth,r)/shares for r in RATES]
        v.update(value=base,low=low,high=high,margin=1-price/base,implied=reverse(cap,flow,.10))
    return v
