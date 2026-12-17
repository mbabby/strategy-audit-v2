"""Rebuildable relational index. All identifiers and individual lines stay local."""
import json,sqlite3,os
from datetime import date
from . import accounts
from .sources import ROOT

DB=ROOT/"investors.sqlite"


def build():
    reports,sha=accounts.load("managers")
    tmp=DB.with_suffix(".building")
    if tmp.exists():
        raise FileExistsError(tmp)
    db=sqlite3.connect(tmp)
    try:
        db.executescript("""
            pragma foreign_keys=on;
            create table info(hash text primary key);
            create table filings(
               acc text primary key,cik integer,manager text,period text,filed text,lag integer,
               omitted text,reason text,eligible integer,matched real,top5 real,shift real,
               added integer,removed integer,retained integer);
            create table holdings(
               acc text references filings,cusip text,issuer text,shares integer,weight real,
               sector text,match_accession text,primary key(acc,cusip));
            create index asof on filings(cik,filed,period);
            create index security on holdings(cusip,acc);
        """)
        db.execute("insert into info values(?)",(sha,))
        for r in reports:
            db.execute("insert into filings values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                tuple(r[k] for k in ("acc","id","manager","period","day","lag","omitted","reason",
                      "eligible","mass","top5","shift","added","removed","retained")))
            if not r["reason"]:
                db.executemany("insert into holdings values(?,?,?,?,?,?,?)",
                      [(r["acc"],h["cusip"],h["name"],h["shares"],h["weight"],h.get("sector"),h.get("matched"))
                       for h in r["longs"]])
        db.commit()
        if db.execute("pragma integrity_check").fetchone()!=("ok",):
            raise ValueError("SQLite integrity")
    finally:
        db.close()
    os.replace(tmp,DB)
    print("indexed",len(reports),sha)


def inspect(cik,asof):
    date.fromisoformat(asof)
    db=sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    try:
        if db.execute("select hash from info").fetchone()[0]!=accounts.load("managers")[1]:
            raise ValueError("stale index")
        items=db.execute("""select * from filings where cik=? and filed<? order by period desc,filed desc""",
                         (cik,asof)).fetchall()
        if not items:
            return dict(status="unknown")
        current=dict(items[0])
        if current["reason"]:
            return dict(status="skipped",filing=current)
        before=items[1]["acc"] if len(items)>1 and current["shift"] is not None else ""
        rows=db.execute("""select a.issuer,a.cusip,a.weight,a.shares,a.sector,b.weight prior_weight,b.shares prior_shares
               from holdings a left join holdings b on b.cusip=a.cusip and b.acc=?
               where a.acc=? order by a.weight desc,a.cusip limit 20""",(before,current["acc"])).fetchall()
        return dict(status="observed",filing=current,positions=[dict(row) for row in rows])
    finally:
        db.close()
