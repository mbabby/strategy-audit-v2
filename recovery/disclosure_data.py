"""Pinned mirror of SEC flattened tables. Raw partitions stay local."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
from foundation.ingest import market
from evolution.sources import checksum
from factors.study import seal

HOME=market.BASE/"data/rolemodels"
REV="10990903244941e14a354db9882057f32968a2a7"
URL=f"https://huggingface.co/datasets/syncster-data/economic-data/resolve/{REV}/sec/form13f/"
DATES=["01mar2024-31may2024","01jun2024-31aug2024","01sep2024-30nov2024",
       "01dec2024-28feb2025","01mar2025-31may2025","01jun2025-31aug2025","01sep2025-30nov2025",
       "01dec2025-28feb2026","01mar2026-31may2026","01jun2026-31aug2026"]
TABLES=("submission","coverpage","summarypage","infotable")


def fetch(key):
    path=HOME/key
    if not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix(".part")
        subprocess.run(["curl","-qfsSL","--proto","=https","--proto-redir","=https","--max-time","300",
            "--retry","2","--retry-all-errors","--max-filesize","200000000","-o",str(tmp),URL+key],check=True)
        with tmp.open("rb") as f:
            if f.read(4)!=b"PAR1" or f.seek(-4,2)<4 or f.read()!=b"PAR1":
                raise ValueError("invalid parquet")
        tmp.replace(path)
    print(key,path.stat().st_size,flush=True)
    return checksum(path)


def manifest(online=False):
    keys=[t+"/"+d+".parquet" for d in reversed(DATES) for t in TABLES]
    if online:
        with ThreadPoolExecutor(3) as pool:
            sums=dict(zip(keys,pool.map(fetch,keys)))
    else:
        sums={k:checksum(HOME/k) for k in keys}
    return seal(HOME/"manifest.json",sums,not online)
