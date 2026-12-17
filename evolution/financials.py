"""Historical issuer links from dated Form 3/4/5 filings, never today's ticker list."""
from collections import defaultdict
from datetime import date, timedelta
import math
import re

from .sources import DATA

# Alternative historical tickers for the same price label, based on the archive's
# bridge_membership.py. A match still needs contemporaneous, unambiguous filings.
ALIASES = {
    "COR":"ABC", "BFH":"ADS", "HWM":"ARNC AA", "ELV":"ANTM", "TFC":"BBT",
    "BKR":"BHGE BHI", "BNY":"BK", "BALL":"BLL", "SKYD":"CBS VIAC PARA PSKY",
    "DAY":"CDAY", "WBD":"DISCA", "GAP":"GPS", "DINO":"HFC", "CTRA":"COG",
    "LUMN":"CTL", "META":"FB", "CPAY":"FLT", "FBIN":"FBHS", "DOC":"HCP PEAK",
    "LHX":"HRS", "J":"JEC", "BBWI":"LB", "MRSH":"MMC", "VTRS":"MYL", "RVTY":"PKI",
    "LIN":"PX", "EG":"RE", "GEN":"SYMC NLOK", "GL":"TMK", "RTX":"UTX", "WTW":"WLTW",
    "DD":"DWDP", "CPRI":"KORS", "VMRK":"EQR"
}


def symbols(label):
    root = re.sub(r"-\d{6}$", "", label)
    return [root, *ALIASES.get(root, "").split()]


def links(db):
    db.read_parquet(str(DATA/"codes/*.parquet")).create_view("insiders")
    rows = db.execute("""
      SELECT DISTINCT upper(replace(trim(ISSUERTRADINGSYMBOL),'.','-')) AS symbol,
             try_cast(ISSUERCIK AS BIGINT) AS id,
             coalesce(try_strptime(FILING_DATE,'%d-%b-%Y'), try_strptime(FILING_DATE,'%Y%m%d'),
                      try_cast(FILING_DATE AS DATE))::date AS filed
      FROM insiders WHERE DOCUMENT_TYPE IN ('3','4','5') AND ISSUERTRADINGSYMBOL <> ''
      ORDER BY symbol, filed, id
    """).fetchall()
    codes = defaultdict(list)
    for symbol, cik, filed in rows:
        if filed and cik and re.fullmatch("[A-Z0-9-]{1,12}", symbol):
            codes[symbol].append((filed, cik))
    return codes


def issuer(codes, label, day):
    cutoff = date.fromisoformat(day)
    start = cutoff - timedelta(days=365)
    hits = set()
    for s in symbols(label):
        for when, cik in reversed(codes.get(s, [])):
            if when < start:
                break
            if when < cutoff:
                hits.add((when, cik))
    ids = {c for _, c in hits}
    if len(ids) != 1 or len(hits) < 2:
        return None
    return ids.pop(), max(t for t, _ in hits).isoformat()


def statements(db):
    db.read_parquet(str(DATA/"sub/*.parquet"), union_by_name=True).create_view("submissions")
    db.read_parquet(str(DATA/"num/*.parquet"), union_by_name=True).create_view("numeric_facts")
    rows = db.execute("""
        WITH filings AS (
          SELECT adsh, try_cast(cik AS BIGINT) AS id, sic, period,
                 try_strptime(period, '%Y%m%d')::date AS ending,
                 try_strptime(filed, '%Y%m%d')::date AS public_date
          FROM submissions WHERE form IN ('10-K','10-Q')
        )
        SELECT f.id, f.sic, f.adsh, f.ending, f.public_date,
               max(try_cast(n.value AS DOUBLE)) FILTER (WHERE tag='Assets'),
               max(try_cast(n.value AS DOUBLE)) FILTER (WHERE tag='StockholdersEquity'),
               max(try_cast(n.value AS DOUBLE)) FILTER (WHERE tag='CashAndCashEquivalentsAtCarryingValue')
        FROM filings f JOIN numeric_facts n ON n.adsh=f.adsh AND n.ddate=f.period
        WHERE f.public_date-f.ending BETWEEN 1 AND 120 AND f.id > 0 AND n.qtrs='0'
          AND n.uom='USD' AND n.version LIKE 'us-gaap%' AND coalesce(n.coreg,'')=''
          AND coalesce(n.segments,'')=''
          AND n.tag IN ('Assets','StockholdersEquity','CashAndCashEquivalentsAtCarryingValue')
        GROUP BY 1,2,3,4,5 HAVING count(*)=3 AND count(distinct tag)=3
        ORDER BY 1,4,5,3
    """).fetchall()
    records = defaultdict(list)
    for cik, sic, accession, end, filed, assets, equity, cash in rows:
        if (not all(v is not None and math.isfinite(v) for v in (assets,cash,equity))
                or not 0 <= cash <= assets or assets == 0 or not re.fullmatch(r"\d{4}", sic or "")):
            continue
        records[cik].append(dict(cik=cik, sic=sic, accession=accession, end=end.isoformat(),
                                 filed=filed.isoformat(), ratios=dict(cash=cash/assets, equity=equity/assets)))
    return records
