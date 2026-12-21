"""Offline snapshot database in USD millions. Never choose a vintage using the outcome."""
from datetime import date
import json
import sqlite3
from cloud34.forward import latest
from .panel import DOC,ARCHIVE,read,records
from .score import guidance

EXTRA=DOC/"v35-revisions.json"
PATH=DOC.parent/"runs/v35.sqlite"
SCHEMA={
    "guidance":"symbol text, period text, published text, low real, high real, source text, primary key(symbol,period,published)",
    "consensus":"symbol text, period text, published text, provider text, value real, source text, frozen integer, primary key(symbol,period,published,provider)",
    "actuals":"symbol text, period text, filed text, value real, filing text, primary key(symbol,period)",
    "events":"symbol text, period text, released text, accession text, primary key(symbol,period)"}


def sources():
    fs=read(ARCHIVE)["fs"]
    new=latest()
    extra=json.loads(EXTRA.read_text())
    rows={k:[] for k in SCHEMA}
    releases={(r["symbol"],r["round"]):r for r in records()}
    for (s,i),g in guidance().items():
        y=fs[s][i-15] if i<=14 else new[s]
        period=y["end"]
        rows["guidance"].append((s,period,g["date"],*g["range"],g["url"]))
        rows["actuals"].append((s,period,y["filed"],y["sales"]/1e6,y["acc"]))
        if i==15:
            continue
        r=releases[s,i]
        if not g["date"]<period<r["released"]<=y["filed"]:
            raise ValueError("calendar")
        rows["events"].append((s,period,r["released"],r["acc"]))
        revisions=[v for v in extra if v["symbol"]==s and v["round"]==i]
        for frozen,c in [(1,r["consensus"])]+[(0,v) for v in revisions]:
            if c:
                if not g["date"]<c["date"]<r["released"] or c["value"]<=0:
                    raise ValueError("revision")
                rows["consensus"].append((s,period,c["date"],c["provider"],c["value"],c["url"],frozen))
    return rows


def build(db):
    with db:
        for table,rows in sources().items():
            db.execute(f"create table if not exists {table} ({SCHEMA[table]})")
            keys=",".join("?" for _ in rows[0])
            db.executemany(f"insert or ignore into {table} values ({keys})",rows)
            if sorted(db.execute(f"select * from {table}").fetchall())!=sorted(rows):
                raise ValueError("archive conflict "+table)


def lookup(db,symbol,asof):
    date.fromisoformat(asof)
    sql="""with snapshots as (
        select *, row_number() over (partition by symbol,period order by published desc,provider) idx
        from consensus where published<?)
        select g.period, g.published guidance_date, (g.low+g.high)/2 midpoint,
        c.value estimate, c.published estimate_date, c.provider, a.value actual,
        a.filed confirmed, g.source guidance_source,c.source estimate_source
        from guidance g left join snapshots c on g.symbol=c.symbol and g.period=c.period and c.idx=1
        left join actuals a on g.symbol=a.symbol and g.period=a.period and a.filed<?
        where g.symbol=? and g.published<? order by g.period"""
    cursor=db.execute(sql,(asof,asof,symbol.upper(),asof))
    return [dict(zip([k[0] for k in cursor.description],row)) for row in cursor]


def export(symbol=None,asof=None):
    PATH.parent.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(PATH)
    try:
        build(db)
        if symbol:
            print(json.dumps(lookup(db,symbol,asof),ensure_ascii=False,indent=2))
        print(PATH)
    finally:
        db.close()
