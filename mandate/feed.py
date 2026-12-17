"""Prospective US market clock and public inputs. No credentials, balances or broker APIs."""
import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone, time
from zoneinfo import ZoneInfo
import time as timer
from foundation.catalog import file_rows
from foundation import ingest, evidence
from frontier import data
from portfolio.data import FRED, DATA as RATES

NY=ZoneInfo("America/New_York")
# Published NYSE calendar, https://www.nyse.com/trade/hours-calendars
CLOSED={2026:"0101 0119 0216 0403 0525 0619 0703 0907 1126 1225",
        2027:"0101 0118 0215 0326 0531 0618 0705 0906 1125 1224",
        2028:"0117 0221 0414 0529 0619 0704 0904 1123 1225"}


def now():
    return datetime.now(timezone.utc)


def session(day):
    if day.year not in CLOSED:
        raise ValueError("NYSE calendar must be extended")
    return day.weekday()<5 and day.strftime("%m%d") not in CLOSED[day.year].split()


def adjacent(day,step=1):
    d=date.fromisoformat(day)
    while True:
        d+=timedelta(days=step)
        if session(d):
            return d.isoformat()


def opening(day):
    return datetime.combine(date.fromisoformat(day),time(9,30),NY)


def completed(stamp):
    local=stamp.astimezone(NY)
    d=local.date()
    # Wait even on early-close days. Never consume a partial bar.
    if session(d) and local.hour>=18:
        return d.isoformat()
    return adjacent(d.isoformat(),-1)


def attempt(fn,*args):
    for n in range(3):
        try:
            return fn(*args)
        except (OSError,ValueError,KeyError,TypeError,ingest.subprocess.SubprocessError):
            if n==2:
                raise
            timer.sleep(2**n)


def bars(s,end,start):
    path=data.HOME/"US"/(s+".gz")
    if end==ingest.HISTORY and path.exists():
        rows=file_rows(path)[0]
        if rows[-1][0]==end:
            return [r for r in rows if start<=r[0]<=end]
    return attempt(ingest.yahoo,s,"US",end,start)


def interest(end):
    if end==ingest.HISTORY and (RATES/"DFF.csv").exists():
        return (RATES/"DFF.csv").read_bytes()
    url=FRED+"&cosd="+str(int(end[:4])-6)+"-01-01"
    return ingest.subprocess.check_output(["curl","-qfsSL","--http1.1","--proto","=https",
        "--proto-redir","=https","--max-filesize","5000000","--max-time","35",url],timeout=40)


def download(end,full):
    start=str(int(end[:4])-6)+"-01-01" if full else str(date.fromisoformat(end)-timedelta(days=55))
    with ThreadPoolExecutor(3) as pool:
        jobs={s:pool.submit(bars,s,end,start) for s in data.ETF}
        clock=pool.submit(attempt,ingest.yahoo,"^GSPC","US",end,start,True)
        other=pool.submit(attempt,evidence.second,"US","SPY",end)
        cash=pool.submit(attempt,interest,end)
        quotes={s:job.result() for s,job in jobs.items()}
        benchmark=clock.result()
        check=other.result()
        raw=cash.result()
    rates={r["observation_date"]:float(r["DFF"])/100
           for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
           if start<=r["observation_date"]<=end and r["DFF"] not in ("",".")}
    return dict(quotes=quotes,rates=rates,calendar=benchmark,second=check)


def validate(x,end,full):
    dates=x["calendar"]
    if (len(dates)<(1300 if full else 25) or dates[-1]!=end or
            dates!=sorted(set(dates)) or set(x["quotes"])!=set(data.ETF)):
        raise ValueError("unexpected calendar")
    for a,b in zip(dates,dates[1:]):
        if a>="2026-01-01" and adjacent(a)!=b:
            raise ValueError("session gap "+b)
    for s,q in x["quotes"].items():
        ingest.validate(q,end)
        if [r[0] for r in q]!=dates or any(r[3]<=r[4] for r in q):
            raise ValueError("incomplete quotes "+s)
    cross=evidence.compare("US",x["quotes"]["SPY"],x["second"])
    if cross["status"]!="checked" or max(x["second"])!=end:
        raise ValueError("SPY secondary price check")
    if not all(d in x["rates"] and -.05<=x["rates"][d]<.3 for d in dates[:-2]):
        raise ValueError("cash series missing")
    return cross


def panel(x):
    dates=x["calendar"]
    close=[[r[2] for r in x["quotes"][s]] for s in data.ETF]
    daily=[]
    for i,d in enumerate(dates):
        gap=(date.fromisoformat(d)-date.fromisoformat(dates[i-1])).days if i else 0
        rate=x["rates"][dates[i-2]]*gap/360 if i>=2 else 0.
        opens=[x["quotes"][s][i][1] for s in data.ETF]
        daily.append((d,[o/c[i-1] if i else 1. for o,c in zip(opens,close)],
                      [c[i]/o for c,o in zip(close,opens)],rate))
    return dict(symbols=data.ETF,dates=dates,close=close,daily=daily)
