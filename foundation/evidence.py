"""Independent close diagnostics and macro data, no substitution between exchanges."""
from concurrent.futures import ThreadPoolExecutor,as_completed
import csv
from datetime import datetime,timedelta,date,timezone
import io
import math

from .ingest import get,jsonget,save,read,HOME,VENUES,feeds,packed,market

VIX="https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
UST=("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
     "daily-treasury-rates.csv/{0}/all?type=daily_treasury_yield_curve&field_tdr_date_value={0}&page&_format=csv")
REFERENCE={"US":"Nasdaq","CN":"新浪行情","SPOT":"OKX UTC"}
LIMIT={"US":.003,"CN":.003,"SPOT":.015}


def iso(s):
    return datetime.strptime(s,"%m/%d/%Y").date().isoformat()


def second(v,s,end):
    if v=="US":
        kind="stocks" if s in ("AAPL","MSFT","NVDA","TSLA") else "etf"
        start=(date.fromisoformat(end)-timedelta(days=55)).isoformat()
        url=(f"https://api.nasdaq.com/api/quote/{s}/historical?assetclass={kind}"
             f"&fromdate={start}&todate={end}&limit=60")
        d=jsonget(url)["data"]
        if d["symbol"]!=s:
            raise ValueError("identity")
        return {iso(x["date"]):float(x["close"].replace("$","").replace(",",""))
                for x in d["tradesTable"]["rows"] if iso(x["date"])<=end}
    if v=="CN":
        key=("sh" if s[0] in "56" else "sz")+s
        url=("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
             f"CN_MarketData.getKLineData?symbol={key}&scale=240&ma=no&datalen=60")
        return {x["day"]:float(x["close"]) for x in jsonget(url) if x["day"]<=end}
    day=(feeds.epoch(end)+86400)*1000
    url=("https://www.okx.com/api/v5/market/history-candles?"
         f"instId={s[:-4]}-USDT&bar=1Dutc&limit=60&after={day}")
    return {datetime.fromtimestamp(int(row[0])/1000,timezone.utc).date().isoformat():float(row[4])
            for row in jsonget(url)["data"] if row[-1]=="1" and int(row[0])<day}


def compare(v,rows,other):
    recent=rows[-20:]
    paired=[(r[0],abs(other[r[0]]/r[-1]-1)) for r in recent if r[0] in other and
            math.isfinite(other[r[0]]) and other[r[0]]>0]
    largest=max((x for d,x in paired),default=None)
    bad=[d for d,x in paired if x>LIMIT[v]]
    code="conflict" if bad else "checked" if len(paired)==20 else "partial"
    return dict(status=code,source=REFERENCE[v],paired=len(paired),max_delta=largest,conflicts=bad)


def macro(name,end):
    raw=get(VIX if name=="vix" else UST.format(name))
    rows=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    result={}
    for row in rows:
        d=iso(row["DATE" if name=="vix" else "Date"])
        if not "2011-01-01"<=d<=end:
            continue
        if name=="vix":
            values=[float(row["CLOSE"])]
        else:
            if row["2 Yr"] in ("","N/A") or row["10 Yr"] in ("","N/A"):
                continue
            values=[float(row["2 Yr"]),float(row["10 Yr"])]
        if not all(math.isfinite(x) for x in values) or d in result:
            raise ValueError("macro quality")
        result[d]=values
    if not result:
        raise ValueError("empty macro")
    return result


def collect(end):
    root=HOME/end/"evidence"
    if (HOME/end/"manifest.json").exists():
        raise ValueError("sealed")
    tasks={v+"."+s:(second,(v,s,end)) for v in VENUES for s in feeds.ALL[v]}
    tasks.update({str(y):(macro,(str(y),end)) for y in ["vix",*range(2011,int(end[:4])+1)]})
    def work(key):
        path=root/(key+".json")
        if not path.exists():
            fn,args=tasks[key]
            data=fn(*args)
            if not data:
                raise ValueError("empty")
            save(path,data)
        return read(path)
    errors={}
    with ThreadPoolExecutor(3) as pool:
        jobs={pool.submit(work,k):k for k in tasks}
        for job in as_completed(jobs):
            k=jobs[job]
            try:
                rows=job.result()
                print(k,len(rows),min(rows),max(rows),flush=True)
            except Exception as exc:
                errors[k]=type(exc).__name__
    print("unavailable",errors,flush=True)
    save(root/"errors.json",errors)
    return errors
