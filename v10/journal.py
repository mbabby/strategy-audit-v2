"""Read the on-disk, hash-linked failure history without touching the holdout."""
from collections import Counter
from . import study
from transport import digest


def history():
    seed=study.MEMORY/"v9.json"
    if not seed.exists():
        return []
    rows=study.read(seed)
    if digest(rows)!=study.read(study.ROOT/"protocol.json")["seed"]:
        raise ValueError("初始记忆指纹变化")
    for v in study.PLAN["batches"]:
        path=study.MEMORY/(v+".json")
        if not path.exists():
            break
        entry=study.read(path)
        if entry["previous"]!=digest(rows):
            raise ValueError("跨批记忆链不完整")
        originals=[]
        for step in range(1,4):
            originals.extend(study.read(study.ROOT/f"{v}-{step}.json"))
        if entry["failures"]!=study.memory(originals):
            raise ValueError("失败摘要和原始实验不一致")
        rows+=entry["failures"]
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("重复的记忆编号")
    return rows


def catalog():
    seen=history()
    output=[]
    for family in sorted({study.rules.family(x["rule"]) for x in seen}):
        items=[x for x in seen if study.rules.family(x["rule"])==family]
        counts=Counter(reason for x in items for reason in x["fail"])
        output.append(dict(family=family,failures=len(items),batches=sorted({x["batch"] for x in items}),
                           reasons=dict(counts),references=[x["id"] for x in items]))
    return output


def main(key):
    import json
    if key:
        records=[r for r in history() if key in (r["id"],study.rules.family(r["rule"]),r["batch"])]
    else:
        records=catalog()
    print(json.dumps(records,ensure_ascii=False,indent=2))
