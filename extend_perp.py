"""Prepend validated Jan–Jun 2020 to the versioned July 2020 futures snapshots."""
import csv
from datetime import datetime
import gzip
import io
import json
import market


def build(symbol):
    if symbol not in market.CRYPTO:
        raise ValueError("未知合约")
    bars, digest = market.load(symbol)
    path = market.BASE/"snapshots"/(symbol+"_extended.csv.gz")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["utc_hour","open","close","funding","high","low","volume"])
    hashes = {"legacy": digest}
    for month in (f"2020-{i:02}" for i in range(1,7)):
        prices, rates = [market.archive(symbol,month,k) for k in ("k","f")]
        for k in ("k","f"):
            hashes[k+month] = (market.BASE/"data"/symbol/(k+month+".sha256")).read_text().strip()
        funding = {}
        for stamp, interval, rate in rates:
            hour, rem = divmod(int(stamp),3600000)
            if hour in funding or rem > 60000 or int(interval)!=8:
                raise ValueError("结算时间异常")
            funding[hour] = rate
        for row in prices:
            hour, rem = divmod(int(row[0]),3600000)
            if rem:
                raise ValueError("开盘时间偏移")
            writer.writerow([datetime.utcfromtimestamp(hour*3600),row[1],row[4],
                             funding.pop(hour,""),row[2],row[3],row[5]])
        if funding:
            raise ValueError("未找到结算对应价格")
    writer.writerows(bars)
    data = out.getvalue().encode()
    restored = market.parse(data,extended=True)
    if restored[-len(bars):]!=bars:
        raise ValueError("原区间发生变化")
    market.atomic_save(path,gzip.compress(data,mtime=0))
    market.atomic_save(path.with_suffix(".sha256"),market.sha(data).encode())
    market.atomic_save(path.with_suffix(".months.json"),json.dumps(hashes,indent=2).encode())
    print(symbol, len(restored), market.sha(data))


if __name__=="__main__":
    for pair in market.CRYPTO:
        build(pair)
