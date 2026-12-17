"""A separate daily watchlist. A failed refresh never replaces a verified snapshot."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,date,timedelta,timezone
import time
import gzip

from . import evidence
from .catalog import lock
from .ingest import RUN,HOME,VENUES,feeds,market,read,save,jsonget,packed,yahoo,spot,validate

WATCH=HOME/"daily"
LATEST=RUN/"current.json"
LOG=RUN/"monitor.json"


def utc():
    return datetime.now(timezone.utc)


def cutoff():
    return (utc().date()-timedelta(days=1)).isoformat()


def tencent(s,end,begin):
    # A same-date verified native snapshot can be reused, never an older session.
    if (feeds.BASE/end/"manifest.json").exists():
        return [[x.time[:10],x.open,x.close,x.high,x.low,x.volume,x.raw_close]
                for x in feeds.load(s,end) if x.time[:10]>=begin]
    symbol=("sh" if s.startswith(("5","6")) else "sz")+s
    def query(mode):
        url=("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="
             f"{symbol},day,{begin},{end},640,{mode}")
        return jsonget(url)["data"][symbol][mode+"day"]
    adjusted,raw=query("qfq"),query("")
    if [r[0] for r in raw]!=[r[0] for r in adjusted]:
        raise ValueError("备源复权日历不匹配")
    return [[a[0],*map(float,a[1:6]),float(r[2])] for a,r in zip(adjusted,raw)]


def observations(end):
    begin=(date.fromisoformat(end)-timedelta(days=475)).isoformat()
    calls={}
    for v in VENUES:
        if v!="SPOT":
            calls[v]=(yahoo,("^GSPC" if v=="US" else "000001",v,end,begin,True))
        for s in feeds.ALL[v]:
            k=v+"."+s
            calls[k]=(spot,(s,end,begin)) if v=="SPOT" else (yahoo,(s,v,end,begin))
            calls["check."+k]=(evidence.second,(v,s,end))
    for key in ("vix",str(int(end[:4])-1),end[:4]):
        calls[key]=(evidence.macro,(key,end))
    data={}
    errors=[]
    def fetch(fn,args):
        for attempt in range(3):
            try:
                values=fn(*args)
                if not values:
                    raise ValueError("empty")
                return values
            except Exception:
                if attempt==2:
                    raise
                time.sleep(2**attempt)
    with ThreadPoolExecutor(4) as pool:
        jobs={pool.submit(fetch,fn,args):k for k,(fn,args) in calls.items()}
        for f in as_completed(jobs):
            try:
                data[jobs[f]]=f.result()
            except Exception as e:
                errors.append(jobs[f]+" "+type(e).__name__)
    data["fallback"]=[]
    if "CN" in data:
        for s in feeds.ALL["CN"]:
            key="CN."+s
            if [r[0] for r in data.get(key,[])[-252:]]!=data["CN"][-252:]:
                # Replace the entire rolling series. Never paste a different adjustment factor onto a tail.
                try:
                    data[key]=fetch(tencent,(s,end,begin))
                except Exception as exc:
                    raise ValueError(key+" 腾讯备用行情不可用") from exc
                data["fallback"].append(key)
                errors=[e for e in errors if not e.startswith(key+" ")]
    if errors:
        raise ValueError("无法获取 "+", ".join(sorted(errors)))
    return data


def check(data,end):
    checks={}
    for v in VENUES:
        dates=data.get(v)
        if v!="SPOT" and (not dates or dates!=sorted(set(dates)) or len(dates)<252 or dates[-1]>end or
                         (date.fromisoformat(end)-date.fromisoformat(dates[-1])).days>10):
            raise ValueError("日历异常 "+v)
        if v=="SPOT":
            dates=[str(date.fromisoformat(end)-timedelta(days=i)) for i in reversed(range(252))]
        for s in feeds.ALL[v]:
            k=v+"."+s
            rows=data[k]
            validate(rows,end)
            if [r[0] for r in rows[-252:]]!=dates[-252:]:
                raise ValueError(k+" 未覆盖最近 252 个交易日")
            other=data["check."+k]
            checks[k]=evidence.compare(v,rows,other)
            if checks[k]["status"]!="checked":
                raise ValueError(k+" 双源异常 "+checks[k]["status"])
            if not other or max(other)!=rows[-1][0]:
                raise ValueError(k+" 独立源末日不符")
    rates={**data[str(int(end[:4])-1)],**data[end[:4]]}
    for series in (rates,data["vix"]):
        if not series or not 0<=(date.fromisoformat(end)-date.fromisoformat(max(series))).days<=7:
            raise ValueError("宏观数据过期")
    return checks


def current():
    info=read(LATEST)
    raw=gzip.decompress((WATCH/(info["end"]+".gz")).read_bytes())
    if market.sha(raw)!=info["sha"]:
        raise ValueError("日更快照发生变化")
    import json
    data=json.loads(raw)
    check(data,info["end"])
    return info,data


def sync():
    end=cutoff()
    with lock():
        if LATEST.exists() and read(LATEST)["end"]==end:
            info,_=current()
            save(LOG,dict(status="ok",end=end,time=utc().isoformat()))
            return info
        save(LOG,dict(status="running",end=end,time=utc().isoformat()))
        try:
            data=observations(end)
            checks=check(data,end)
            raw=packed(data)
            info=dict(end=end,sha=market.sha(raw),verified=len(checks),time=utc().isoformat(),fallback=data["fallback"],
                      dates={v:data[v+"."+feeds.ALL[v][0]][-1][0] for v in VENUES})
            market.atomic_save(WATCH/(end+".gz"),gzip.compress(raw,compresslevel=3,mtime=0))
            save(LATEST,info)
            save(LOG,dict(status="ok",end=end,time=utc().isoformat()))
            return info
        except Exception as exc:
            save(LOG,dict(status="failed",end=end,time=utc().isoformat(),error=str(exc)[:400]))
            raise


def health():
    state=read(LOG) if LOG.exists() else dict(status="empty")
    if LATEST.exists():
        state["last"]=read(LATEST)
        state["stale"]=state["last"]["end"]<cutoff()
        try:
            current()
        except (OSError,KeyError,ValueError):
            state["status"]="invalid"
    return state


def loop():
    while True:
        try:
            if utc().hour>=1:
                sync()
                from . import paper
                if paper.BOOK.exists():
                    paper.mark()
        except Exception as exc:
            print("V11 更新告警",type(exc).__name__,str(exc)[:150],flush=True)
        time.sleep(3600*3)
