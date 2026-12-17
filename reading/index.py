"""Match filing text to the original SEC publication, then index all available sections."""
import gzip,json,tarfile,re,sys
from collections import defaultdict,Counter
from datetime import date,datetime
from concurrent.futures import ThreadPoolExecutor,as_completed
import subprocess
from evolution.sources import connect,DATA,checksum
from foundation.ingest import packed,market,read,save
from factors.study import seal
from recovery.paper import load as checked
from earning import panel
from . import language as nlp,mirror,sources
from .sources import HOME,HERE

ITEMS="1 1A 1B 2 3 4 5 6 7 7A 8 9 9A 9B 10 11 12 13 14 15".split()
HEADER=re.compile(r"(?i)(?:period|year|quarter)\s+(?:ended|ending)\W{1,14}([a-z]{3,9})\.?\s+(\d{1,2})\s*,?\s*(20\d\d)")
CUTOFF="2023-10-31"


def period(text):
    prefix=re.sub(r"\s+"," ",re.sub(r"<[^>]{1,300}>|[|#*]"," ",text[:5400]))
    for match in HEADER.finditer(prefix):
        try:
            month,day,year=match.groups()
            return datetime.strptime(month[:3]+" "+day+" "+year,"%b %d %Y").date()
        except ValueError:
            pass


def link(candidates,day=None,end=None):
    if day:
        hits=[r for r in candidates if r["filed"]==day]
    elif end:
        # SEC numeric archive rounds some fiscal-year ends to calendar month end.
        hits=[r for r in candidates if abs((date.fromisoformat(r["end"])-end).days)<=7 and
              end<date.fromisoformat(r["filed"])]
    else:
        return None
    return hits[0] if len(hits)==1 else None


def registry():
    data,prices,base=panel.load()
    firms={x["cik"] for m in data["months"] for x in m["stocks"].values()}
    firms.update(x["cik"] for m in prices["months"][:120] for x in m["stocks"].values())
    with connect() as db:
        db.read_parquet(str(DATA/"sub/*.parquet"),union_by_name=True).create_view("s")
        rows=db.sql(f"""select distinct cik::bigint,adsh,form,try_strptime(period,'%Y%m%d')::date as ending,
                try_strptime(filed,'%Y%m%d')::date as published from s where form in ('10-K','10-Q')
                and try_cast(cik as bigint) in {tuple(sorted(firms))} and published<'{CUTOFF}'
                and published-ending between 1 and 180 order by 5,2""").fetchall()
    return [dict(cik=k,acc=a,form=f,end=str(e),filed=str(d)) for k,a,f,e,d in rows],base


def documents(name,db,lookup):
    if name.startswith("extra"):
        for k in sorted(read(HERE/"annual.json"))[int(name[-1])::4]:
            with tarfile.open(HOME/"annual"/k,"r:gz") as archive:
                meta=next(t for t in archive if t.name.endswith("/manifest.json"))
                cik=int(json.load(archive.extractfile(meta))["cik"])
                if (cik,"10-K") not in lookup:
                    continue
                for entry in archive.getmembers():
                    if not entry.isfile() or not entry.name.endswith(".md") or entry.size>16000000:
                        continue
                    text=archive.extractfile(entry).read().decode("utf-8",errors="replace")
                    yield cik,"10-K",None,text,k
        return
    db.read_parquet(str(HOME/"source"/name)).create_view("raw")
    if name.startswith("train"):
        for year in (2022,2023):
            for q in (1,2,3):
                column=f"{year}_10q_q{q}"
                for cik,text in db.sql(f'select "CIK","{column}" from raw order by "CIK"').fetchall():
                    if text and (int(cik),"10-Q") in lookup:
                        yield int(cik),"10-Q",None,text,name
    else:
        # Explicit allowlist: the third-party return and market-cap columns are never selected.
        cols=",".join("item_"+s for s in ITEMS)
        cursor=db.execute("select cik::bigint,date::date,"+cols+" from raw order by 1,2")
        while True:
            rows=cursor.fetchmany(16)
            if not rows:
                break
            for cik,day,*parts in rows:
                if (cik,"10-K") in lookup:
                    yield cik,"10-K",str(day),parts,name


def worker(name):
    links=defaultdict(list)
    for row in read(HOME/"registry.json"):
        links[row["cik"],row["form"]].append(row)
    stats=Counter()
    out=[]
    with connect() as db:
        for cik,form,day,raw,source in documents(name,db,links):
            rec=link(links[cik,form],day,None if day else period(raw))
            if not rec:
                stats["unmatched"]+=1
                continue
            parts=list(zip([v.lower() for v in ITEMS],raw)) if day else nlp.unpack(raw,form=="10-Q")
            text="\n".join(s or "" for k,s in parts)
            if len(text)<20000 or not re.search(r"(?i)management.{0,15}discussion",text):
                stats["incomplete"]+=1
                continue
            features=nlp.extract(parts,form)
            if features["chars"]<20000:
                stats["incomplete"]+=1
                continue
            out.append(dict(**rec,source=source,hash=nlp.code(text),**features))
            stats["accepted"]+=1
    target=HOME/"index"/(name+".gz")
    payload=dict(records=out,stats=dict(stats))
    market.atomic_save(target,gzip.compress(packed(payload),compresslevel=2,mtime=0))
    print(name,dict(stats),flush=True)


def shard(name,verify=False):
    path=HOME/"index"/(name+".gz")
    if not path.exists() or verify:
        subprocess.run([sys.executable,"-c","import sys;sys.path.insert(0,'core');from reading.index import worker;worker(sys.argv[1])",name],
                       cwd=HERE.parent,check=True)
    return json.loads(gzip.decompress(path.read_bytes()))


def combine(batches):
    docs={}
    counts=Counter()
    for name in sorted(batches):
        x=batches[name]
        counts.update(x["stats"])
        for row in x["records"]:
            a=row["acc"]
            if a in docs:
                counts["duplicates"]+=1
                continue
            docs[a]=row
    return docs,dict(counts)


def start():
    rows,key=registry()
    save(HOME/"registry.json",rows)
    return key


def build(verify=False):
    key=start()
    annual=sources.annual()
    for k in mirror.FILES:
        mirror.shard(k)
    names=[*mirror.FILES,*["extra"+str(i) for i in range(4)]]
    batches={}
    with ThreadPoolExecutor(4) as pool:
        futures={pool.submit(shard,name,verify):name for name in names}
        for task in as_completed(futures):
            batches[futures[task]]=task.result()
    docs,stats=combine(batches)
    raw=packed(docs)
    counts=Counter(x["form"] for x in docs.values())
    stamp=seal(HOME/"manifest.json",dict(sha=market.sha(raw),base=key,registry=checksum(HOME/"registry.json"),
       counts=dict(counts),stats=stats,inputs=market.sha(packed([annual,mirror.FILES])),
       code={k:checksum(HERE/k) for k in ("language.py","index.py")}),verify)
    if not verify:
        market.atomic_save(HOME/"docs.gz",gzip.compress(raw,compresslevel=2,mtime=0))
    if load()[1]!=stamp:
        raise ValueError("index hash")
    print("index",stamp,counts,stats,flush=True)


def load():
    obj=checked(HOME/"manifest.json")
    raw=gzip.decompress((HOME/"docs.gz").read_bytes())
    if market.sha(raw)!=obj["payload"]["sha"]:
        raise ValueError("changed text")
    return json.loads(raw),obj["sha"]
