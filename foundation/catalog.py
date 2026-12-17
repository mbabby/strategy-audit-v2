"""Seal full panels only after independent QA. Fail closed for research and monitoring."""
from collections import Counter
from datetime import date,timedelta,datetime,timezone
import json
import gzip
from pathlib import Path
import fcntl
from contextlib import contextmanager

from .ingest import (HOME,RUN,HISTORY,FIRST,VENUES,SOURCE,read,save,packed,market,feeds,yahoo,
                     validate,capture)
from . import evidence
from research_export import table


@contextmanager
def lock():
    RUN.mkdir(parents=True,exist_ok=True)
    with (RUN/"writer.lock").open("a") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def sessions(root,v,end):
    path=root/(v+".sessions")
    if not path.exists():
        if v=="SPOT":
            a=date(2017,8,1)
            dates=[(a+timedelta(days=i)).isoformat() for i in range((date.fromisoformat(end)-a).days+1)]
        else:
            dates=yahoo("^GSPC" if v=="US" else "000001",v,end,calendar=True)
        save(path,dates)
    dates=read(path)
    if not dates or dates!=sorted(set(dates)) or dates[-1]>end or (
            date.fromisoformat(end)-date.fromisoformat(dates[-1])).days>12:
        raise ValueError("calendar "+v)
    return dates


def file_rows(path,expected=None):
    raw=gzip.decompress(path.read_bytes())
    h=market.sha(raw)
    if expected and h!=expected:
        raise ValueError("行情快照已变动 "+path.name)
    return json.loads(raw),h


def assess(rows,calendar):
    dates=[x[0] for x in rows]
    observed=set(dates)
    if observed.difference(calendar):
        raise ValueError("off-calendar")
    expected=[d for d in calendar if d>=dates[0]]
    tail=0
    for d in reversed(expected):
        if d not in observed:
            break
        tail+=1
    return dict(first=dates[0],last=dates[-1],n=len(rows),missing=len(expected)-len(rows),
                consecutive=tail,latest=dates[-1]==calendar[-1],eligible=tail>=252)


def counts(items):
    result=[]
    for v in VENUES:
        group=[a for a in items if a["venue"]==v]
        result.append(dict(venue=v,source=SOURCE[v],listed=len(group),
           loaded=sum(x.get("n",0)>0 for x in group),bars=sum(x.get("n",0) for x in group),
           eligible=sum(bool(x.get("eligible")) for x in group),
           continuous=sum(x.get("missing")==0 for x in group),
           stale=sum(x.get("latest")==False for x in group),
           long_history=sum(x.get("first","9999")<="2011-12-16" and x.get("latest",False) for x in group),
           checked=sum(x.get("status")=="checked" for x in group),
           conflicts=sum(x.get("status")=="conflict" for x in group)))
    return result


def inspect(root,end):
    universe=read(root/"universe.json")
    items=[]
    files={}
    for v in VENUES:
        cal=sessions(root,v,end)
        available=set(cal)
        for s in universe["symbols"][v]:
            key=v+"."+s
            entry=dict(venue=v,symbol=s,status="single",eligible=False)
            path=root/v/(s+".gz")
            items.append(entry)
            if not path.exists():
                entry["status"]="absent"
                continue
            rows,h=file_rows(path)
            files[key]=h
            validate(rows,end)
            if any(x[0] not in available for x in rows):
                entry["status"]="calendar"
                continue
            entry.update(assess(rows,cal))
            if s in feeds.ALL[v]:
                aux=root/"evidence"/(key+".json")
                if aux.exists():
                    entry.update(evidence.compare(v,rows,read(aux)))
                else:
                    entry["status"]="partial"
                if entry["status"]!="checked":
                    entry["eligible"]=False
    inputs={str(p.relative_to(root)):market.sha(p.read_bytes()) for p in
            [root/"universe.json",*root.glob("*.sessions"),*(root/"evidence").glob("*.json")]}
    return dict(end=end,summary=counts(items),items=items,files=files,inputs=inputs)


def seal(end):
    root=HOME/end
    if (root/"manifest.json").exists():
        return verify(end)
    book=inspect(root,end)
    if any(x["loaded"]<.9*x["listed"] for x in book["summary"]):
        raise ValueError("行情覆盖不足 90%，修复后重复 build 续传")
    required=["vix",*map(str,range(2011,int(end[:4])+1)),
              *(v+"."+s for v in VENUES for s in feeds.ALL[v])]
    if any("evidence/"+name+".json" not in book["inputs"] for name in required):
        raise ValueError("宏观或核对数据未下载完整，重新运行 build 续传")
    save(root/"manifest.json",dict(book=book,sha=market.sha(packed(book))))
    return verify(end)


def book(end=HISTORY):
    item=read(HOME/end/"manifest.json")
    if market.sha(packed(item["book"]))!=item["sha"]:
        raise ValueError("清单哈希不符")
    return item["book"]


def verify(end=HISTORY):
    result=book(end)
    if result!=inspect(HOME/end,end):
        raise ValueError("数据或质量报告与封存时不一致")
    table(RUN/("coverage-"+end+".csv"),result["items"])
    for row in result["summary"]:
        print(row,flush=True)
    return result


def build(end):
    with lock():
        root=HOME/end
        if not (root/"manifest.json").exists():
            _,errors=capture(end)
            if errors:
                capture(end)
            if evidence.collect(end):
                evidence.collect(end)
        return seal(end)
