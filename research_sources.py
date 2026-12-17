"""Public GitHub archives and versioned arXiv papers. Never unpack or run a repo."""
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time
from urllib.parse import quote
import xml.etree.ElementTree as ET
import zipfile

import market
import sources

ARXIV = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z-]+/\d{7})v[1-9]\d*")
COMMIT = re.compile(r"[a-f0-9]{40}")
QUERIES = (
    '"trades.csv" "backtest" "SPY" in:readme language:Python',
    'SPY "moving average" backtest language:Python',
    '"双均线" 回测 language:Python',
    'bitcoin "moving average" backtest language:Python',
    '"RSI" SPY backtest language:Python',
    '510300 回测 language:Python',
)
PAPERS = (
    'ti:"technical trading" AND (abs:"trading rules" OR abs:"trading strategies")',
    'abs:"moving average" AND abs:"buy and hold"',
    'cat:q-fin.TR AND (abs:"technical trading rules" OR abs:"moving average crossover")',
    '(cat:q-fin.TR OR cat:q-fin.ST) AND (abs:"moving average" OR abs:"relative strength index")',
    'cat:q-fin.TR AND (abs:"bitcoin" OR abs:"S&P 500") AND (abs:"trend following" OR abs:"technical analysis")',
)
SIGNAL = r"\b(sma|ema|rsi|vma|fma|trb)\b|moving average|\.rolling\(|\.ewm\(|均线|突破|breakout"
SIZE = 12_000_000


def download(url):
    # URLs are composed only from validated identifiers below. curl does not follow redirects.
    data = subprocess.check_output(["curl","-q","-fsS","--globoff","--max-time","40",
            "--max-filesize",str(SIZE),"--proto","=https","-A","StrategyAudit/8.0",
            "--write-out","\n%{http_code}",url],timeout=45,stderr=subprocess.DEVNULL)
    raw,status = data.rsplit(b"\n",1)
    if status!=b"200" or not raw or len(raw)>SIZE:
        raise ValueError("下载内容或 HTTP 状态异常")
    return raw


def valid_repo(name):
    return bool(sources.REPO.fullmatch(name) and name.split("/")[1] not in (".",".."))


def arxiv_search(query,page):
    url = ("https://export.arxiv.org/api/query?search_query="+quote(query,safe="")+
           "&start="+str((page-1)*20)+"&max_results=20")
    xml = sources.index(url)
    if b"<!DOCTYPE" in xml.upper():
        raise ValueError("非法 XML")
    output=[]
    for entry in ET.fromstring(xml).findall("{*}entry"):
        ident = entry.findtext("{*}id","").partition("/abs/")[2]
        if not ARXIV.fullmatch(ident):
            continue
        title=" ".join(entry.findtext("{*}title","").split())
        summary=entry.findtext("{*}summary","")
        year=entry.findtext("{*}published","")[:10]
        priority=3*bool(re.search(SIGNAL,title,re.I))+bool(re.search(SIGNAL,summary,re.I))
        priority+=2*bool(re.search("trading rules|daily|technical analysis|crossover",title+" "+summary,re.I))
        output.append((priority,dict(kind="paper",key=ident,title=title,published=year)))
    return [item for _,item in sorted(output,key=lambda p:-p[0]) if _>=2]


def git_search(query,page):
    results = []
    for url in sources.github(query,page):
        name="/".join(url.split("/")[3:5])
        if valid_repo(name):
            results.append(dict(kind="github",key=name,title=name))
    return results


def catalog(kind,page,limit,excluded):
    if kind not in ("github","paper") or not 1<=page<=20 or not 1<=limit<=50:
        raise ValueError("来源或批次参数无效")
    lookup,queries=(git_search,QUERIES) if kind=="github" else (arxiv_search,PAPERS)
    streams,errors=[],[]
    for query in queries:
        if streams and kind=="paper":
            time.sleep(3.2)
        try:
            streams.append(lookup(query,page))
        except Exception as e:
            streams.append([])
            errors.append(dict(query=query,reason=type(e).__name__))
    seen=set(excluded)
    rows=[]
    for i in range(max(map(len,streams),default=0)):
        for stream in streams:
            if i<len(stream):
                row=stream[i]
                key=row["key"].lower()
                if key not in seen:
                    rows.append(row)
                    seen.add(key)
                    if len(rows)==limit:
                        return rows,errors
    return rows,errors


def code_text(name,raw):
    if name.endswith(".ipynb"):
        cells=json.loads(raw)["cells"]
        return "\n\n".join("".join(c["source"]) for c in cells if c["cell_type"]=="code")
    return raw.decode("utf-8-sig")


def github(name,raw):
    if not valid_repo(name):
        raise ValueError("无效仓库")
    blocks=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        commit=z.comment.decode("ascii")
        if not COMMIT.fullmatch(commit):
            raise ValueError("无法固定提交")
        files=z.infolist()
        if len(files)>3000 or sum(i.file_size for i in files)>65_000_000:
            raise ValueError("仓库解压体积超限")
        seen=set()
        for info in files:
            path=PurePosixPath(info.filename)
            if (len(path.parts)<2 or path.is_absolute() or ".." in path.parts or info.is_dir()
                or info.file_size>1_500_000 or info.flag_bits&1 or info.filename in seen
                or (info.external_attr>>16)&0o170000==0o120000
                or not re.fullmatch(r"[\w. /()+-]+",info.filename)
                or any(p.startswith(".") or p in ("vendor","node_modules","venv") for p in path.parts)):
                continue
            seen.add(info.filename)
            rel="/".join(path.parts[1:])
            filename=path.name.lower()
            if filename.endswith((".py",".ipynb",".pine",".r",".m")):
                category="code"
            elif filename.endswith((".md",".txt")) and re.search(r"readme|strategy|result|backtest|performance|回测",filename):
                category="doc"
            elif filename.endswith((".json",".csv")) and re.search("trade|result|performance|metrics|交易|backtest",filename):
                category="table"
            else:
                continue
            try:
                data=z.read(info)
                body=code_text(filename,data).strip()
            except (UnicodeError,KeyError,TypeError,ValueError):
                continue
            if not body or "\x00" in body:
                continue
            if category=="code" and not re.search(SIGNAL+r"|signal|entry|position|策略",body,re.I):
                continue
            if category=="table" and len(body)>6000:
                continue
            score=sum(bool(re.search(p,body,re.I)) for p in
                     (SIGNAL,r"shift\(|signal|position|买入",r"sell|exit|卖出",r"fee|commission|cost|手续费"))
            blocks.append((score,dict(locator=rel,category=category,text=body,sha256=market.sha(data))))
    if not any(b["category"]=="code" for _,b in blocks):
        raise ValueError("未找到可审阅的信号代码")
    kept=[]
    room=55500
    for kind,cap in (("code",3),("table",2),("doc",2)):
        selected=sorted((p for p in blocks if p[1]["category"]==kind),key=lambda p:-p[0])
        for _,b in selected[:cap]:
            if len(b["text"])<=room:
                kept.append(b)
                room-=len(b["text"])
    if not any(b["category"]=="code" for b in kept):
        raise ValueError("策略文件过长，无法完整复核")
    return dict(revision=commit,url="https://github.com/"+name+"/tree/"+commit,
                blocks=kept,omitted=len(blocks)-len(kept))


PDF_READER = """
import json,sys,resource
resource.setrlimit(resource.RLIMIT_CPU,(20,22))
import pypdfium2 as pdf
doc=pdf.PdfDocument(sys.stdin.buffer.read())
if not 1<=len(doc)<=80: raise ValueError("pages")
pages=[]
for p in doc:
    t=p.get_textpage()
    if t.count_chars()>30000: raise ValueError("size")
    pages.append(" ".join(t.get_text_range().split()))
    t.close()
    p.close()
print(json.dumps(pages,ensure_ascii=False))
"""


def paper(ident,raw):
    if not ARXIV.fullmatch(ident) or not raw.startswith(b"%PDF-"):
        raise ValueError("无效论文版本或 PDF")
    runtime=Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
    python=os.environ.get("SA_PDF_PYTHON",str(runtime) if runtime.is_file() else sys.executable)
    task=subprocess.run([python,"-I","-c",PDF_READER],input=raw,capture_output=True,timeout=30)
    if task.returncode:
        if b"ModuleNotFoundError" in task.stderr:
            raise RuntimeError("请在独立 Python 环境安装 pypdfium2 并设置 SA_PDF_PYTHON")
        raise ValueError("PDF 页数或解析超限")
    pages=json.loads(task.stdout)
    if sum(map(len,pages))<500:
        raise ValueError("PDF 未包含可检索正文")
    blocks=[]
    room=55000
    for n in sorted(range(len(pages)),key=lambda n:-(3*bool(re.search(SIGNAL,pages[n],re.I))+
                    bool(re.search("buy|sell|return|trades",pages[n],re.I))+(n==0))):
        text=pages[n]
        if text and len(text)<=room:
            blocks.append(dict(category="page",locator=str(n+1),text=text,sha256=market.sha(text.encode())))
            room-=len(text)
    return dict(revision=ident,url="https://arxiv.org/abs/"+ident,
                blocks=sorted(blocks,key=lambda b:int(b["locator"])),omitted=len(pages)-len(blocks))


def acquire(item):
    kind,key=item["kind"],item["key"]
    if kind=="github" and valid_repo(key):
        url="https://codeload.github.com/"+key+"/zip/HEAD"
        parse=github
    elif kind=="paper" and ARXIV.fullmatch(key):
        url="https://arxiv.org/pdf/"+key
        parse=paper
    else:
        raise ValueError("来源标识无效")
    raw=download(url)
    doc=parse(key,raw)
    doc.update(item,sha256=market.sha(raw))
    return doc


def article(doc):
    return "\n\n".join("["+b["category"]+" "+b["locator"]+"]\n"+b["text"] for b in doc["blocks"])


def evidence(doc):
    body=article(doc)
    primary="\n".join(b["text"] for b in doc["blocks"] if b["category"] in ("code","page"))
    anchors={
        "信号": bool(re.search(SIGNAL,primary,re.I)),
        "参数": bool(re.search(r"(?<!\d)(?:[2-9]|\d{2,3})(?!\d)",primary)),
        "买卖": bool(re.search(r"buy|long|position|entry|买入|开仓",primary,re.I)
                     and re.search(r"sell|flat|exit|short|position|卖出|平仓",primary,re.I)),
        "费用": bool(re.search(r"commission|fee|slippage|transaction cost|手续费|滑点",body,re.I)),
        "统计": bool(re.search(r"return|profit|收益",body,re.I) and re.search(r"\d\s*[%％]",body)),
        "成交": any(b["category"]=="table" for b in doc["blocks"]) or
                bool(re.search(r"closed trades|round trips|total trades|交易次数|平仓笔数",body,re.I)),
        "日期": len(set(re.findall(sources.DATE,body,re.I)))>=2,
    }
    return [k for k,v in anchors.items() if v]
