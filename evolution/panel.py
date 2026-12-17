"""New independent archive, historical labels and time-aligned financial statements."""
from collections import defaultdict, Counter
from datetime import date
from itertools import groupby
import gzip
import math
from statistics import fmean

from factors import panel as old
from factors.filings import available
from foundation.ingest import market, packed, read, save
from factors.data import digest
from . import financials
from .sources import DATA, archive, connect

# Cash rights at closing, not executable transactions. Filing links in docs/v13.md.
EVENTS = {"TWTR": ("2022-10-27",54.20), "ATVI": ("2023-10-13",95.),
          "CERN": ("2022-06-08",95.), "WFM-201708": ("2017-08-28",42.),
          "TIF": ("2021-01-07",131.50)}
FILE = DATA/"months.json.gz"
META = DATA/"panel.json"


def tradeable(row):
    _, o, c, h, low, volume, raw = row
    return (all(v is not None and math.isfinite(v) and v > 0 for v in row[1:])
            and low < h and low*(1-1e-12) <= min(o,c) <= max(o,c) <= h*(1+1e-12))


def outcome(rows, s, buy, sell):
    if buy not in rows:
        return dict(r=0., stress=0., state="cash")
    entry = rows[buy][1]
    if sell in rows:
        r = rows[sell][1]/entry-1
        return dict(r=r, stress=r, state="ok")
    last = max(d for d in rows if buy <= d < sell)
    quote = rows[last]
    if s in EVENTS:
        effective, amount = EVENTS[s]
        if last <= effective < sell and (date.fromisoformat(effective)-date.fromisoformat(last)).days <= 7:
            r = amount * quote[2]/quote[-1]/entry-1
            return dict(r=r, stress=r, state="merger", effective=effective, amount=amount)
    # A stale mark is never presented as an execution. Also carry a -100% scenario.
    return dict(r=quote[2]/entry-1, stress=-1., state="unresolved", last=last)


def schedule(db):
    db.read_parquet(str(DATA/"prices.parquet")).create_view("quotes")
    db.read_parquet(str(DATA/"intervals.parquet")).create_view("members")
    cal = [d.isoformat() for d, in db.execute("""
        SELECT date::date FROM quotes WHERE ticker='SPY' AND year(date) BETWEEN 2013 AND 2025
        AND volume>0 AND high>low ORDER BY date""").fetchall()]
    if cal != sorted(set(cal)) or any(not 245 <= sum(d.startswith(str(y)) for d in cal) <= 255
                                     for y in range(2013,2026)):
        raise ValueError("invalid trading calendar")
    intervals = [(s,a.isoformat(),b.isoformat() if b else '9999') for s,a,b in db.execute(
        'SELECT ticker,start::date,"end"::date FROM members').fetchall()]
    months, jobs = [], defaultdict(list)
    for part in old.PERIODS:
        for i,j in old.windows(cal,part):
            day = cal[i]
            labels = sorted(s for s,a,b in intervals if a <= day < b)
            if not 490 <= len(labels) <= 515 or len(set(labels)) != len(labels):
                raise ValueError("ambiguous membership " + day)
            month = dict(signal=day, entry=cal[i+1], exit=cal[j+1], delay=cal[i+2],
                         end=cal[j+2], members=len(labels), price=0, identified=0, stocks={})
            months.append(month)
            for s in labels:
                jobs[s].append((i, month))
    if len(months) != 138:
        raise ValueError("incomplete time span")
    return cal, months, jobs


def series(db):
    cur = db.execute("""
      SELECT ticker,date::date,open*adj_close/close,adj_close,high*adj_close/close,
             low*adj_close/close,volume,close
      FROM quotes WHERE year(date) BETWEEN 2013 AND 2025 AND source NOT LIKE 'carried%'
         AND ticker IN (SELECT ticker FROM members)
      ORDER BY ticker,date""")
    def stream():
        while True:
            values = cur.fetchmany(16000)
            if not values:
                return
            yield from values
    for s, group in groupby(stream(), lambda r:r[0]):
        rows = {}
        for _,day,*vals in group:
            day = day.isoformat()
            if day in rows:
                raise ValueError("duplicate quote " + s + day)
            if tradeable([day,*vals]):
                rows[day] = [day,*vals]
        yield s, rows


def beta(rows, market_rows, days):
    def changes(values):
        return [values[b] / values[a] - 1 for a,b in zip(days,days[1:])]
    x = changes(market_rows)
    y = changes({d: rows[d][2] for d in days})
    mean = fmean(x)
    denominator = sum((v-mean)**2 for v in x)
    if denominator <= 0:
        raise ValueError("flat benchmark")
    return sum((v-mean)*w for v,w in zip(x,y)) / denominator


def construct(db):
    cal, months, jobs = schedule(db)
    benchmark = {d.isoformat():p for d,p in db.execute(
        "SELECT date::date,adj_close FROM quotes WHERE ticker='SPY'").fetchall()}
    codes = financials.links(db)
    filings = financials.statements(db)
    used = set()
    inventory = {}
    for s in jobs:
        inventory[s] = {"months":len(jobs[s]), "prices":0, "reports":0}
    for s, rows in series(db):
        if s not in jobs:
            continue
        for i,m in jobs[s]:
            d = m["signal"]
            x = old.features(rows, cal[i-126:i+1])
            if x is None:
                continue
            m["price"] += 1
            inventory[s]["prices"] += 1
            identity = financials.issuer(codes,s,d)
            if not identity:
                continue
            cik, link = identity
            m["identified"] += 1
            filing = available(filings.get(cik,()),d)
            if not filing:
                continue
            x.update(filing["ratios"])
            m["stocks"][s] = dict(x=x, beta=beta(rows,benchmark,cal[i-63:i+1]), cik=cik, link=link, filed=filing["filed"],
                    accession=filing["accession"], period=filing["end"], sic=filing["sic"],
                    now=outcome(rows,s,m["entry"],m["exit"]), late=outcome(rows,s,m["delay"],m["end"]))
    # Simultaneous ticker reuse must not attach one issuer's filings to two price histories.
    for m in months:
        counts = Counter(r["cik"] for r in m["stocks"].values())
        m["stocks"] = {s:r for s,r in m["stocks"].items() if counts[r["cik"]] == 1}
        for s,r in m["stocks"].items():
            inventory[s]["reports"] += 1
            used.add(r["accession"])
        if len(m["stocks"]) < 150:
            raise ValueError("sparse matched universe "+m["signal"])
    return months, dict(available_records=sum(map(len,filings.values())), matched_records=len(used),
                        inventory=inventory)


def build(replay=False):
    hashes = archive(not replay)
    with connect() as db:
        months, info = construct(db)
    meta = dict(raw=digest(hashes), panel=digest(months), info=info)
    if replay or META.exists():
        if meta != read(META) or meta["panel"] != digest(load()):
            raise ValueError("panel changed")
    else:
        market.atomic_save(FILE,gzip.compress(packed(months),compresslevel=3,mtime=0))
        save(META,meta)
    print("panel",meta["panel"],"reports",info["matched_records"], flush=True)
    return months


def load():
    import json
    data = json.loads(gzip.decompress(FILE.read_bytes()))
    if digest(data) != read(META)["panel"]:
        raise ValueError("changed research inputs")
    return data
