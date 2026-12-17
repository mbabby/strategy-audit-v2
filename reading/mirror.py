"""Download EDGAR text collections at pinned revisions. Never load provider labels."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from .sources import HERE,HOME,read,checksum,subprocess

FILES={**read(HERE/"files.json"),**read(HERE/"quarter.json")}


def shard(name,online=False):
    source=FILES[name]
    path=HOME/"source"/name
    if online and not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix(".part")
        subprocess.run(["curl","-qfsSL","--proto","=https","--proto-redir","=https",
          "--connect-timeout","18","--max-time","600","--max-filesize",str(source["size"]),
          "--retry","2","--retry-all-errors","-o",str(tmp),source["url"]],check=True)
        if checksum(tmp)!=source["sha"]:
            raise ValueError("download mismatch "+name)
        tmp.replace(path)
    if checksum(path)!=source["sha"]:
        raise ValueError("corrupt "+name)
    return path


def archive():
    with ThreadPoolExecutor(4) as pool:
        for path in pool.map(lambda k:shard(k,True),FILES):
            print(path.name,flush=True)
