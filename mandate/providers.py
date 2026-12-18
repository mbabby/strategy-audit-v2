"""Public, read-only transports for already registered paper portfolios."""
import csv
import io
import json
import math
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
from foundation import ingest,evidence
from portfolio.data import FRED


def get(url):
    return subprocess.check_output(["curl","-qfsSL","--http1.1","--proto","=https",
        "--proto-redir","=https","--max-redirs","3","--connect-timeout","5","--max-time","13",
        "--max-filesize","10000000","-A","Mozilla/5.0",url],timeout=17,stderr=subprocess.DEVNULL)


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    out={}
    for day,value in pairs:
        check(day not in out,"duplicate date")
        out[day]=value
    return out


def yahoo(symbol,start,end,host):
    url=(f"https://{host}.finance.yahoo.com/v8/finance/chart/"+symbol.replace("^","%5E")+
         f"?period1={ingest.feeds.epoch(start)}&period2={ingest.feeds.epoch(end)+86400}&interval=1d&events=div%2Csplits")
    data=json.loads(get(url))["chart"]["result"][0]
    meta=data["meta"]
    check(meta["symbol"]==symbol and meta["exchangeTimezoneName"]=="America/New_York"
          and meta["currency"]=="USD","Yahoo identity")
    q=data["indicators"]["quote"][0]
    rows=[]
    for i,stamp in enumerate(data["timestamp"]):
        day=datetime.fromtimestamp(stamp,ZoneInfo("America/New_York")).date().isoformat()
        if start<=day<=end:
            if symbol=="^GSPC":
                rows.append(day)
            else:
                o,c,h,l,v=[q[k][i] for k in ("open","close","high","low","volume")]
                f=data["indicators"]["adjclose"][0]["adjclose"][i]/c
                rows.append([day,o*f,c*f,h*f,l*f,v,c])
    return rows


def east(symbol,start,end,adjust,market):
    url=(f"https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={market}.{symbol}"
        "&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56"
        f"&klt=101&fqt={adjust}&beg={start.replace('-','')}&end={end.replace('-','')}")
    response=json.loads(get(url))
    d=response["data"]
    check(response["rc"]==0 and d["code"]==symbol and d["market"]==market,"Eastmoney identity")
    bars=[line.split(",") for line in d["klines"]]
    return unique((r[0],list(map(float,r[1:6]))) for r in bars if start<=r[0]<=end)


def east_bars(symbol,start,end):
    market=105 if symbol in ("IEF","TLT") else 107
    raw=east(symbol,start,end,0,market)
    adjusted=east(symbol,start,end,1,market)
    check(set(raw)==set(adjusted),"adjustment gap")
    return [[d,*adjusted[d][:4],raw[d][4],raw[d][1]] for d in sorted(raw)]


def stock_bars(symbol,start,end):
    url=f"https://api.stockanalysis.com/api/symbol/e/{symbol}/history?range=1Y"
    data=json.loads(get(url))
    check(data["status"]==200,"StockAnalysis status")
    rows=[]
    for r in data["data"]:
        if start<=r["t"]<=end:
            f=r["a"]/r["c"]
            rows.append([r["t"],r["o"]*f,r["c"]*f,r["h"]*f,r["l"]*f,r["v"],r["c"]])
    return sorted(rows)


def secondary(name,start,end):
    if name=="Nasdaq":
        url=("https://api.nasdaq.com/api/quote/SPY/historical?assetclass=etf"
             f"&fromdate={start}&todate={end}&limit=60")
        d=json.loads(get(url))["data"]
        check(d["symbol"]=="SPY","Nasdaq identity")
        pairs=((evidence.iso(r["date"]),float(r["close"].replace("$","").replace(",","")))
               for r in d["tradesTable"]["rows"])
    elif name=="Tencent":
        url=f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=usSPY.AM,day,{start},{end},60,"
        d=json.loads(get(url))
        check(d["code"]==0,"Tencent status")
        pairs=((r[0],float(r[2])) for r in d["data"]["usSPY.AM"]["day"])
    elif name=="Eastmoney":
        pairs=((day,r[1]) for day,r in east("SPY",start,end,0,107).items())
    elif name=="Sina":
        url="https://stock.finance.sina.com.cn/usstock/api/json.php/US_MinKService.getDailyK?symbol=SPY&type=day&num=60"
        pairs=((r["d"],float(r["c"])) for r in json.loads(get(url)))
    else:
        raise ValueError("unknown SPY source")
    return unique((d,v) for d,v in pairs if start<=d<=end and math.isfinite(v) and v>0)


def rates(name,start,end):
    if name=="FRED":
        data=get(FRED+"&cosd="+start+"&coed="+end).decode("utf-8-sig")
        pairs=((r["observation_date"],float(r["DFF"])/100)
               for r in csv.DictReader(io.StringIO(data)) if r["DFF"] not in ("","."))
    elif name=="NYFed":
        url=f"https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate={start}&endDate={end}"
        pairs=((r["effectiveDate"],r["percentRate"]/100) for r in json.loads(get(url))["refRates"]
               if r["type"]=="EFFR")
    else:
        raise ValueError("unknown cash source")
    return unique((d,v) for d,v in pairs if start<=d<=end and -.05<=v<.3)
