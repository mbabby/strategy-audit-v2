"""Public results contain derived features and evidence hashes, never filing extracts or model weights."""
import csv,re
from collections import Counter
from . import study,forecast,panel,evaluate,analyst,guidance,diagnostic
from .archive import DOC,HOME,RUN,digest,read,save
from .study import checked,require,checksum

V19="a275e17eea0ea4da0f997f20014eb94ea2d31cd9eb5ccbce3f8e87d54a918af6"


def snapshot():
    local=(RUN/"result.json").is_file()
    r=checked(RUN/"result.json" if local else DOC/"v22-snapshot.json")
    return dict(**r["payload"],local=local,sha=r["sha"])


def cases():
    if (RUN/"records.json").exists():
        return checked(RUN/"records.json")["payload"]
    return public_records()


def public_records():
    rows=read(DOC/"v22-records.json")
    for x in rows:
        for p in x["opinions"].values():
            p["key"]=p.pop("prompt_sha256")
    return rows


def inspect(acc):
    x=next((x for x in cases() if x["acc"]==acc),None)
    if x is None:
        raise ValueError("unknown accession")
    inputs=read(HOME/"blind.json")[acc]
    result={}
    for k,p in x["opinions"].items():
        opinion=read(HOME/"opinions"/f"{acc}-{k}.json")
        require(analyst.key(inputs,k)==p["key"] and digest(opinion["note"])==p["note_hash"],"opinion")
        result[k]=dict(**p,note=opinion["note"],extract=next(r["text"] for r in inputs["roles"][k] if r["hash"]==p["evidence"]))
    for k,v in result.items():
        path=HOME/"memos"/f"{acc}_{k}.json"
        if path.is_file():
            v["memo"]=screen(read(path),x["filed"])
    return dict(**x,review=result)


def screen(m,asof):
    # Years were masked before generation. An explicit year therefore has no source.
    refs=set(re.findall(r"\[([^\]]+)\]",m["review"]))
    issues=[]
    if not refs or not refs.issubset(m["sources"]):
        issues.append("citation")
    if re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)",m["review"]):
        issues.append("year")
    if any(s["filed"]>asof for s in m["sources"].values()):
        issues.append("date")
    return dict(issues=issues,review=m["review"] if not issues else None,
                sources={k:m["sources"][k] for k in sorted(refs) if k in m["sources"]})


def memo_checks():
    ids=checked(RUN/"sample.json")["payload"]["ids"][::24]
    dates={r["acc"]:r["filed"] for r in checked(HOME/"panel.json")["payload"]["records"]}
    checks=[]
    for acc in ids:
        for role in analyst.ROLES:
            m=read(HOME/"memos"/f"{acc}_{role}.json")
            check=screen(m,dates[acc])
            checks.append(dict(acc=acc,role=role,sha=digest(m),issues=" ".join(check["issues"]),
                               ok=not check["issues"]))
    return checks


def history(cik):
    data=read(DOC/"v22-guidance.json")
    return [r for r in data if r["cik"]==cik and "due" in r]


def table(name,rows):
    path=DOC/f"v22-{name}.csv"
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=sorted(set().union(*rows)),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return checksum(path)


def exports(data,records,result):
    pool=[{k:r[k] for k in ("cik","acc","year","filed","reported","actual","trend","typical","assets","level")} for r in data["records"]]
    save(DOC/"v22-training.json",pool)
    public=[]
    for x in records:
        opinions={k:{("prompt_sha256" if name=="key" else name):v for name,v in p.items()}
                  for k,p in x["opinions"].items()}
        public.append(dict(x,opinions=opinions))
    save(DOC/"v22-records.json",public)
    save(DOC/"v22-guidance.json",data["ledger"])
    sums={"guidance":table("guidance",data["ledger"]),"memos":table("memos",memo_checks())}
    stats=result["payload"]["results"]
    sums["rounds"]=table("rounds",[dict(year=r["year"],n=r["n"],**{k:x["loss"] for k,x in r["arms"].items()})
                                 for r in stats["rounds"]])
    sums["tests"]=table("tests",[dict(pair=k,**x) for k,x in stats["tests"].items()])
    rows=[]
    for x in records:
        for k,values in x["points"].items():
            for j,v in enumerate(values):
                rows.append(dict(acc=x["acc"],cik=x["cik"],filed=x["filed"],year=x["year"],target=x["target"],
                    reported=x["reported"],arm=k,metric=forecast.TASKS[j],forecast=v,
                    actual=x["actual"][j] if x["actual"] else None,**(x["intervals"][k][j] or {})))
    sums["predictions"]=table("predictions",rows)
    save(DOC/"v22-alignment.json",diagnostic.alignment(records,result["payload"]["folds"]))
    save(DOC/"v22-snapshot.json",result)
    save(DOC/"v22-inputs.json",dict(protocol=checked(RUN/"protocol.json"),sample=checked(RUN/"sample.json"),
         training=digest(pool),csv=sums,result=result["sha"]))


def export():
    study.run(True)
    exports(checked(HOME/"panel.json")["payload"],checked(RUN/"records.json")["payload"],checked(RUN/"result.json"))
    audit()


def audit():
    result=checked(DOC/"v22-snapshot.json")
    d=result["payload"]
    require(checksum(DOC/"v19-cohorts.csv")==V19,"V19 changed")
    with (DOC/"v19-cohorts.csv").open() as f:
        require(sum(r["arm"]=="quality" for r in csv.DictReader(f))==480,"V19 quality count")
    meta=read(DOC/"v22-inputs.json")
    for k in ("protocol","sample"):
        require(digest(meta[k]["payload"])==meta[k]["sha"],k)
    spec=meta["protocol"]["payload"]
    require(meta["result"]==result["sha"] and meta["protocol"]["sha"]==d["protocol"] and
            spec["sample"]==meta["sample"]["sha"] and spec["legacy"]==V19,"manifest")
    require(analyst.SPEC==spec["model"] and all(checksum(analyst.HERE/k)==h for k,h in spec["code"].items()),"code")
    for k,h in meta["csv"].items():
        require(checksum(DOC/f"v22-{k}.csv")==h,k)
    rows=public_records()
    pool=read(DOC/"v22-training.json")
    ledger=read(DOC/"v22-guidance.json")
    require(digest(rows)==d["records"] and digest(pool)==meta["training"] and digest(ledger)==d["ledger"],"tables")
    ids=panel.sample(pool)
    require(ids==meta["sample"]["payload"]["ids"] and sorted(ids)==sorted(x["acc"] for x in rows),"sample")
    by_id={x["acc"]:x for x in pool}
    for x in rows:
        require(all(x[k]==v for k,v in by_id[x["acc"]].items()),"case data")
        require(guidance.known(ledger,x["cik"],x["filed"])==x["history"],"management memory")
    for x in ledger:
        if x["status"]=="resolved":
            require(x["reported"]>x["filed"] and x["inside"]==(x["low"]<=x["actual"]<=x["high"])
                    and x["near"]==(.9*x["low"]<=x["actual"]<=1.1*x["high"]),"guidance")
    base=[{k:v for k,v in x.items() if k not in ("points","signals","intervals")} for x in rows]
    folds,replayed=study.replay(pool,base)
    require(folds==d["folds"] and replayed==rows,"walk forward")
    require(study.outcomes(ledger)==d["guidance"] and evaluate.summary(rows)==d["results"],"statistics")
    shift=diagnostic.alignment(rows,folds)
    require(shift==read(DOC/"v22-alignment.json") and all(
        abs(v["original"]-d["results"]["arms"][k]["year_loss"])<1e-10 for k,v in shift.items()),"alignment")
    print("V22 audit OK",len(rows),"filings,",len(rows)*2,"opinions, V19 locked",result["sha"])
