"""The default audit never calls external services or alters previous releases."""
import json
from decision27 import load
from .archive import PLAN,TAPE,REPORT,read,design,digest
from .evaluate import compute,validate
from .policy import need
from .stress import stress

PIN="925d8b83a1054b9376834f9c4cf44d6ce01b79bb46ef334d2658e5907e2cfa4d"


def run(task):
    if task=="verify":
        from .inputs import prepare
        from .settle import settle
        c,p,h=prepare()
        need(read(PLAN)==design(c),"source reconstruction")
        need(read(TAPE)["rows"]==settle(c,p,h),"outcomes")
    result=compute()
    need(digest(result)==PIN and result==load(REPORT)["payload"],"public replay")
    ms,tape=validate()
    if task=="dashboard":
        from .dashboard import build
        print(build(ms,tape,result))
    else:
        from .followup import run as followup
        followup(task)
        view=dict(coverage=result["operating"],influence=stress(ms,tape))
        for h,x in result["periods"].items():
            view[h]=dict(cohorts=x["n"],portfolio=x["portfolio"],early=x["early"],
                         comparisons=x["comparisons"],random=x["random"])
        print(json.dumps(view,ensure_ascii=False,indent=2))
    print("V30 OK",len(ms),"starts",result["issuers"],"issuers",PIN)
