"""Build immutable hourly snapshots from Binance Public Data archives."""
import csv
import gzip
import hashlib
import io
import math
import os
import re
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple


BASE = Path(__file__).resolve().parent
ROOT = "https://data.binance.vision/data/"
START = datetime(2020, 7, 1)
END = datetime(2026, 12, 1)
HOURS = (END - START).days * 24
US = ("SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA")
CN = ("600519", "600036", "601318", "000001", "000858", "000333", "510300")
CRYPTO = ("BTCUSDT", "ETHUSDT")
# Ordered trading dates cross-checked against the benchmark sessions, through 2026-11-30.
CALENDARS = {
    "cn": "b7152df2fa115ab213d2d8fa21d46fa186645178f5c7e52c8d00cb53fdcb7249",
    "us": "9d897b9fa96762e634d2008bb64def6fd07981ac6d8fb91fa8c56fc0268c11eb",
    "TSLA": "ffa23c23f525ff4444517292c74ca15fabe1dc0382a5b50bf7aafb630e2e3c75",
    "NVDA": "def8e672939224662f30c174d133fa2c541cfcc0335f8af0d96961bd55a33793",
    "QQQ": "348ff44c035648f3328558be916ed7b17c0bccf5b46224ae248cdf8bfa835459",
}
MONTHS = [f"{y}-{m:02}" for y in range(2020, 2027) for m in range(1, 13)
          if START <= datetime(y, m, 1) < END]


class Bar(NamedTuple):
    time: str
    open: float
    close: float
    rate: float = None
    high: float = None
    low: float = None
    volume: float = None


def sha(data):
    return hashlib.sha256(data).hexdigest()


class DailyBar(NamedTuple):
    time: str
    open: float
    close: float
    rate: None
    high: float
    low: float
    volume: float
    raw_open: float
    raw_close: float


def dataset(rule):
    symbol, venue = rule["symbol"], rule["market"]
    if venue in ("cn", "us"):
        return venue + "_" + symbol
    if venue == "spot":
        return symbol + ("_daily" if rule["interval"] == "1d" else "_spot")
    if venue=="perp" and rule.get("start","") and rule["start"] < "2020-07-01":
        return symbol+"_extended"
    return symbol


def capital(rule):
    """Do not guess account size when modeling A-share round lots."""
    text = " ".join(rule["proof"]["costs"]).replace(",", "")
    amounts = re.findall(r"(?:初始资金|初始本金|初始资本|本金|initial capital|starting cash)\s*[:：=]?\s*(?:人民币|¥|￥|CNY)?\s*(\d+(?:\.\d+)?)\s*(万?)", text, re.I)
    values = {float(v)*(10000 if unit else 1) for v,unit in amounts}
    if len(values)!=1 or not 0 < next(iter(values)) <= 1e12:
        raise ValueError("A 股需原文明确人民币初始资金，用于核算整手")
    return values.pop()


def parse_daily(raw, key):
    venue, symbol = key.split("_")
    crypto = venue in CRYPTO and symbol == "daily"
    if not (crypto or venue == "cn" and symbol in CN or venue == "us" and symbol in US):
        raise ValueError("不支持的日线市场")
    bars = []
    for row in csv.DictReader(io.StringIO(raw.decode())):
        stamp = row["utc_hour"] if crypto else row["session"] + " 00:00:00"
        dt = datetime.fromisoformat(stamp)
        if str(dt) != stamp or stamp[10:] != " 00:00:00" or (bars and bars[-1].time >= stamp):
            raise ValueError("日线时间重复或未对齐")
        if crypto and dt != datetime(2017,9,1)+timedelta(days=len(bars)):
            raise ValueError("原生日线不连续")
        op, cl, high, low, vol = [float(row[k]) for k in ("open","close","high","low","volume")]
        ro, rc = (op,cl) if crypto else (float(row["raw_open"]),float(row["raw_close"]))
        if not (all(math.isfinite(x) and x>0 for x in (op,cl,high,low,vol,ro,rc))
                and low<=min(op,cl)<=max(op,cl)<=high):
            raise ValueError("日线价格或成交量异常 " + stamp)
        bars.append(DailyBar(stamp,op,cl,None,high,low,vol,ro,rc))
    if not bars or bars[-1].time[:10] != "2026-11-30":
        raise ValueError("日线末日缺失")
    if not crypto:
        dates = ",".join(b.time[:10] for b in bars)
        if sha(dates.encode()) != CALENDARS.get(symbol, CALENDARS[venue]):
            raise ValueError("交易日历缺日或与基准不符")
    return bars


def atomic_save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        fp.write(data)
    os.replace(fp.name, path)


def archive(key, month, kind):
    from extract import fetch
    symbol = key.split("_")[0]
    segment = "spot" if key.endswith("_spot") else "futures/um"
    interval = "1d" if kind == "d" else "1h"
    stem = (f"klines/{symbol}/{interval}/{symbol}-{interval}-" if kind in ("k","d")
            else f"fundingRate/{symbol}/{symbol}-fundingRate-")
    url = ROOT + segment + "/monthly/" + stem + month + ".zip"
    path = BASE / "data" / key / (kind + month + ".zip")
    checksum = path.with_suffix(".sha256")
    if path.exists() and checksum.exists() and sha(path.read_bytes()) == checksum.read_text():
        data = path.read_bytes()
    else:
        data = path.read_bytes() if path.exists() and not checksum.exists() else fetch(url)
        if sha(data) != fetch(url + ".CHECKSUM").decode().split()[0]:
            raise ValueError(f"{month} {kind} 校验失败")
        atomic_save(path, data)
        atomic_save(checksum, sha(data).encode())
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member, = z.infolist()
        if member.file_size > 2000000:
            raise ValueError("月档过大")
        rows = list(csv.reader(z.read(member).decode().splitlines()))
    if rows[0][0] in ("open_time", "calc_time"):
        rows = rows[1:]
    return rows


def build(symbol):
    spot = symbol.endswith("_spot")
    if symbol not in ("BTCUSDT", "ETHUSDT", "BTCUSDT_spot", "ETHUSDT_spot"):
        raise ValueError("未知市场")
    def month_data(month):
        return archive(symbol, month, "k"), [] if spot else archive(symbol, month, "f")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["utc_hour", "open", "close", "funding", "high", "low", "volume"])
    with ThreadPoolExecutor(4) as pool:
        for prices, rates in pool.map(month_data, MONTHS):
            by_hour = {}
            for ts, interval, rate in rates:
                hour, rem = divmod(int(ts), 3600000)
                if hour in by_hour or rem > 60000 or int(interval) != 8:
                    raise ValueError("重复或意外的资金费率结算")
                by_hour[hour] = rate
            for row in prices:
                ts = int(row[0])
                hour, rem = divmod(ts, 3600000000 if ts >= 10**15 else 3600000)
                if rem:
                    raise ValueError("开盘时间偏移")
                writer.writerow([datetime.utcfromtimestamp(hour*3600), row[1], row[4], by_hour.pop(hour, ""), row[2], row[3], row[5]])
            if by_hour:
                raise ValueError("缺失结算对应的行情")
    raw = output.getvalue().encode()
    parse(raw, spot)
    target = BASE / "snapshots" / (symbol + ".csv.gz")
    atomic_save(target, gzip.compress(raw, mtime=0))
    atomic_save(target.with_suffix(".sha256"), sha(raw).encode())
    print(symbol, sha(raw))


def parse(raw, spot=False, extended=False):
    start = datetime(2020,1,1) if extended else START
    bars = []
    for i, row in enumerate(csv.DictReader(io.StringIO(raw.decode()))):
        rate = float(row["funding"]) if row["funding"] else None
        bar = Bar(row["utc_hour"], float(row["open"]), float(row["close"]), rate)
        if spot:
            if bars and bar.time <= bars[-1].time:
                raise ValueError("现货时间重复或乱序")
        elif bar.time != str(start + timedelta(hours=i)):
            raise ValueError(f"行情缺口或重复 {bar.time}")
        if (rate is not None) != (not spot and i % 8 == 0) or (rate is not None and not -1 < rate < 1):
            raise ValueError(f"结算数据异常 {bar.time}")
        if not all(math.isfinite(p) and p > 0 for p in (bar.open, bar.close)):
            raise ValueError(f"价格异常 {bar.time}")
        high, low, volume = (float(row[k]) for k in ("high", "low", "volume"))
        if not (0 < low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= high
                and math.isfinite(high) and math.isfinite(volume) and volume >= 0):
            raise ValueError("高低价或成交量异常")
        bars.append(bar._replace(high=high, low=low, volume=volume))
    if (not spot and len(bars) != (END-start).days*24) or not bars or bars[0].time != str(start) or bars[-1].time != str(END-timedelta(hours=1)):
        raise ValueError("数据区间不完整")
    return bars


def load(symbol):
    if symbol not in (*CRYPTO, *(x+"_extended" for x in CRYPTO), *(x+"_spot" for x in CRYPTO), *(x+"_daily" for x in CRYPTO),
                       *("us_"+x for x in US), *("cn_"+x for x in CN)):
        raise ValueError("未知数据集")
    path = BASE / "snapshots" / (symbol + ".csv.gz")
    raw = gzip.decompress(path.read_bytes())
    if sha(raw) != path.with_suffix(".sha256").read_text().strip():
        raise ValueError("快照哈希不符")
    if symbol.endswith("_daily") or symbol.startswith(("us_", "cn_")):
        return parse_daily(raw,symbol), sha(raw)
    return parse(raw, symbol.endswith("_spot"), symbol.endswith("_extended")), sha(raw)


if __name__ == "__main__":
    import sys
    for key in sys.argv[1:]:
        build(key)
