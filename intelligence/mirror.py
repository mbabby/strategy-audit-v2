"""Resumable download for large partitions, verify against mirror LFS object hashes."""
import json,subprocess,fcntl
from concurrent.futures import ThreadPoolExecutor
from .sources import PERIODS, HOME, checksum
from recovery.disclosure_data import URL, REV


def objects():
    endpoint=("https://huggingface.co/api/datasets/syncster-data/economic-data/tree/"
              +REV+"/sec/form13f/infotable?limit=500")
    raw=subprocess.check_output(["curl","-qfsSL","--proto","=https","--proto-redir","=https",
                          "--max-time","60","--retry","2",endpoint])
    return {d["path"].split("/")[-1]:d["lfs"] for d in json.loads(raw)}


def retrieve(item):
    name,spec=item
    target=HOME/"infotable"/name
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.with_suffix(".lock").open("a") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        download_one(target,name,spec)


def download_one(target,name,spec):
    tmp=target.with_suffix(".resume")
    if not target.exists():
        for _ in range(8):
            if target.exists():
                break
            if tmp.exists() and tmp.stat().st_size==spec["size"] and checksum(tmp)==spec["oid"]:
                tmp.replace(target)
                break
            if tmp.exists() and tmp.stat().st_size>=spec["size"]:
                tmp.write_bytes(b"")
            cmd=["curl","-qfsSL","--http1.1","--proto","=https","--proto-redir","=https",
                 "--speed-limit","5000","--speed-time","15","--max-time","100","--max-filesize","200000000"]
            if tmp.exists() and 0<tmp.stat().st_size<spec["size"]:
                cmd+=["-C","-"]
            res=subprocess.run(cmd+["-o",str(tmp),URL+"infotable/"+name])
            if res.returncode==33:
                tmp.write_bytes(b"")
        if not target.exists() and tmp.exists() and checksum(tmp)==spec["oid"]:
            tmp.replace(target)
    if not target.exists() or checksum(target)!=spec["oid"]:
        raise ValueError(name)
    print("verified",name,flush=True)


def run():
    index=objects()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(retrieve,[(d+".parquet",index[d+".parquet"]) for d in reversed(PERIODS)]))
