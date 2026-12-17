"""Dated, append-only daily panels. Nothing here updates a historical audit in place."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import gzip
import json
import math
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

import market
from transport import digest

BASE=market.BASE/"data"/"panels"
CUTOFF="2026-12-16"
DEV={"US":["SPY","QQQ"],"CN":["510300"],"SPOT":["BTCUSDT","ETHUSDT"]}
TEST={"US":["XLE","TLT","XLF"],"CN":["510050","159915","512100"],"SPOT":["SOLUSDT","BNBUSDT","XRPUSDT"]}
ALL={"US":list(market.US)+["IWM","EFA","GLD"]+TEST["US"],
     "CN":list(market.CN)+TEST["CN"],"SPOT":list(market.CRYPTO)+TEST["SPOT"]}
VENDORS={"US":"Yahoo Finance","CN":"腾讯证券","SPOT":"Binance spot REST"}
START="2020-01-01"


def get(url):
    raw=subprocess.check_output(["curl","-q","--proto","=https","-fsS","-A","Mozilla/5.0",
          "--max-filesize","6000000","--max-time","35","--retry","2",url],timeout=135)
    return json.loads(raw)


def epoch(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def us(s,end,calendar=False):
    url=("https://query1.finance.yahoo.com/v8/finance/chart/"+s+"?period1="+str(epoch(START))+
         "&period2="+str(epoch(end)+86400)+"&interval=1d&events=div%2Csplits")
    r=get(url)["chart"]["result"][0]
    if r["meta"]["symbol"]!=s.replace("%5E","^") or r["meta"]["exchangeTimezoneName"]!="America/New_York":
        raise ValueError("标的或时区不符")
    q=r["indicators"]["quote"][0]
    for i,t in enumerate(r["timestamp"]):
        d=datetime.fromtimestamp(t,ZoneInfo("America/New_York")).date().isoformat()
        if not START<=d<=end:
            continue
        if calendar:
            yield d
            continue
        o,c,h,l,v=[q[k][i] for k in ("open","close","high","low","volume")]
        f=r["indicators"]["adjclose"][0]["adjclose"][i]/c
        yield [d,o*f,c*f,h*f,l*f,v,o,c]


def cn(s,end,calendar=False):
    symbol=("sh" if s.startswith(("5","6")) else "sz")+s if not calendar else "sh000001"
    for y in range(int(start(s)[:4]),int(end[:4])+1,2):
        last=min(end,str(y+1)+"-12-31")
        def query(mode):
            url=("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="+
                 f"{symbol},day,{y}-01-01,{last},640,{mode}")
            data=get(url)["data"][symbol]
            return data[mode+"day"]
        raw=query("")
        if calendar:
            yield from (row[0] for row in raw)
            continue
        adj=query("qfq")
        if [r[0] for r in raw]!=[r[0] for r in adj]:
            raise ValueError("前复权日期不一致")
        for a,b in zip(adj,raw):
            yield [a[0],*map(float,a[1:6]),float(b[1]),float(b[2])]


def spot(s,end):
    t=epoch(start(s))*1000
    stop=(epoch(end)+86400)*1000
    while t<stop:
        url=("https://data-api.binance.vision/api/v3/klines?symbol="+s+
             f"&interval=1d&limit=1000&startTime={t}&endTime={stop-1}")
        rows=get(url)
        if not rows or rows[0][0]!=t:
            raise ValueError("现货起始日缺失")
        for row in rows:
            if row[0]!=t or row[6]!=t+86399999:
                raise ValueError("现货日界异常")
            o,h,l,c,v=map(float,row[1:6])
            yield [datetime.fromtimestamp(t/1000,timezone.utc).date().isoformat(),o,c,h,l,v,o,c]
            t+=86400000


def start(s):
    if s in ("159915","512100"):
        return "2024-01-01"
    return "2021-01-01" if s=="SOLUSDT" else START


def check(rows,dates):
    if not rows or [r[0] for r in rows]!=dates or dates!=sorted(set(dates)):
        raise ValueError("缺日、重复或日历不符")
    for d,o,c,h,l,v,ro,rc in rows:
        if not (date.fromisoformat(d).isoformat()==d and
                all(math.isfinite(x) and x>0 for x in (o,c,h,l,v,ro,rc)) and
                l<=min(o,c)<=max(o,c)<=h and (o-c)*(ro-rc)>=-1e-8):
            raise ValueError("价格、复权或交易量异常 "+d)


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def write(path,obj):
    market.atomic_save(path,json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2).encode())


def refresh(end):
    d=date.fromisoformat(end)
    if d>=datetime.now(timezone.utc).date() or end<CUTOFF:
        raise ValueError("仅接受已结束的 UTC 日，且不得早于首版截止日")
    folder=BASE/end
    if (folder/"manifest.json").exists():
        return status(end)
    cal={"US":list(us("%5EGSPC",end,True)),"CN":list(cn("",end,True)),
         "SPOT":[(date.fromisoformat(START)+timedelta(days=k)).isoformat()
                 for k in range((d-date.fromisoformat(START)).days+1)]}
    for venue,s in (("US","SPY"),("CN","510300")):
        dates=[b.time[:10] for b in market.load(venue.lower()+"_"+s)[0] if b.time[:10]>=START]
        if dates!=[a for a in cal[venue] if a<="2026-11-30"]:
            raise ValueError("基准与旧日历冲突 "+venue)
        if not cal[venue] or cal[venue][-1]!=end:
            raise ValueError("请指定三个市场均已收盘并有数据的共同日期 "+venue)
    def one(pair):
        venue,s=pair
        path=folder/(s+".json.gz")
        rows=unpack(path) if path.exists() else list({"US":us,"CN":cn,"SPOT":spot}[venue](s,end))
        check(rows,[x for x in cal[venue] if x>=start(s)])
        if not path.exists():
            market.atomic_save(path,gzip.compress(json.dumps(rows,allow_nan=False).encode(),mtime=0))
        print(venue,s,len(rows),rows[0][0],rows[-1][0],flush=True)
        return dict(symbol=s,venue=venue,source=VENDORS[venue],first=rows[0][0],last=rows[-1][0],
                    count=len(rows),sha256=digest(rows))
    info={}
    errors={}
    with ThreadPoolExecutor(3) as pool:
        jobs={s:pool.submit(one,(venue,s)) for venue,names in ALL.items() for s in names}
        for s,job in jobs.items():
            try:
                info[s]=job.result()
            except Exception as e:
                errors[s]=str(e)[:240]
    if errors:
        write(folder/"errors.json",errors)
        raise ValueError(errors)
    write(folder/"errors.json",{})
    write(folder/"manifest.json",dict(end=end,calendar=cal,assets=info))
    status(end)


def manifest(end=CUTOFF):
    return json.loads((BASE/end/"manifest.json").read_bytes())


def load(s,end=CUTOFF):
    book=manifest(end)
    m=book["assets"][s]
    rows=unpack(BASE/end/(s+".json.gz"))
    if digest(rows)!=m["sha256"] or m["last"]!=end or rows[-1][0]!=end:
        raise ValueError("快照指纹或末日异常")
    check(rows,[d for d in book["calendar"][m["venue"]] if d>=start(s)])
    return [market.DailyBar(d+" 00:00:00",o,c,None,h,l,v,ro,rc) for d,o,c,h,l,v,ro,rc in rows]


def status(end):
    meta=manifest(end)
    for v,names in ALL.items():
        print(v,len(names),sum(len(load(s,end)) for s in names),VENDORS[v],end)
    age=(datetime.now(timezone.utc).date()-date.fromisoformat(end)).days
    print("UTC calendar age:",age,"days", "STALE" if age>4 else "OK")
    if age>4:
        raise SystemExit(2)
