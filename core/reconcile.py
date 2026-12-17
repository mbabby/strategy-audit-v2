"""Compare an independently supplied UTC closed-trade export with a verified article run."""
import csv
import math
from datetime import datetime
from pathlib import Path


def read_rows(path, local=False):
    if not path.is_file() or path.stat().st_size > 128_000_000:
        raise ValueError("缺少交易明细或文件过大")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        fields = rows.fieldnames or []
        required = {"side","entry","exit","entry_px","exit_px"}
        if not required.issubset(fields) or len(set(fields)) != len(fields):
            raise ValueError("成交表须有唯一的 side, entry, exit, entry_px, exit_px 列")
        previous = None
        for i, row in enumerate(rows,2):
            if local and (row["variant"]!="base" or row["split"]!="article"):
                continue
            if row.get("reason") == "mark":
                continue
            try:
                if row["side"] not in ("long","short"):
                    raise ValueError()
                entry, exit_at = [datetime.strptime(row[k], "%Y-%m-%d %H:%M:%S") for k in ("entry","exit")]
                if entry > exit_at or (previous and previous > entry):
                    raise ValueError()
                previous = exit_at
                data = dict(side=row["side"], entry=str(entry), exit=str(exit_at))
                for key in ("entry_px","exit_px","net"):
                    if key not in fields:
                        continue
                    data[key] = float(row[key])
                    if not math.isfinite(data[key]) or (key != "net" and data[key] <= 0):
                        raise ValueError()
            except (TypeError, ValueError):
                raise ValueError(f"成交表第 {i} 行无效，请检查时间顺序、方向和数值") from None
            yield data


def compare(folder, reference, number):
    if not 1 <= number <= 6:
        raise ValueError("规则序号应为 1 到 6")
    local = list(read_rows(folder / f"trades-{number}.csv", local=True))
    external = list(read_rows(Path(reference)))
    if not external:
        raise ValueError("外部表无闭合交易")
    result = dict(rule=number, local_closed=len(local), reference_closed=len(external),
                  fields=list(external[0]), matched_prefix=0, first_difference=None)
    for i in range(max(len(local),len(external))):
        a = local[i] if i<len(local) else {}
        b = external[i] if i<len(external) else {}
        changes = {}
        for key in result["fields"]:
            x,y = a.get(key),b.get(key)
            if x == y or (isinstance(x,float) and isinstance(y,float)
                          and math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-10)):
                continue
            changes[key] = dict(local=x,reference=y)
        if changes:
            result["first_difference"] = dict(number=i+1,changes=changes)
            break
        result["matched_prefix"] += 1
    return result
