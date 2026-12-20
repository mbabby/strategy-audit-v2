"""Order sensitivity only. No replacement of first-round decisions."""
from concurrent.futures import ThreadPoolExecutor
import json
from .study import DOC,PACK,PROMPT,read,lock,jobs,infer

MIRROR=DOC/"v31-reversed.json"


def reverse(job):
    key,pairs,shuffle,text,schema=job
    fields,vectors=json.loads(text[len(PROMPT):])
    flipped={k:v[::-1] for k,v in vectors.items()}
    msg=PROMPT+json.dumps([fields,flipped],separators=(",",":"),allow_nan=False)
    return "reverse-"+key,pairs,[v[::-1] for v in shuffle],msg,schema


if __name__=="__main__":
    tasks=[reverse(job) for job in jobs(read(PACK)["panels"])]
    with ThreadPoolExecutor(4) as pool:
        replies=dict(pool.map(infer,tasks))
    lock(MIRROR,replies)
