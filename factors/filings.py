"""Pinned XBRL mirror. Keep each observation with its own accession and filing date."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import math
import re
import sys

from .data import DATA, get, market, read, save

REV = "59d8ab06016f4eb5f2984860bccbc168711dd10d"
SOURCE = "tchoai/sec-financials"
DIR = DATA / "filings"
ARCHIVE = DATA / "reports.json"


def download():
    index = DIR / "index.json"
    if not index.exists():
        market.atomic_save(index, get("https://huggingface.co/api/datasets/" + SOURCE + "/revision/" + REV))
    listing = read(index)
    if listing["sha"] != REV:
        raise ValueError("unexpected mirror version")
    paths = {}
    for entry in listing["siblings"]:
        name = entry["rfilename"]
        m = re.fullmatch(r"data/facts/year=(\d{4})/month=(\d{2})/part-\d+\.parquet", name)
        if m and "2013" <= m[1] <= "2025":
            key = m[1] + "-" + m[2]
            if key in paths:
                raise ValueError("unexpected partition")
            paths[key] = name
    if set(paths) != {f"{y}-{m:02}" for y in range(2013, 2026) for m in range(1, 13)}:
        raise ValueError("missing partitions")
    paths["issuers"] = "data/companies/part-000.parquet"

    def fetch(key):
        dest = DIR / (key + ".parquet")
        if not dest.exists():
            raw = get("https://huggingface.co/datasets/" + SOURCE + "/resolve/" + REV + "/" + paths[key])
            if not raw.startswith(b"PAR1") or not raw.endswith(b"PAR1"):
                raise ValueError("invalid parquet")
            market.atomic_save(dest, raw)
        return market.sha(dest.read_bytes())

    with ThreadPoolExecutor(4) as pool:
        jobs = {k: pool.submit(fetch, k) for k in paths}
    hashes = {k: j.result() for k, j in jobs.items()}
    return hashes


def available(records, signal):
    """Records ordered by reporting period then filed date. No same-day signals."""
    for rec in reversed(records):
        if rec["filed"] < signal:
            if (date.fromisoformat(signal) - date.fromisoformat(rec["end"])).days > 190:
                return None
            return rec
    return None


def build_reports():
    if ARCHIVE.exists():
        return read(ARCHIVE)
    hashes = download()
    sys.path.insert(0, str(DATA.parent / "pydeps"))
    import duckdb
    db = duckdb.connect(config={"threads": 2})
    try:
        db.read_parquet(str(DIR / "issuers.parquet")).create_view("issuers")
        db.read_parquet(str(DIR / "20*.parquet")).create_view("facts")
        rows = db.execute("""
            SELECT ticker, f.cik, accession_number, period_end, filed_at,
                   MAX(value) FILTER (WHERE concept='us-gaap:Assets'),
                   MAX(value) FILTER (WHERE concept='us-gaap:StockholdersEquity'),
                   MAX(value) FILTER (WHERE concept='us-gaap:CashAndCashEquivalentsAtCarryingValue')
              FROM facts f JOIN issuers i ON f.cik=i.cik
             WHERE form IN ('10-Q','10-K') AND unit='USD' AND dimensions_json='{}'
               AND concept IN ('us-gaap:Assets','us-gaap:StockholdersEquity',
                               'us-gaap:CashAndCashEquivalentsAtCarryingValue')
               AND filed_at-period_end BETWEEN 1 AND 120
             GROUP BY 1,2,3,4,5
             HAVING count(distinct concept)=3 AND count(*)=3
             ORDER BY ticker, period_end, filed_at, accession_number
        """).fetchall()
        issuers = db.execute("SELECT count(distinct cik) FROM issuers").fetchone()[0]
    finally:
        db.close()
    archive = {}
    for s, cik, acc, end, filed, assets, equity, cash in rows:
        if assets <= 0 or cash < 0 or cash > assets:
            continue
        ratios = dict(equity=float(equity / assets), cash=float(cash / assets))
        if not all(math.isfinite(v) for v in ratios.values()):
            raise ValueError("non-finite ratio")
        archive.setdefault(s, []).append(dict(cik=cik, accession=acc, end=end.isoformat(),
                                                filed=filed.isoformat(), ratios=ratios))
    if len(archive) < 30:
        raise ValueError("insufficient reports")
    obj = dict(source=SOURCE, revision=REV, partitions=hashes, issuers=issuers, records=archive)
    save(ARCHIVE, obj)
    return obj
