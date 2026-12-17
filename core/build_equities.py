"""Create private daily snapshots. Validate dates against a benchmark, no forward fill."""
import csv
from datetime import datetime
import gzip
import io
import json
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import market

CACHE = market.BASE/"data"/"equities"


def get(url, name):
    path = CACHE / name
    if not path.exists():
        data = subprocess.check_output(["curl","-q","--silent","--fail","--show-error","--proto","=https",
            "--retry","2","--max-time","30","--max-filesize","6000000","-A","Mozilla/5.0",url],timeout=110)
        json.loads(data)
        market.atomic_save(path, data)
    return json.loads(path.read_bytes())


def yahoo(symbol):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"+symbol+
           "?period1=728265600&period2=1796083200&interval=1d&events=div%2Csplits")
    result = get(url, "us"+symbol+".json")["chart"]["result"][0]
    if result["meta"]["symbol"] != symbol or result["meta"]["exchangeTimezoneName"] != "America/New_York":
        raise ValueError("美股标的或时区错误")
    from zoneinfo import ZoneInfo
    local = ZoneInfo("America/New_York")
    quote = result["indicators"]["quote"][0]
    for i, stamp in enumerate(result["timestamp"]):
        date = datetime.fromtimestamp(stamp, local).date().isoformat()
        op,cl,high,low,vol = [quote[k][i] for k in ("open","close","high","low","volume")]
        adj = result["indicators"]["adjclose"][0]["adjclose"][i]
        factor = adj/cl
        yield date, op*factor, cl*factor, high*factor, low*factor, vol, op, cl


def tencent(symbol):
    for year, end in [(2020,2021),(2022,2023),(2024,2025),(2026,2026)]:
        def read(mode):
            last=f"{end}-11-30" if end==2026 else f"{end}-12-31"
            url=("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="
                 f"{symbol},day,{year}-01-01,{last},640,{mode}")
            data=get(url,f"{symbol}-{year}-{mode}.json")["data"][symbol]
            if mode and not data.get("qfqday") and symbol != "sh000001":
                raise ValueError("没有前复权报价 "+symbol)
            return data.get(mode+"day") or data["day"]
        adj, raw = read("qfq"), read("")
        if [r[0] for r in adj] != [r[0] for r in raw]:
            raise ValueError("前复权和原价日期不对应")
        for a,r in zip(adj,raw):
            yield a[0], *a[1:6], r[1], r[2]


def build(key, calendar):
    venue,symbol = key.split("_")
    if venue=="us" and symbol in market.US:
        rows = list(yahoo(symbol))
    elif venue=="cn" and symbol in market.CN:
        rows = list(tencent(("sh" if symbol.startswith(("5","6")) else "sz")+symbol))
    else:
        raise ValueError("不支持的标的")
    if [r[0] for r in rows] != [d for d in calendar if d>=rows[0][0]]:
        raise ValueError("标的与基准交易日不一致 " + key)
    out = io.StringIO()
    writer=csv.writer(out)
    writer.writerow(["session","open","close","high","low","volume","raw_open","raw_close"])
    writer.writerows(rows)
    data=out.getvalue().encode()
    market.parse_daily(data,key)
    path=market.BASE/"snapshots"/(key+".csv.gz")
    market.atomic_save(path,gzip.compress(data,mtime=0))
    market.atomic_save(path.with_suffix(".sha256"),market.sha(data).encode())
    print(key,rows[0][0],rows[-1][0],len(rows),flush=True)
    return dict(start=rows[0][0],end=rows[-1][0],sessions=len(rows),sha256=market.sha(data))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=CACHE)
    CACHE = parser.parse_args().cache
    result = {}
    for venue,symbols,reference in [("us",market.US,yahoo("^GSPC")),("cn",market.CN,tencent("sh000001"))]:
        dates = [r[0] for r in reference]
        if market.sha(",".join(dates).encode()) != market.CALENDARS[venue]:
            raise ValueError("基准交易日历已变化，停止写入")
        with ThreadPoolExecutor(3) as pool:
            keys=[venue+"_"+s for s in symbols]
            tasks={key:pool.submit(build,key,dates) for key in keys}
            for key,task in tasks.items():
                result[key]=task.result()
    market.atomic_save(market.BASE/"snapshots"/"equities.json",json.dumps(result,indent=2).encode())
