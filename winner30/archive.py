"""Hash-pinned public research packs. Each is append-only and reproducible without a model."""
import gzip,json
from decision27 import DOC,digest,checksum
from foundation.ingest import packed,market
from .inputs import ANNUAL,EXTRA,V29,OFFSET,PRICES,TEXT
from .policy import PROTOCOL,need

PLAN=DOC/"v30-design.json.gz"
TAPE=DOC/"v30-outcomes.json.gz"
REPORT=DOC/"v30-report.json"
CODE=("winner30/inputs.py","winner30/policy.py","winner30/settle.py","rank28/extension.py",
      "earning/accounts.py","value/portfolio.py","rank28/policy.py","evolution/financials.py",
      "docs/v19-inputs.json","change29/rules.py")


def design(cohorts):
    return dict(rules=PROTOCOL,cohorts=cohorts,archives=[ANNUAL,EXTRA,V29,OFFSET,PRICES,TEXT],
                code={s:checksum(DOC.parent/s) for s in CODE})


def read(path):
    obj=json.loads(gzip.decompress(path.read_bytes()))
    need(obj["sha"]==digest(obj["payload"]),"corrupt "+path.name)
    return obj["payload"]


def seal(path,payload):
    if not path.exists():
        market.atomic_save(path,gzip.compress(packed(dict(sha=digest(payload),payload=payload)),mtime=0))
    need(payload==read(path),"snapshot "+path.name)
