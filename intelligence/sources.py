"""Local immutable inputs, anchored to the same SEC mirror revision as V17."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from recovery.disclosure_data import HOME, DATES, TABLES, fetch
from evolution.sources import checksum
from factors.study import seal
from foundation.ingest import market,read

PERIODS=[f"{y}q{q}" for y in range(2013,2024) for q in range(1,5) if (y,q)!=(2013,1)]
PERIODS+=["01jan2024-29feb2024",*DATES]
ROOT=market.BASE/"data/intelligence"
RUN=market.BASE/"runs/intelligence"


def archive(online=False):
    files=[t+"/"+d+".parquet" for d in PERIODS for t in TABLES]
    if online and not all((HOME/k).exists() for k in files):
        from .mirror import run
        run()
        errors=[]
        with ThreadPoolExecutor(5) as pool:
            jobs={pool.submit(fetch,k):k for k in files}
            for task in as_completed(jobs):
                if task.exception():
                    errors.append(jobs[task])
                    print("failed",jobs[task],flush=True)
        if errors:
            raise ValueError(errors)
    sums={k:checksum(HOME/k) for k in files}
    expected=read(Path(__file__).resolve().parents[1]/"docs/v18-holdings-sha256.json")
    if expected!={d+".parquet":sums["infotable/"+d+".parquet"] for d in PERIODS}:
        raise ValueError("13F mirror file mismatch")
    return seal(ROOT/"holdings.json",sums,not online)
