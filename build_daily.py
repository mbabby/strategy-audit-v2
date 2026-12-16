"""Build native Binance daily snapshots, keeping hourly sources untouched."""
import calendar
import market
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime
import gzip
import io
import json
from market import BASE, archive, atomic_save, sha

MONTHS = [f"{y}-{m:02}" for y in range(2017, 2027) for m in range(1, 13)
          if "2017-09" <= f"{y}-{m:02}" <= "2026-11"]


def build(symbol):
    if symbol not in ("BTCUSDT", "ETHUSDT"):
        raise ValueError("无此现货")
    key = symbol + "_spot"
    hashes = {}
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["utc_hour", "open", "close", "funding", "high", "low", "volume"])
    with ThreadPoolExecutor(5) as pool:
        jobs = {m: pool.submit(archive, key, m, "d") for m in MONTHS}
        for month, job in jobs.items():
            rows = job.result()
            year, num = map(int, month.split("-"))
            if len(rows) != calendar.monthrange(year, num)[1]:
                raise ValueError("月档缺日 " + month)
            for day, row in enumerate(rows, 1):
                stamp = int(row[0])
                scale = 1000000 if stamp >= 10**15 else 1000
                if datetime.utcfromtimestamp(stamp/scale) != datetime(year, num, day):
                    raise ValueError("日线日期不匹配 " + month)
                writer.writerow([datetime(year,num,day), row[1], row[4], "", row[2], row[3], row[5]])
            hashes[month] = (BASE/"data"/key/("d"+month+".sha256")).read_text().strip()
    raw = output.getvalue().encode()
    market.parse_daily(raw,symbol+"_daily")
    path = BASE/"snapshots"/(symbol+"_daily.csv.gz")
    atomic_save(path, gzip.compress(raw, mtime=0))
    atomic_save(path.with_suffix(".sha256"), sha(raw).encode())
    atomic_save(path.with_suffix(".months.json"), json.dumps(hashes, indent=2).encode())
    print(symbol, len(hashes), len(raw.splitlines())-1, sha(raw), flush=True)


if __name__ == "__main__":
    for pair in ("BTCUSDT", "ETHUSDT"):
        build(pair)
