"""Batch archives. Only public HTTPS inputs, no credentials or trading APIs."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import subprocess
import sys
import time

from foundation.ingest import market, save, read

DATA = market.BASE / "data/evolution"
RUN = market.BASE / "runs/evolution"
SEC = ("https://huggingface.co/datasets/syncster-data/economic-data/resolve/"
       "10990903244941e14a354db9882057f32968a2a7/sec/")
PRICE = "https://github.com/Johnbrick123/sp500-data/releases/download/data/prices.parquet"
TABLES = {"sub": "financial_statements/sub", "num": "financial_statements/num",
          "codes": "insider_transactions/submission"}


def connect():
    sys.path.insert(0, str(DATA.parent/"pydeps"))
    import duckdb
    return duckdb.connect(config={"threads": 3, "memory_limit": "1200MB"})


def urls():
    return {"prices.parquet": PRICE, **{
        f"{table}/{year}q{q}.parquet": f"{SEC}{path}/{year}q{q}.parquet"
        for table, path in TABLES.items() for year in range(2013, 2026) for q in range(1,5)}}


def checksum(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(key, url):
    path = DATA/key
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        time.sleep(.35)
        subprocess.run(["curl","-qfsSL","--proto","=https","--proto-redir","=https",
            "--max-time","360","--max-filesize",str(750000000 if url==PRICE else 96000000),
            "--retry","2","--retry-all-errors","-o",str(tmp),url], check=True, timeout=1150)
        with tmp.open("rb") as f:
            if f.read(4) != b"PAR1" or f.seek(-4, 2) < 4 or f.read() != b"PAR1":
                raise ValueError("invalid parquet " + key)
        tmp.replace(path)
    return checksum(path)


def download():
    manifest = DATA/"downloads.json"
    if manifest.exists():
        return verify()
    keys = urls()
    hashes, errors = {}, []
    with ThreadPoolExecutor(4) as pool:
        jobs = {pool.submit(fetch,k,url): k for k,url in keys.items()}
        for i, job in enumerate(as_completed(jobs), 1):
            try:
                hashes[jobs[job]] = job.result()
            except Exception as exc:
                errors.append(jobs[job])
                print(jobs[job], type(exc).__name__, flush=True)
            if i % 20 == 0:
                print(i, len(keys), "failed", len(errors), flush=True)
    if errors:
        raise ValueError("incomplete archive, retry build: "+str(errors))
    save(manifest, hashes)
    return hashes


def verify():
    hashes = read(DATA/"downloads.json")
    if set(hashes) != set(urls()):
        raise ValueError("unexpected archive partitions")
    for k, expected in hashes.items():
        if checksum(DATA/k) != expected:
            raise ValueError("changed partition " + k)
    return hashes


def archive(online=False):
    key = "intervals.parquet"
    if online:
        fetch(key, PRICE.replace("prices.parquet","membership_intervals.parquet"))
    return {**(download() if online else verify()), key: checksum(DATA/key)}
