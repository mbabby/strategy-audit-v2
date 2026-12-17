"""Historical membership and additional prices, separate from the V11 archive."""
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import date
import io
import re

from foundation import catalog
from foundation.ingest import HOME, HISTORY, market, fetch_one, get, read, save, packed

DATA = market.BASE / "data" / "factors"
RUN = market.BASE / "runs" / "factors"
BASE = HOME / HISTORY
URL = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
       "S%26P%20500%20Historical%20Components%20%26%20Changes%20%28Updated%29.csv")


def digest(obj):
    return market.sha(packed(obj))


def membership(raw):
    result = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        day = date.fromisoformat(row["date"]).isoformat()
        if day < "2013-01-01":
            continue
        names = {s.replace(".", "-") for s in row["tickers"].split(",")}
        if (day in result or not 480 <= len(names) <= 530 or
                any(not re.fullmatch("[A-Z0-9-]{1,16}", s) for s in names)):
            raise ValueError("invalid constituent snapshot " + day)
        result[day] = names
    if not result or min(result) >= "2014" or max(result) < "2025-12-31":
        raise ValueError("incomplete membership history")
    return result


def asof(history, dates, day):
    i = bisect_right(dates, day) - 1
    if i < 0 or day > dates[-1]:
        raise ValueError("outside membership history")
    return history[dates[i]]


def prices():
    path = DATA / "sp.csv"
    if not path.exists():
        raw = get(URL)
        membership(raw)
        market.atomic_save(path, raw)
    hist = membership(path.read_bytes())
    names = set.union(*(v for d, v in hist.items() if d < "2026"))
    base = catalog.book()["files"]
    extra = sorted(s for s in names if "US." + s not in base)
    out = DATA / "prices.json"
    if out.exists():
        return read(out)
    files, failures = {}, {}
    with ThreadPoolExecutor(5) as pool:
        jobs = {pool.submit(fetch_one, DATA, "US", s, HISTORY): s for s in extra}
        for i, job in enumerate(as_completed(jobs), 1):
            s = jobs[job]
            try:
                files[s] = job.result()["sha"]
            except Exception as exc:
                failures[s] = type(exc).__name__
            if i % 40 == 0 or i == len(extra):
                print(i, len(extra), "available", len(files), flush=True)
    if extra and not files:
        raise RuntimeError("no historical quotes downloaded")
    obj = dict(files=files, failures=failures, members=market.sha(path.read_bytes()))
    save(out, obj)
    return obj
