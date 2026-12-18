"""Transport adapter for registered paper ledgers. The original validator and replay stay authoritative."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import date,timedelta
from pathlib import Path
import json
import subprocess
from . import feed,providers
from .providers import check
from foundation import evidence,ingest

ERRORS=(OSError,ValueError,KeyError,IndexError,TypeError,ArithmeticError,subprocess.SubprocessError)
CHECKS=("Nasdaq","Tencent","Eastmoney","Sina")
CASH=("FRED","NYFed")


def expected(anchor,start,end):
    # Historical days come from the sealed registration. Later days must match
    # its NYSE clock, and each one must have a real bar for every instrument.
    dates=[d for d in anchor["calendar"] if start<=d<=end]
    day=anchor["calendar"][-1]
    while day<end:
        day=feed.adjacent(day)
        if start<=day<=end:
            dates.append(day)
    check(dates and dates[-1]==end,"unavailable calendar")
    return dates


def clock(start,end,dates):
    for host in ("query1","query2"):
        try:
            result=providers.yahoo("^GSPC",start,end,host)
        except ERRORS:
            continue
        if result and result[-1]==end:
            check(result==dates,"GSPC and registered exchange calendar disagree")
            return host
    return "sealed+NYSE"


def consistent(rows,old):
    # Compare raw closes AND total-return changes. Normalizing at the last
    # shared bar absorbs a constant rescaling after a new dividend.
    prev={r[0]:r for r in old}
    pairs=[(r,prev[r[0]]) for r in rows if r[0] in prev][-20:]
    check(len(pairs)>=2,"insufficient overlap with sealed bars")
    scale=pairs[-1][0][2]/pairs[-1][1][2]
    check(all(abs(r[-1]/v[-1]-1)<=.003 and abs(r[2]/v[2]/scale-1)<=.003 for r,v in pairs),
          "conflict with sealed return history")


def quote(symbol,start,end,dates,previous):
    jobs=[(host,providers.yahoo,(symbol,start,end,host)) for host in ("query1","query2")]
    jobs.append(("Eastmoney",providers.east_bars,(symbol,start,end)))
    if len(dates)<240:
        jobs.append(("StockAnalysis",providers.stock_bars,(symbol,start,end)))
    errors={}
    for name,fn,args in jobs:
        try:
            bars=fn(*args)
            ingest.validate(bars,end)
            check([r[0] for r in bars]==dates and all(r[3]>r[4] for r in bars),"bar coverage")
        except ERRORS as exc:
            errors[name]=type(exc).__name__
            continue
        consistent(bars,previous)
        return bars,name,errors
    raise ValueError(f"{symbol} no complete source {errors}")


def collect(jobs):
    values,errors={},{}
    for name,job in jobs.items():
        try:
            values[name]=job.result()
        except ERRORS as exc:
            errors[name]=type(exc).__name__
    return values,errors


def verify_spy(rows,primary,checks,errors):
    accepted={}
    for name,other in checks.items():
        if name==primary:
            continue
        test=evidence.compare("US",rows,other)
        check(test["status"]!="conflict",name+" SPY close conflict")
        if test["status"]=="checked" and max(other)==rows[-1][0]:
            accepted[name]=test["max_delta"]
        else:
            errors[name]="incomplete"
    check(accepted,"no independent 20-session SPY confirmation "+str(errors))
    winner=next(iter(accepted))
    return checks[winner],dict(selected=winner,confirmed=accepted,failed=errors)


def cash_series(dates,sources,old):
    # Never infer an unpublished rate, including on NYSE-open Fed holidays.
    rates={}
    counts=Counter()
    for d in dates:
        observations={k:data[d] for k,data in sources.items() if d in data}
        if d in old:
            observations["sealed"]=old[d]
        if not observations:
            check(d not in dates[:-2],"unavailable DFF "+d)
            continue
        check(max(observations.values())-min(observations.values())<1e-10,"DFF/EFFR conflict "+d)
        k=next(iter(observations))
        rates[d]=observations[k]
        counts[k]+=1
    return rates,dict(counts)


def download(paper,end,full):
    reg,rows,_=paper.history()
    anchor=paper.source(reg["payload"]["source"])
    previous=paper.source(rows[-1]["source"]) if rows else anchor
    start=str(int(end[:4])-6)+"-01-01" if full else str(date.fromisoformat(end)-timedelta(days=55))
    since=str(date.fromisoformat(end)-timedelta(days=55))
    dates=expected(anchor,start,end)
    with ThreadPoolExecutor(6) as pool:
        ratejobs={k:pool.submit(providers.rates,k,start,end) for k in CASH}
        spyjobs={k:pool.submit(providers.secondary,k,since,end) for k in CHECKS}
        calendar=pool.submit(clock,start,end,dates)
        jobs={s:pool.submit(quote,s,start,end,dates,previous["quotes"][s]) for s in feed.data.ETF}
        bars={s:f.result() for s,f in jobs.items()}
        clock_name=calendar.result()
        checks,check_errors=collect(spyjobs)
        rates,rate_errors=collect(ratejobs)
    other,spy=verify_spy(bars["SPY"][0],bars["SPY"][1],checks,check_errors)
    cached={**anchor["rates"],**previous["rates"]}
    cash,counts=cash_series(dates,rates,cached)
    receipts=dict(prices={s:x[1] for s,x in bars.items()},retries={s:x[2] for s,x in bars.items() if x[2]},
        calendar=clock_name,spy=spy,rates=counts,rate_errors=rate_errors,
        adapter={p.name:ingest.market.sha(p.read_bytes()) for p in (Path(__file__),Path(providers.__file__))})
    x=dict(quotes={s:x[0] for s,x in bars.items()},second=other,calendar=dates,rates=cash,providers=receipts)
    feed.validate(x,end,full)
    return x


def run(paper,task):
    if task=="feeds":
        paper.history(True)
        end=feed.completed(feed.now())
        full=paper.__name__.startswith("recovery.") or end[:7]!=feed.adjacent(end)[:7]
        x=download(paper,end,full)
        print(json.dumps(dict(end=end,days=len(x["calendar"]),**x["providers"])))
        return
    if task!="tick":
        return paper.run(task)
    # The CLI is single-purpose. Supply data only for this call, leaving
    # registration, locks, validation, decisions, orders and replay intact.
    original=feed.download
    try:
        feed.download=lambda end,full:download(paper,end,full)
        return paper.run(task)
    finally:
        feed.download=original
