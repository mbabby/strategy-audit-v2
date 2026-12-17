"""Daily observations and point-in-time universe snapshots. Never import credentials."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import date,datetime,timedelta,timezone
import gzip
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

import market
from v10 import feeds

HOME=market.BASE/"data"/"foundation"
RUN=market.BASE/"runs"/"foundation"
FIRST="2011-01-01"
HISTORY="2026-12-16"
SOURCE={"US":"Yahoo Finance","CN":"Yahoo Finance","SPOT":"Binance"}
SP="https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
CSI="https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/cons/000905cons.xls"
BAPI="https://data-api.binance.vision/api/v3/"
VENUES=("US","CN","SPOT")


def get(url):
    time.sleep(.4)
    return subprocess.check_output(["curl","-qfsSL","--proto","=https","--proto-redir","=https",
        "--max-redirs","3","--max-time","30","--max-filesize","10000000","--retry","1",
        "-A","Mozilla/5.0",url],timeout=75,stderr=subprocess.DEVNULL)


def jsonget(url):
    return json.loads(get(url))


def read(path):
    return json.loads(path.read_bytes())


def packed(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":")).encode()


def save(path,obj):
    market.atomic_save(path,packed(obj))


def universe(root):
    path=root/"universe.json"
    if path.exists():
        return read(path)
    sys.path.insert(0,str(market.BASE/"data"/"pydeps"))
    import xlrd
    sp=get(SP)
    us=[r["Symbol"].replace(".","-") for r in csv.DictReader(io.StringIO(sp.decode("utf-8-sig")))]
    data=get(CSI)
    sheet=xlrd.open_workbook(file_contents=data).sheet_by_index(0)
    header=sheet.row_values(0)
    idx=next(i for i,x in enumerate(header) if "成分券代码" in str(x) or "成份券代码" in str(x))
    cn=[str(sheet.cell_value(i,idx)).split(".")[0].zfill(6) for i in range(1,sheet.nrows)]
    if not (490<=len(set(us))<=530 and len(set(cn))==500):
        raise ValueError("成分表数量异常")
    volumes=jsonget(BAPI+"ticker/24hr")
    valid={i["symbol"] for i in volumes if float(i["quoteVolume"])>0
           and re.fullmatch("[A-Z0-9]{2,16}USDT",i["symbol"])
           and i["symbol"][:-4] not in "USDC FDUSD TUSD DAI EUR GBP TRY USD1 USDP USDE EURI BRL BUSD U ZUSD XUSD USDS USDD".split()}
    coins=[i["symbol"] for i in sorted(volumes,key=lambda x:-float(x["quoteVolume"])) if i["symbol"] in valid]
    symbols={"US":sorted(set(us+feeds.ALL["US"])),"CN":sorted(set(cn+feeds.ALL["CN"])),
             "SPOT":list(dict.fromkeys(feeds.ALL["SPOT"]+coins))[:60]}
    if not all(re.fullmatch(r"[A-Z0-9-]{1,24}",s) for v in VENUES for s in symbols[v]):
        raise ValueError("标的代码异常")
    result=dict(symbols=symbols,sp=market.sha(sp),csi=market.sha(data),csi_date=str(sheet.cell_value(1,0)),
                selected=datetime.now(timezone.utc).isoformat(),volume=market.sha(packed(volumes)))
    save(path,result)
    return result


def yahoo(s,v,end,start=FIRST,calendar=False):
    code=s
    if v=="CN":
        code="000001.SS" if calendar else s+(".SS" if s[0] in "56" else ".SZ")
    url=("https://query1.finance.yahoo.com/v8/finance/chart/"+code.replace("^","%5E")+
         f"?period1={feeds.epoch(start)}&period2={feeds.epoch(end)+86400}&interval=1d&events=div%2Csplits")
    r=jsonget(url)["chart"]["result"][0]
    zone="America/New_York" if v=="US" else "Asia/Shanghai"
    if r["meta"]["symbol"]!=code or r["meta"]["exchangeTimezoneName"]!=zone:
        raise ValueError("identity")
    q=r["indicators"]["quote"][0]
    rows=[]
    for i,t in enumerate(r["timestamp"]):
        d=datetime.fromtimestamp(t,ZoneInfo(zone)).date().isoformat()
        if not start<=d<=end:
            continue
        if calendar:
            rows.append(d)
            continue
        values=[q[k][i] for k in ("open","close","high","low","volume")]
        adj=r["indicators"]["adjclose"][0]["adjclose"][i]
        if None in values or adj is None or not all(x>0 for x in values) or adj<=0:
            continue
        o,c,h,l,vol=values
        f=adj/c
        if not l<=min(o,c)<=max(o,c)<=h:
            continue
        rows.append([d,o*f,c*f,h*f,l*f,vol,c])
    return rows


def spot(s,end,start="2017-08-01"):
    rows=[]
    t=feeds.epoch(start)*1000
    stop=(feeds.epoch(end)+86400)*1000
    while t<stop:
        packet=jsonget(BAPI+f"klines?symbol={s}&interval=1d&limit=1000&startTime={t}&endTime={stop-1}")
        if not packet:
            break
        for row in packet:
            if row[0]<t or row[0]>=stop or row[0]%86400000:
                raise ValueError("utc")
            t=row[0]+86400000
            if row[6]!=t-1:
                continue
            d=datetime.fromtimestamp(row[0]/1000,timezone.utc).date().isoformat()
            o,h,l,c,v=map(float,row[1:6])
            if v>0:
                rows.append([d,o,c,h,l,v,c])
    return rows


def validate(rows,end):
    if not rows:
        raise ValueError("empty")
    last=""
    for d,o,c,h,l,vol,raw in rows:
        if not (last<d<=end and date.fromisoformat(d).isoformat()==d and
                all(math.isfinite(x) and x>0 for x in (o,c,h,l,vol,raw)) and l<=min(o,c)<=max(o,c)<=h):
            raise ValueError("invalid bar")
        last=d


def fetch_one(root,v,s,end):
    path=root/v/(s+".gz")
    if path.exists():
        rows=json.loads(gzip.decompress(path.read_bytes()))
    else:
        rows=spot(s,end) if v=="SPOT" else yahoo(s,v,end)
    validate(rows,end)
    raw=packed(rows)
    if not path.exists():
        market.atomic_save(path,gzip.compress(raw,compresslevel=2,mtime=0))
    return dict(sha=market.sha(raw),n=len(rows),first=rows[0][0],last=rows[-1][0])


def capture(end):
    if end<HISTORY or date.fromisoformat(end)>=datetime.now(timezone.utc).date():
        raise ValueError("截止日须从 2026-12-16 起且 UTC 日已结束")
    root=HOME/end
    if (root/"manifest.json").exists():
        raise ValueError("快照已封存")
    u=universe(root)
    print("universe",[(v,len(u["symbols"][v])) for v in VENUES],u["csi_date"],flush=True)
    from itertools import zip_longest
    batches=zip_longest(*(u["symbols"][v] for v in VENUES))
    jobs=[(v,s) for row in batches for v,s in zip(VENUES,row) if s]
    result={}
    errors={}
    with ThreadPoolExecutor(8) as pool:
        tasks={pool.submit(fetch_one,root,v,s,end):v+"."+s for v,s in jobs}
        for n,job in enumerate(as_completed(tasks),1):
            key=tasks[job]
            try:
                result[key]=job.result()
            except Exception as exc:
                errors[key]=type(exc).__name__+(" "+str(exc)[:60] if isinstance(exc,ValueError) else "")
            if n%50==0 or n==len(tasks):
                print(n,len(result),"accepted",len(errors),"unavailable",flush=True)
                save(root/"capture.json",dict(files=result,errors=errors))
            if n==50 and len(errors)>=40:
                for t in tasks:
                    t.cancel()
                raise RuntimeError("批量不可用，暂停该轮下载")
    return result,errors
