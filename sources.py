"""Discover candidate material using public indexes. No token or external code execution."""
from concurrent.futures import ThreadPoolExecutor
import json
from functools import lru_cache
import re
import subprocess
from urllib.parse import quote, urlsplit
import xml.etree.ElementTree as ET

import market
import screening

SITES = {
    "www.seekalgo.com": r"/blog/",
    "www.coinquant.ai": r"/(?:blog|strategies)/",
    "janorium.com": r"/articles/",
    "edgeluma.com": r"/blog/",
    "coinpred.com": r"/strategies/",
    "ripbacktest.com": r"/posts/",
}
QUERIES = [
    'Binance BTCUSDT "spot" "trades" "return" "fees" backtest in:readme',
    'Binance ETHUSDT "funding" "total return" "trades" backtest in:readme',
    'Binance BTCUSDT "closed trades" "return" "strategy" in:readme',
]
STOCK_QUERIES = {
    "us": ['SPY backtest "total trades" "adjusted" in:readme',
           'AAPL daily backtest "total return" "trades" in:readme',
           'QQQ backtest "trades" "SMA" "return" in:readme'],
    "cn": ['600519 回测 收益率 交易次数 in:readme', '510300 回测 前复权 策略 in:readme',
           '000001 均线 回测 收益 in:readme']
}
UNIVERSES = ("crypto", "us", "cn", "daily")
SIGNALS = (r"sma|ema|vwap|donchian|bollinger|breakout|rsi|moving-average|trend|momentum|"
           r"pullback|reversion|crossover|funding|macd|strategy|backtest|trade|trading|filter")
ASSET = r"(?:bitcoin|ether(?:eum)?|btc|eth)(?:usdt)?"
REPO = re.compile(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+")


def index(url):
    # Only called with fixed index hosts and internally constructed paths. No redirects.
    raw = subprocess.check_output(
        ["curl", "-q", "--silent", "--fail", "--globoff", "--proto", "=https",
         "--max-time", "24", "--max-filesize", "5000000", "-A", "StrategyAudit/7.0",
         "--write-out", "\n%{http_code}", url], timeout=30)
    body, status = raw.rsplit(b"\n", 1)
    if status != b"200" or len(body) > 5000000:
        raise ValueError("索引读取失败")
    return body


def website(host, universe="crypto"):
    xml = index("https://" + host + "/sitemap.xml")
    if b"<!DOCTYPE" in xml.upper():
        raise ValueError("不支持 DTD")
    root = ET.fromstring(xml.decode("utf-8-sig"))
    links = []
    for loc in root.findall("./{*}url/{*}loc"):
        url = (loc.text or "").strip()
        parts = urlsplit(url)
        if (parts.scheme != "https" or parts.netloc != host or parts.query or parts.fragment
                or not re.match(SITES[host], parts.path) or not re.fullmatch(r"/[a-zA-Z0-9/_-]{3,240}", parts.path)):
            continue
        slug = parts.path.rstrip("/").split("/")[-1].lower()
        if not re.search(SIGNALS, slug) or re.search(r"\b(?:bnb|xrp|doge|ada|sol|ltc|avax|pepe)\b", slug):
            continue
        if universe == "daily":
            if not parts.path.startswith("/blog/") or re.search(r"\b(?:1h|4h|hourly|perp)\b",slug):
                continue
        elif universe == "us":
            if not re.search(r"\b(spy|qqq|aapl|nvda|msft|tsla)\b",slug):
                continue
        elif host in ("coinpred.com", "www.coinquant.ai", "ripbacktest.com") and not re.search(ASSET, slug):
            continue
        if re.search(r"-(?!(?:1h|4h|1d)-)\d+[mhdw]-", slug):
            continue
        weight = (8 * bool(re.search("2025|volume-surge|4h|12-month", slug))
                  + 5 * bool(re.search("2026|1h", slug))
                  + 3 * ("/blog/" in parts.path)
                  + 4 * bool(re.search(ASSET, slug)) + 2 * bool(re.search("backtest|tested", slug))
                  + 3 * bool(re.search(SIGNALS.split("|strategy")[0], slug)))
        links.append((weight, url))
    return [url for _, url in sorted(links, key=lambda pair: -pair[0])]


def github(query, page):
    data = json.loads(index("https://api.github.com/search/repositories?q=" +
                            quote(query + " fork:false archived:false", safe="") +
                            "&per_page=50&page=" + str(page)))
    links = []
    for repo in data["items"]:
        name = repo["full_name"]
        if (REPO.fullmatch(name) and name.split("/")[1] not in (".", "..") and
                not repo.get("private") and name.lower() != "mbabby/strategy-audit-v2"):
            links.append("https://raw.githubusercontent.com/" + name + "/HEAD/README.md")
    return sorted(links, key=lambda u: -sum(bool(re.search(rx, u.split("/")[4], re.I))
                  for rx in [SIGNALS, ASSET, "sma|ema|rsi|breakout|momentum|crossover|donchian"]))


def catalog(page=1, universe="crypto"):
    """Interleave independent indexes so one large site cannot fill the entire batch."""
    tasks = [("GitHub " + str(i), github, (q, page)) for i, q in enumerate(STOCK_QUERIES.get(universe, QUERIES), 1)]
    if universe == "daily":
        tasks = [("CoinQuant 日线专题",website,("www.coinquant.ai","daily"))]
    elif universe == "crypto":
        tasks.extend((host, website, (host,)) for host in SITES)
    elif universe == "us":
        tasks.append(("ripbacktest.com", website, ("ripbacktest.com","us")))
    streams, issues = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = [(name, pool.submit(fn, *args)) for name, fn, args in tasks]
        for name, job in pending:
            try:
                links = job.result()
                if not links:
                    issues.append(dict(index=name, reason="没有匹配的链接"))
                streams.append(links)
            except Exception as exc:
                issues.append(dict(index=name, reason=type(exc).__name__))
    seen = set()
    ordered = []
    for i in range(max(map(len, streams), default=0)):
        for links in streams:
            if i < len(links) and links[i].rstrip("/") not in seen:
                seen.add(links[i].rstrip("/"))
                ordered.append(links[i])
    return ordered, issues


MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
DATE = (rf"(?:\d{{4}}[-./年]\d{{1,2}}[-./月]\d{{1,2}}|\d{{1,2}}\s+{MONTH},?\s+\d{{4}}|"
        rf"{MONTH}\s+\d{{1,2}},?\s+\d{{4}})")
REQUIRED = {
    "币安": r"binance|币安",
    "BTC/ETH 对 USDT": r"(?:btc|eth)[\s/_-]*usdt",
    "现货或永续": r"\bspot\b|\bperp(?:etual)?s?\b|现货|永续",
    "周期": r"\b(?:1|4)[- ]?(?:h(?:our)?s?|d(?:ay)?)\b|\bhourly\b|\bdaily\b|日线|每日|每天|[14]\s*小时",
    "收益百分比": r"\d\s*[%％]",
    "交易笔数": r"\b(?:trades?|closed|round trips?)\b|交易|平仓|笔",
    "收益说明": r"returns?|profit|made|earned|p&l|roi|回报|收益|盈亏|利润",
}


def evidence(article, universe="crypto"):
    """Check necessary literal anchors only. Never score a source by its stated profit."""
    required = REQUIRED.copy()
    if universe in STOCK_QUERIES:
        for key in ("币安", "BTC/ETH 对 USDT", "现货或永续"):
            del required[key]
        symbols = market.US if universe == "us" else market.CN
        required["支持的股票代码"] = r"(?<![a-z0-9])(?:sh|sz)?(?:"+"|".join(symbols)+r")(?![a-z0-9])"
        required["周期"] = r"\bdaily\b|\b1[- ]?d(?:ay)?\b|日线|每日|每天"
    missing = [key for key, pattern in required.items() if not re.search(pattern, article, re.I)]
    if len(set(re.findall(DATE, article, re.I))) < 2:
        missing.append("两个完整日期")
    if universe in ("crypto","daily") and not re.search(r"\bspot\b|现货|funding|资金费", article, re.I):
        missing.append("资金费口径")
    bonus = sum(bool(re.search(pattern, article, re.I)) for pattern in (
        r"closed trades?|trades? closed|\d+ closed|round trips?|平仓笔数",
        r"fees?|commission|slippage|cost|手续费|滑点", r"net (?:profit|return)|净收益|累计收益",
        r"next (?:bar|candle|open)|次日开盘|下一根", r"(?:trades?|fills?).*?\.csv|成交明细",
        r"\b(?:SMA|EMA|RSI|VWAP|Donchian|Bollinger)\d*\b|均线|布林"))
    counted = re.search(r"\d[\d,]*\s*(?:closed\b|trades?\b|round trips?\b|笔)|(?:trades?|closed|交易次数|交易数|平仓笔数|笔数)\s*[:：=]?\s*\d+", article, re.I)
    if not counted and "交易笔数" not in missing:
        missing.append("与交易笔数相邻的数字")
    split = re.search(r"\b\d+\s*(?:W|wins?)\s*[/,]\s*\d+\s*(?:L|losses)\b", article, re.I)
    tabular = re.search(r"total return\s*[:|]?\s*[-+−]?\d+[\d.]*\s*%", article, re.I)
    recent = re.search(r"tested window\s+202[456]-", article, re.I)
    return missing, bonus + 5*bool(counted) + 5*bool(split) + 3*bool(tabular) + 6*bool(recent)


@lru_cache(maxsize=4)
def _spot(symbol, stamps):
    return market.load(symbol + "_daily")[0]


def coverage_gap(article):
    """Fast rejection only for a single explicit spot table with all windows uncovered."""
    instruments = re.findall(r"^Instrument[ \t]+([^\n]+)", article, re.I | re.M)
    ranges = re.findall(r"^Tested window[ \t]+([^\n]+)", article, re.I | re.M)
    if len(instruments) != 1 or len(ranges) != 1:
        return None
    pair = r"(BTCUSDT|ETHUSDT) \(spot, Binance\)"
    span = r"(\d{4}-\d\d-\d\d) to (\d{4}-\d\d-\d\d)"
    if re.sub(pair, "", instruments[0], flags=re.I).strip() or re.sub(span, "", ranges[0]).strip():
        return None
    symbols = re.findall(pair, instruments[0], re.I)
    periods = re.findall(span, ranges[0])
    if not periods or len(periods) != len(symbols):
        return None
    for symbol, (start, end) in zip(symbols, periods):
        symbol = symbol.upper()
        files = [market.BASE / "snapshots" / (symbol + "_daily.csv." + ext) for ext in ("gz", "sha256")]
        bars = _spot(symbol, tuple(f.stat().st_mtime_ns for f in files))
        try:
            # Day coverage is the least restrictive check. Strict hourly checks still run later.
            screening.coverage(dict(start=start,end=end,market="spot",interval="1d"),bars)
            return None
        except screening.Skip:
            continue
    return "表格列出的全部现货区间均无完整原生日线"
