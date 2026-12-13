"""Build immutable hourly snapshots from Binance Public Data archives."""
import csv
import gzip
import hashlib
import io
import math
import os
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from extract import fetch

BASE = Path(__file__).resolve().parent
ROOT = "https://data.binance.vision/data/"
START = datetime(2020, 7, 1)
END = datetime(2026, 12, 1)
HOURS = (END - START).days * 24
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


def atomic_save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        fp.write(data)
    os.replace(fp.name, path)


def archive(key, month, kind):
    symbol = key.split("_")[0]
    segment = "spot" if key.endswith("_spot") else "futures/um"
    stem = (f"klines/{symbol}/1h/{symbol}-1h-" if kind == "k"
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


def parse(raw, spot=False):
    bars = []
    for i, row in enumerate(csv.DictReader(io.StringIO(raw.decode()))):
        rate = float(row["funding"]) if row["funding"] else None
        bar = Bar(row["utc_hour"], float(row["open"]), float(row["close"]), rate)
        if spot:
            if bars and bar.time <= bars[-1].time:
                raise ValueError("现货时间重复或乱序")
        elif bar.time != str(START + timedelta(hours=i)):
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
    if (not spot and len(bars) != HOURS) or not bars or bars[0].time != str(START) or bars[-1].time != str(END-timedelta(hours=1)):
        raise ValueError("数据区间不完整")
    return bars


def load(symbol):
    path = BASE / "snapshots" / (symbol + ".csv.gz")
    raw = gzip.decompress(path.read_bytes())
    if sha(raw) != path.with_suffix(".sha256").read_text().strip():
        raise ValueError("快照哈希不符")
    return parse(raw, symbol.endswith("_spot")), sha(raw)


if __name__ == "__main__":
    import sys
    for key in sys.argv[1:]:
        build(key)
