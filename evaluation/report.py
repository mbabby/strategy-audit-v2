"""Portable sealed release, deterministic replay and an optional local SQLite index."""
import json
import sqlite3
from collections import Counter

from factors.study import seal
from recovery.paper import load
from .design import DOC, RUN, read, digest, require
from .score import cases, summarize, load_outputs, TARGETS, DESIGN
from .stress import diagnose, diagnostics
from .attribution import portfolios, positions, paper

OUTPUT = DOC / "v23-responses.json"
SNAP = DOC / "v23-snapshot.json"
WEIGHTS = dict(investment=25, risk=20, prediction=15, research=15, learning=15, generalization=10)


def partitions(rows):
    """Unused issuer IDs are reservations only. Their outcomes already exist in historical data."""
    pool = read(DOC / "v22-training.json")
    old = set(read(DOC / "v22-inputs.json")["sample"]["payload"]["ids"])
    seen = {r["cik"] for r in pool if r["acc"] in old}
    used = {r["cik"] for r in rows}
    require(not seen & used, "issuer overlap")
    reserved = sorted({r["cik"] for r in pool} - seen - used)
    return dict(v22=len(seen), v23=len(used), reserved=len(reserved), reserved_hash=digest(reserved),
                forward_labels=0, eligible_for_promotion=False)


def memory(rows):
    """Append-only source for later failure analysis. Never mutate a method on the evaluation set."""
    result = []
    for r in rows:
        for k, arm in r["arms"].items():
            if k == "numeric":
                continue
            for j, tag in enumerate(arm.get("reasons",["unresolved"]*3)):
                if tag not in ("wrong_way","overshoot","unresolved"):
                    continue
                result.append(dict(acc=r["acc"], arm=k, target=TARGETS[j], code=tag,
                                   available=r["reported"], harm=-arm["gain"][j] if r["reported"] else None))
    return result


def build(outputs):
    rows = cases(outputs)
    summary = summarize(rows)
    portfolio, pairs = portfolios()
    failures = memory(rows)
    result = dict(**summary, portfolio=portfolio, weights=WEIGHTS, total=None,
                  semantics=None, splits=partitions(rows), design=DESIGN,
                  failure_counts=dict(Counter(x["code"] for x in failures)),
                  hashes=dict(outputs=digest(outputs), rows=digest(rows), pairs=digest(pairs),
                              failures=digest(failures)), release="historical-only")
    return result, rows, pairs, failures


def export():
    diagnose()
    outputs = load_outputs()
    result, *_ = build(outputs)
    seal(OUTPUT, outputs, False)
    seal(SNAP, result, False)
    print("sealed", digest(result))


def audit():
    outputs = load(OUTPUT)["payload"]
    result = build(outputs)
    require(digest(result[0]) == load(SNAP)["sha"] ==
            "656591a704f275214b3b00908115186c62706930714ae99ac74f1c7a083d0b85", "replay mismatch")
    return result


def dashboard():
    result, rows, _, _ = audit()
    try:
        forward = paper()
    except (KeyError, ValueError, OSError, TypeError):
        forward = {"error": True}
    return dict(**result, cases=rows, paper=forward, stress=diagnostics(rows))


def database():
    result, rows, pairs, failures = audit()
    links = positions()
    db = RUN / "manager.sqlite"
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.executescript("""
        BEGIN IMMEDIATE;
        DROP TABLE IF EXISTS forecasts;
        DROP TABLE IF EXISTS filings;
        DROP TABLE IF EXISTS attribution;
        DROP TABLE IF EXISTS positions;
        DROP TABLE IF EXISTS failures;
        DROP TABLE IF EXISTS risk;
        CREATE TABLE filings(acc TEXT PRIMARY KEY,cik INTEGER,name TEXT,sic TEXT,filed TEXT,reported TEXT,actual_bp TEXT);
        CREATE TABLE forecasts(acc TEXT,arm TEXT,driver TEXT,pos TEXT,neg TEXT,estimate_bp TEXT,loss REAL,
                               PRIMARY KEY(acc,arm));
        CREATE TABLE attribution(h INTEGER,i INTEGER,entry TEXT,exit TEXT,v19 REAL,spy REAL,v21 REAL,
                     selection REAL,valuation REAL,timing REAL,sizing REAL,missing INTEGER,unresolved INTEGER,
                     PRIMARY KEY(h,i));
        CREATE TABLE positions(i INTEGER,acc TEXT,signal TEXT,ticker TEXT,v19 REAL,v21 REAL,PRIMARY KEY(i,ticker));
        CREATE TABLE failures(acc TEXT,arm TEXT,target TEXT,code TEXT,available TEXT,harm REAL,
                     PRIMARY KEY(acc,arm,target));
        CREATE TABLE risk(year INTEGER PRIMARY KEY,risk REAL,active REAL);
        """)
        for r in rows:
            conn.execute("INSERT INTO filings VALUES(?,?,?,?,?,?,?)",
                         (r["acc"],r["cik"],r["name"],r["industry"],r["filed"],r["reported"],
                          json.dumps(r["actual"]) if r["actual"] else None))
            for arm, a in r["arms"].items():
                conn.execute("INSERT INTO forecasts VALUES(?,?,?,?,?,?,?)",
                             (r["acc"],arm,a.get("driver"),a.get("pos",{}).get("hash"),
                              a.get("neg",{}).get("hash"),json.dumps(a["point"]),a["loss"]))
        conn.executemany("INSERT INTO positions VALUES(?,?,?,?,?,?)", links or [])
        conn.executemany("INSERT INTO attribution VALUES(:h,:i,:entry,:exit,:v19,:spy,:v21,:selection,"
                         ":valuation,:timing,:sizing,:missing,:unresolved)", pairs)
        conn.executemany("INSERT INTO failures VALUES(:acc,:arm,:target,:code,:available,:harm)", failures)
        conn.executemany("INSERT INTO risk VALUES(:year,:risk,:active)", result["portfolio"]["history"])
        joined = conn.execute("SELECT count(distinct acc) FROM positions JOIN filings USING(acc)").fetchone()[0]
    conn.close()
    print("manager.sqlite", len(rows), "filings", len(pairs), "cohorts", len(failures), "flags",
          "historical position matches", joined if links is not None else "unavailable")


def available(failures, cutoff):
    from datetime import date
    day = date.fromisoformat(cutoff)
    return [r for r in failures if r["available"] and date.fromisoformat(r["available"]) < day]


def command(args):
    if args.task == "prepare":
        from .design import prepare
        prepare()
    elif args.task == "infer":
        from .infer import infer
        infer()
    elif args.task == "export":
        export()
    elif args.task == "index":
        database()
    elif args.task == "memory":
        require(args.as_of, "memory requires --as-of YYYY-MM-DD")
        observed = available(audit()[3], args.as_of)
        print(json.dumps(observed, ensure_ascii=False))
    elif args.task == "inspect":
        row = next((r for r in audit()[1] if r["acc"] == args.acc), None)
        require(row is not None, "unknown accession")
        print(json.dumps(row, ensure_ascii=False, indent=2))
    else:
        result, rows, _, _ = audit()
        diagnostics(rows)
        print("V23 replay OK", len(result["rounds"]), "rounds", result["n"], "settled",
              "forecast gate", result["passed"], "RSI locked")
