"""Review externally discovered arXiv identifiers when search indexes are incomplete."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import time
import uuid
import research as lab


def run(entries,reviews):
    lab.validate("paper",len(entries),reviews,1)
    ids=[e["key"] for e in entries]
    if len(set(ids))!=len(ids) or not all(lab.origin.ARXIV.fullmatch(k) for k in ids):
        raise ValueError("须提供去重的带版本 arXiv 编号")
    with lab.lock():
        base=lab.folder(datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:8])
        base.mkdir()
        def stage(name):
            lab.save(base/"progress.json",dict(id=base.name,stage=name))
        try:
            stage("下载指定论文")
            items=[]
            excluded=lab.prior()
            for e in entries:
                if e["key"].lower() in excluded:
                    continue
                item=dict(kind="paper",key=e["key"],title=e.get("title",e["key"])[:240])
                try:
                    if items:
                        time.sleep(3.3)
                    doc=lab.origin.acquire(item)
                    lab.save(base/(doc["sha256"]+".json"),doc)
                    item.update(doc=doc["sha256"],marks=lab.origin.evidence(doc))
                except Exception as exc:
                    item["error"]=type(exc).__name__
                items.append(item)
                lab.save(base/"paper.json",items)
                print(item["key"],item.get("marks",item.get("error")),flush=True)
            if not items:
                raise ValueError("没有新论文")
            lab.freeze(base,{"paper":reviews})
            stage("定位公式与文字证据")
            queue=[r for r in lab.read(base/"design.json")["rows"] if r["status"]=="selected"]
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda r: lab.review.inspect(base,r),queue))
            stage("计算并复核")
            lab.seal(base)
            data=lab.verify(base)
            stage("完成")
            return data
        except Exception as exc:
            lab.save(base/"progress.json",dict(id=base.name,stage="中断",error=type(exc).__name__))
            raise


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("path",type=Path)
    p.add_argument("--reviews",type=int,default=5)
    args=p.parse_args()
    print(lab.summary(run(lab.read(args.path),args.reviews)))
