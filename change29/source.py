"""Join filings on issuer and fiscal period. Keep the original V27 universe until month 120."""
from collections import defaultdict
from datetime import date
from math import sqrt
from statistics import stdev
from decision27 import DOC,DATA,load,lock,checksum,index,PRICES,TEXT,connect,cards,digest
from reading import language
from value import accounts,engine,portfolio
from rank28.extension import construct,extract
from .rules import preceding,need,slate,implied

LOCAL=DATA.parent/"change29"
PLAN=DOC/"v29-plan.json"
REVIEWS=DOC/"v29-reviews.json"
TAPE=DOC/"v29-tape.json"
RESULT=DOC/"v29-report.json"
URL="https://huggingface.co/datasets/hfmlsoc/sp500_dataset_sec_10k/resolve/03a007f0df32ad2b330ffd81ad1312ca082b1eb3/data/"
HASHES=["57b4d371a2b67eeed2241d165902fb436736d42333f39bc4b124375d0bb11835",
        "146ecc1612688abc61e81ba2ae0bd352735962e41d8b556999d1282b0c58a3f8"]


def lookup(rows,cik,end):
    matches=[x for x in rows if x["cik"]==cik and
             abs((date.fromisoformat(x["end"])-date.fromisoformat(end)).days)<=7]
    return matches[0] if len(matches)==1 else None


def polarity(doc):
    return sum((1 if k in language.GOOD else -1)*v for k,v in doc["topics"].items())


def additional(db,annual,old):
    links=defaultdict(list)
    for f in annual:
        if f["filed"]>="2022-01-01":
            links[f["cik"]].append(f)
    docs={}
    for n,key in enumerate(HASHES):
        path=LOCAL/f"{n}.parquet"
        need(checksum(path)==key,"new source")
        cur=db.execute('SELECT CIK,"2022_10k","2023_10k","2024_10k" FROM read_parquet(?)',[str(path)])
        while True:
            rows=cur.fetchmany(8)
            if not rows:
                break
            for cik,*texts in rows:
                for text in texts:
                    if not text or len(text)<20000:
                        continue
                    end=index.period(text)
                    if not end:
                        continue
                    x=lookup(links[int(cik)],int(cik),str(end))
                    if not x or x["acc"] in old:
                        continue
                    doc=dict(cik=x["cik"],filed=x["filed"],form="10-K",acc=x["acc"],
                             end=x["end"],hash=language.code(text),
                             **language.extract(language.unpack(text),"10-K"))
                    if x["acc"] in docs:
                        need(docs[x["acc"]]==doc,"conflicting records")
                    docs[x["acc"]]=doc
    return docs


def upstream(refresh=False):
    old,h=index.load()
    need(h==TEXT and checksum(DATA/"prices.parquet")==PRICES,"source")
    old={k:v for k,v in old.items() if v["form"]=="10-K"}
    annual,_=accounts.load()
    with connect() as db:
        annual.extend(extract(db))
        path=LOCAL/"extra.json"
        if refresh or not path.exists():
            lock(path,additional(db,annual,old))
    return annual,old,load(path)["payload"]


def pool_at(db,m,base,docs):
    names=portfolio.rank_month(m)["good"]
    need(names==[x["symbol"] for x in base["pool"]] and m["signal"]==base["signal"],"pool")
    bars=dict(db.execute("""select ticker,list(adj_close order by date desc) from quotes
            where ticker in (select unnest(?)) and date::date<=?::date
            and date::date>?::date-interval 140 day and adj_close>0 and volume>0 and high>low
            group by ticker""",[names,m["signal"],m["signal"]]).fetchall())
    pool=[]
    for s,b in zip(names,base["pool"]):
        x=m["stocks"][s]
        need(x["filed"]<m["signal"] and b["acc"]==x["accession"],"timing")
        v=bars.get(s,[])[:64]
        vol=round(sqrt(252)*stdev(a/b-1 for a,b in zip(v,v[1:])),6) if len(v)==64 else None
        pool.append(dict(symbol=s,acc=x["accession"],cik=x["cik"],filed=x["filed"],sector=b["sector"],
                         sic=x["sic"],history=x["history"],roc=x["roc"],equity=x["equity"],
                         vol=vol,ids=sorted(cards(x,docs)),multiple=x["cap"]/x["flow"],
                         implied=implied(x["cap"],x["flow"]),growth=x["growth"]))
    return pool


def materials(f,docs):
    packet=cards(dict(accession=f["acc"],**{k:f[k] for k in ("name","filed","cik")}),docs)
    return {k:v for k,v in packet.items() if v["section"] in ("7","1","1a","body")}


def prepare(annual,old,extra):
    docs={**old,**extra}
    base=load(DOC/"v28-plan.json")
    need(base["sha"]=="dd982f3581c01e7468c0164dc6c4ff928b8d15de622c45b70a222dfb966dc8d0","V28")
    orig=load(DOC/"v27-offsets.json")
    need(orig["sha"]=="6795a4936dfb8e380629d3b748e1d3f7a1bd52ab04135420fec499378903f2bb","V27")
    months=[]
    needed=set()
    existing=set()
    with connect() as db:
        p=construct(db,annual)
        for i,b in enumerate(base["payload"]["months"]):
            m=p["months"][i]
            pool=pool_at(db,m,b,old if i<120 else docs)
            pairs=slate(pool)
            if i<120:
                need([[pool[j]["symbol"] for j in pair] for pair in pairs[:4]]==
                     orig["payload"][i]["pairs"],"V27 changes")
            existing.update(x["cik"] for x in pool)
            needed.update(pool[j]["acc"] for j in sum(pairs,[]))
            months.append(dict(entry=m["entry"],signal=m["signal"],pool=pool,pairs=pairs))
    by_id={x["acc"]:x for x in annual}
    history=defaultdict(list)
    for x in annual:
        history[x["cik"]].append(x)
    cases={}
    packets={}
    # Reserve issuers never in the V28 quality universe. No future filing required.
    outside=defaultdict(list)
    for acc in sorted(docs):
        f=by_id.get(acc)
        if not f or (acc not in needed and f["cik"] in existing):
            continue
        a=engine.cashflow(f["years"][0])
        if a is None or a<=0:
            continue
        b=preceding(f,history[f["cik"]])
        before=b and b["acc"] in docs and materials(b,docs)
        now=materials(f,docs)
        if not now or not before:
            continue
        prior=engine.cashflow(b["years"][0])
        if acc not in needed and (not prior or prior<=0 or f["filed"]>="2024-10-01"):
            continue
        record=dict(cik=f["cik"],acc=acc,previous=b["acc"],end=f["end"],filed=f["filed"],
                    prior_filed=b["filed"],prior_end=b["end"],outside=acc not in needed,
                    delta=polarity(docs[acc])-polarity(docs[b["acc"]]),
                    fcf_ratio=round(a/prior,5) if prior and prior>0 else None)
        if acc not in needed:
            outside[f["cik"]].append(acc)
        cases[acc]=record
        packets[acc]=dict(previous=before,current=now)
    # First maximize distinct issuers, then fill to at least 520 paired cases.
    queue=[(i,digest(["29hold",a]),a) for group in outside.values()
           for i,a in enumerate(sorted(group,key=lambda a:digest(["29period",a])))]
    count=max(200,520-len(needed.intersection(cases)))
    chosen=needed.union(a for i,h,a in sorted(queue)[:count])
    cases={a:r for a,r in cases.items() if a in chosen}
    return dict(months=months,cases=cases,extra=digest(extra),new_docs=len(extra),
                annual=len(annual),issuers=len(history)),{a:packets[a] for a in cases},p


if __name__=="__main__":
    signals,packets,_=prepare(*upstream())
    lock(LOCAL/"private.json",dict(signals=signals,packets=packets))
    print(len(packets),signals["new_docs"],sum(r["outside"] for r in signals["cases"].values()))
