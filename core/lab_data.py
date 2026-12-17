"""Freeze an out-of-universe ETF panel separately from the discovery data."""
import csv
import gzip
import io
import json
import math
from pathlib import Path

import market
from build_equities import yahoo

DEV=("SPY","QQQ","510300","BTCUSDT","ETHUSDT")
BLIND=("IWM","EFA","GLD")
BASE=market.BASE/"data"/"lab"
START="2020-01-01"
END="2026-11-30"


def venue(symbol):
    return "cn" if symbol in market.CN else "spot" if symbol in market.CRYPTO else "us"


def validate(rows,dates):
    if not rows or [r[0] for r in rows]!=dates:
        raise ValueError("ETF 与参考交易日不一致")
    result=[]
    for day,*values in rows:
        op,cl,hi,lo,vol,orig,last=map(float,values)
        if not (all(math.isfinite(x) and x>0 for x in (op,cl,hi,lo,vol,orig,last))
                and lo<=min(op,cl)<=max(op,cl)<=hi):
            raise ValueError("ETF 日线异常")
        result.append(market.DailyBar(day+" 00:00:00",op,cl,None,hi,lo,vol,orig,last))
    return result


def reference():
    bars,_=market.load("us_SPY")
    return [b.time[:10] for b in bars if START<=b.time[:10]<=END]


def build():
    dates=reference()
    checks={}
    for s in BLIND:
        rows=[r for r in yahoo(s) if START<=r[0]<=END]
        validate(rows,dates)
        buf=io.StringIO()
        csv.writer(buf).writerows(rows)
        raw=buf.getvalue().encode()
        market.atomic_save(BASE/(s+".gz"),gzip.compress(raw,mtime=0))
        checks[s]=market.sha(raw)
        print(s,len(rows),checks[s],flush=True)
    market.atomic_save(BASE/"panel.json",json.dumps(checks,sort_keys=True).encode())


def load(symbol):
    if symbol in DEV:
        return market.load(market.dataset(dict(symbol=symbol,market=venue(symbol),interval="1d")))
    if symbol not in BLIND:
        raise ValueError("未登记的市场")
    raw=gzip.decompress((BASE/(symbol+".gz")).read_bytes())
    digest=market.sha(raw)
    if json.loads((BASE/"panel.json").read_text())[symbol]!=digest:
        raise ValueError("验证数据哈希异常")
    return validate(list(csv.reader(io.StringIO(raw.decode()))),reference()),digest


if __name__=="__main__":
    build()
