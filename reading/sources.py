"""Content-addressed public filing mirrors. Do not extract archive paths onto disk."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import re
import subprocess
from evolution.sources import checksum
from foundation.ingest import read,market

HERE=Path(__file__).resolve().parent
HOME=market.BASE/"data/reading"
RUN=market.BASE/"runs/reading"
DOC=HERE.parent/"docs"
BASE="https://huggingface.co/datasets/astr010/sec-10k-markdown-compressed/resolve/4cfb98b241f28d1a9b0ec1331cb32bdc48071e4a/"


def fetch(name,expected,online):
    if not re.fullmatch(r"[A-Za-z0-9.-]+_filings\.tar\.gz",name):
        raise ValueError(name)
    file=HOME/"annual"/name
    if online and not file.exists():
        file.parent.mkdir(parents=True,exist_ok=True)
        tmp=file.with_suffix(".part")
        subprocess.run(["curl","-qfsSL","--proto","=https","--proto-redir","=https",
            "--connect-timeout","12","--max-time","70","--max-filesize","15000000","--retry","2",
            "-o",str(tmp),BASE+name],check=True)
        if checksum(tmp)!=expected:
            raise ValueError(name+" hash mismatch")
        tmp.replace(file)
    if checksum(file)!=expected:
        raise ValueError(name+" local file changed")
    return file


def annual(online=False):
    hashes=read(HERE/"annual.json")
    errors=[]
    with ThreadPoolExecutor(5) as pool:
        jobs={pool.submit(fetch,k,v,online):k for k,v in hashes.items()}
        for i,task in enumerate(as_completed(jobs),1):
            if task.exception():
                errors.append(jobs[task])
            if i%25==0:
                print(i,len(hashes),len(errors),flush=True)
    if errors:
        raise ValueError("missing source files "+str(errors[:20]))
    return hashes
