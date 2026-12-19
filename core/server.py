"""Local-only research UI."""
import json
import re
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import audit
import discovery
import research
import research_view
import coverage_report
import library
import lab
from market import BASE
import sys
sys.path.insert(0,str(BASE.parent))
from v10 import reports
from foundation import commands,monitor

LOCK = threading.Lock()
STATIC = {"/": ("library.html", "text/html"), "/library.css": ("library.css", "text/css"),
          "/discover": ("discover.html", "text/html"), "/discover.js": ("discover.js", "text/javascript"),
          "/markets": ("markets.html","text/html"), "/markets.js": ("markets.js","text/javascript"),
          "/sources": ("source_lab.html","text/html"), "/source_lab.js": ("source_lab.js","text/javascript"),
          "/library.js": ("library.js", "text/javascript"),
          "/decision": ("decision.html","text/html"),
          "/decision.js": ("decision.js","text/javascript"),
          "/cycle": ("cycle.html","text/html"),
          "/cycle.js": ("cycle.js","text/javascript"),
          "/progress": ("progress.html","text/html"),
          "/progress.js": ("progress.js","text/javascript"),
          "/learn": ("learn.html","text/html"),
          "/learn.js": ("learn.js","text/javascript"),
          "/manager": ("manager.html","text/html"),
          "/manager.js": ("manager.js","text/javascript"),
          "/cognition": ("cognition.html","text/html"),
          "/cognition.js": ("cognition.js","text/javascript"),
          "/reading": ("reading.html","text/html"),
          "/reading.js": ("reading.js","text/javascript"),
          "/earning": ("earning.html","text/html"),
          "/earning.js": ("earning.js","text/javascript"),
          "/value": ("value.html","text/html"),
          "/value.js": ("value.js","text/javascript"),
          "/intelligence": ("intelligence.html","text/html"),
          "/intelligence.js": ("intelligence.js","text/javascript"),
          "/recovery": ("recovery.html","text/html"),
          "/recovery.js": ("recovery.js","text/javascript"),
          "/mandate": ("mandate.html","text/html"),
          "/mandate.js": ("mandate.js","text/javascript"),
          "/frontier": ("frontier.html","text/html"),
          "/frontier.js": ("frontier.js","text/javascript"),
          "/fund": ("fund.html","text/html"), "/fund.js": ("fund.js","text/javascript"),
          "/fund.css": ("fund.css","text/css"),
          "/evolve": ("evolve.html","text/html"), "/evolve.js": ("evolve.js","text/javascript"),
          "/factors": ("factors.html","text/html"), "/factors.js": ("factors.js","text/javascript"),
          "/hub": ("hub.html","text/html"), "/hub.js": ("hub.js","text/javascript"),
          "/study": ("study.html","text/html"), "/study.js": ("study.js","text/javascript"),
          "/lab": ("lab.html","text/html"), "/lab.js": ("lab.js","text/javascript"),
          "/research": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/example": ("examples/demo.txt", "text/plain")}
KEY = library.KEY


def run_research(*args):
    try:
        research.run(*args)
    finally:
        LOCK.release()


def launch(limit, models, page, universe):
    try:
        discovery.run(limit, models, page, universe)
    finally:
        LOCK.release()


def status(results):
    return "汇总接近" if any("results" in r for r in results) else "已跳过"


def history():
    for path in sorted(audit.RUNS.glob("*/manifest.json"), reverse=True):
        if not re.fullmatch(KEY, path.parent.name):
            continue
        try:
            info = json.loads(path.read_text())
            results = json.loads((path.parent/"results.json").read_text())
        except (OSError, ValueError):
            continue
        if (not isinstance(info, dict) or info.get("version") != 4 or not isinstance(results, list)
                or info.get("id") != path.parent.name or not info.get("created") or not info.get("parser")
                or not all(isinstance(r, dict) and isinstance(r.get("rule"), dict)
                           and isinstance(r["rule"].get("name"), str) for r in results)):
            continue
        try:
            library.records(path.parent)
        except Exception:
            continue
        if status(results)=="已跳过":
            continue
        title = " · ".join(r["rule"]["name"] for r in results) or "无可回测规则"
        yield dict(id=path.parent.name, created=info["created"], parser=info["parser"],
                   title=info.get("title") or title, status=status(results),
                   closed=sum(1 for r in results if r.get("results") and r["results"]["base"][0]["trades"]),
                   calculated=sum(1 for r in results if r.get("results")),
                   scored=sum(1 for r in results if r.get("robustness",{}).get("points") is not None))


class Handler(BaseHTTPRequestHandler):
    def send(self, content, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if kind == "application/zip":
            title = "validation" if self.path.endswith("validation.zip") else "review"
            self.send_header("Content-Disposition", f'attachment; filename="{title}-{self.path.split("/")[1]}.zip"')
        self.end_headers()
        self.wfile.write(content)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", "http://"+host) == "http://"+host

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path in STATIC:
            file, kind = STATIC[self.path]
            directory=BASE if self.path in ("/style.css","/example") else BASE.parent/"web"
            return self.send((directory/file).read_bytes(), kind)
        if self.path == "/api/decision":
            from decision_report import dashboard
            try:
                return self.send(json.dumps(dashboard(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError,IndexError,RuntimeError,ArithmeticError):
                return self.send(b'{"error":"invalid V27 release"}',status=409)
        if self.path == "/api/cycle":
            from cycle_report import dashboard
            try:
                return self.send(json.dumps(dashboard(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError,IndexError,RuntimeError,ArithmeticError):
                return self.send(b'{"error":"invalid V26 release"}',status=409)
        if self.path == "/api/progress":
            from progress_report import dashboard
            try:
                return self.send(json.dumps(dashboard(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError,IndexError):
                return self.send(b'{"error":"invalid V25 release"}',status=409)
        if self.path == "/api/learn":
            from learning_report import dashboard
            try:
                return self.send(json.dumps(dashboard(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError,IndexError):
                return self.send(b'{"error":"invalid V24 release"}',status=409)
        if self.path == "/api/manager":
            from evaluation.report import dashboard
            try:
                return self.send(json.dumps(dashboard(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError,IndexError):
                return self.send(b'{"error":"invalid V23 release"}',status=409)
        if self.path in ("/api/cognition","/api/cognition/cases"):
            from cognition import report
            try:
                result=report.snapshot() if self.path=="/api/cognition" else report.cases()
                return self.send(json.dumps(result,ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid V22 archive"}',status=409)
        match=re.fullmatch(r"/api/cognition/(\d{10}-\d{2}-\d{6})",self.path)
        if match:
            from cognition.report import inspect
            try:
                return self.send(json.dumps(inspect(match[1]),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,ValueError,TypeError,StopIteration):
                return self.send(b'{"error":"no local opinion"}',status=404)
        if self.path == "/api/reading":
            from reading.report import snapshot
            try:
                return self.send(json.dumps(snapshot(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid V21 archive"}',status=409)
        lookup=re.fullmatch(r"/api/reading/([A-Z0-9.-]{1,20})/(\d{4}-\d{2}-\d{2})",self.path)
        if lookup:
            from reading.report import inspect
            try:
                return self.send(json.dumps(inspect(*lookup.groups()),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"not in V21 archive"}',status=400)
        if self.path == "/api/earning":
            from earning.report import snapshot
            try:
                from earning.accounts import HOME
                data=snapshot()
                data["searchable"]=(HOME/"predictions.json").exists()
                return self.send(json.dumps(data,ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid V20 archive"}',status=409)
        lookup=re.fullmatch(r"/api/earning/([A-Z0-9.-]{1,20})/(\d{4}-\d{2}-\d{2})",self.path)
        if lookup:
            from earning.report import inspect
            try:
                result=inspect(*lookup.groups())
                return self.send(json.dumps(result,ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"not in V20 archive"}',status=400)
        if self.path == "/api/value":
            from value.report import snapshot
            try:
                return self.send(json.dumps(snapshot(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid V19 archive"}',status=409)
        if self.path == "/api/intelligence":
            from intelligence.study import snapshot
            try:
                return self.send(json.dumps(snapshot(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid V18 archive"}',status=409)
        if self.path == "/api/recovery":
            from recovery import contest, paper, study
            try:
                result=study.snapshot()
                result["paper"]=paper.summary()
                result["race"]=contest.race()
                if result["signature"]==study.snapshot(True)["signature"]:
                    result["evidence"]=study.read(study.PUBLIC.with_name("v17-evidence.json"))
                return self.send(json.dumps(result,ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid recovery archive"}',status=409)
        if self.path == "/api/mandate":
            from mandate import paper, study
            try:
                result=study.snapshot()
                result["paper"]=paper.summary()
                return self.send(json.dumps(result,ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid mandate archive"}',status=409)
        if self.path == "/api/frontier":
            from frontier.public import view
            try:
                return self.send(json.dumps(view(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,ValueError,TypeError):
                return self.send(b'{"error":"invalid frontier archive"}',status=409)
        if self.path == "/api/fund":
            from portfolio.diagnostics import view
            try:
                return self.send(json.dumps(view(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,ValueError,TypeError):
                return self.send(b'{"error":"invalid portfolio archive"}',status=409)
        if self.path == "/api/evolve":
            from evolution import study
            try:
                data = study.view()
                if data:
                    frozen = study.read(study.LOCKED)["payload"]
                    protocol = study.read(study.RUN/"protocol.json")["payload"]
                    if (study.digest(frozen)!=data["frozen"] or
                            study.digest(protocol)!=frozen["protocol"]):
                        raise ValueError("archive changed")
                    data.update(memory=frozen["memory"]["learning"],parents=protocol["parents"])
                return self.send(json.dumps(data,ensure_ascii=False,allow_nan=False).encode())
            except (OSError,ValueError,TypeError,KeyError):
                return self.send(b'{"error":"invalid evolution archive"}',status=409)
        if self.path == "/api/factors":
            from factors.study import view
            try:
                return self.send(json.dumps(view(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,ValueError,TypeError,KeyError):
                return self.send(b'{"error":"invalid factor archive"}',status=409)
        if self.path == "/api/hub":
            try:
                return self.send(json.dumps(commands.view(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,TypeError,ValueError):
                return self.send(b'{"error":"invalid foundation archive"}',status=409)
        if self.path == "/api/study":
            try:
                return self.send(json.dumps(reports.view(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,ValueError,TypeError):
                return self.send(b'{"error":"invalid study archive"}',status=409)
        if self.path == "/api/lab":
            try:
                return self.send(json.dumps(lab.view(),ensure_ascii=False,allow_nan=False).encode())
            except (OSError,KeyError,ValueError,TypeError):
                return self.send(b'{"error":"invalid lab archive"}',status=409)
        if self.path == "/api/sources":
            return self.send(json.dumps(research_view.payload(),ensure_ascii=False,allow_nan=False).encode())
        if self.path == "/api/markets":
            data = coverage_report.collect()
            path = audit.RUNS/"replay.json"
            data["replay"] = json.loads(path.read_text()) if path.exists() else []
            return self.send(json.dumps(data, ensure_ascii=False, allow_nan=False).encode())
        if self.path == "/api/library":
            return self.send(json.dumps(library.collect(), ensure_ascii=False, allow_nan=False).encode())
        if self.path == "/api/discovery":
            batches = list(discovery.history())
            return self.send(json.dumps(dict(active=discovery.active(), batches=batches[:20],
                                             overall=discovery.overview(batches)),
                                        ensure_ascii=False).encode())
        if self.path == "/history":
            return self.send(json.dumps(list(history())).encode())
        match = re.fullmatch(f"/({KEY})/(report[.]html|review[.]zip|validation[.]zip)", self.path)
        if match:
            file = audit.RUNS / match[1] / match[2]
            if match[2] == "validation.zip":
                try:
                    data = library.complete_bundle(file.parent)
                except Exception:
                    return self.send_error(404)
                return self.send(data,"application/zip")
            if file.is_file():
                return self.send(file.read_bytes(), "text/html" if file.suffix == ".html" else "application/zip")
        self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.headers.get("Content-Type") != "application/json":
            return self.send_error(403)
        if self.path not in ("/demo", "/audit", "/api/discovery", "/api/sources"):
            return self.send_error(404)
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or not 1 <= int(size) <= 400000:
            return self.send_error(413)
        if not LOCK.acquire(blocking=False):
            return self.send(json.dumps({"error": "已有研究运行中"}).encode(), status=409)
        background = False
        try:
            self.connection.settimeout(15)
            data = json.loads(self.rfile.read(int(size)))
            if self.path == "/api/sources":
                if not isinstance(data,dict):
                    raise ValueError("请求格式错误")
                args=(data.get("kind"),data.get("limit"),data.get("reviews"),data.get("page",1))
                research.validate(*args)
                if discovery.active():
                    raise ValueError("已有自动研究任务运行中")
                threading.Thread(target=run_research,args=args,daemon=True).start()
                background=True
                return self.send(b'{"started":true}',status=202)
            if self.path == "/api/discovery" and isinstance(data, dict):
                args = (data.get("limit",30), data.get("models",5), data.get("page",1), data.get("universe","crypto"))
                discovery.validate_limits(*args)
                if discovery.active():
                    raise ValueError("已有自动发现任务运行中")
                threading.Thread(target=launch, args=args, daemon=True).start()
                background = True
                return self.send(b'{"started":true}', status=202)
            if not isinstance(data, dict) or not isinstance(data.get("article"), str):
                raise ValueError("文章格式错误")
            options = data.get("options", {})
            fresh = data.get("fresh", False)
            if type(fresh) is not bool:
                raise ValueError("重新提取选项无效")
            folder = audit.demo(options) if self.path == "/demo" else audit.run(data["article"], options, fresh=fresh)
            result = audit.outcome(folder)
            result.pop("report",None)
            code = 200
        except (OSError, subprocess.SubprocessError):
            result, code = {"error": "读取失败，请检查网络、Codex 登录和版本，或粘贴文章正文。"}, 502
        except (KeyError, TypeError, ValueError, RuntimeError) as error:
            result, code = {"error": str(error)}, 400
        finally:
            if not background:
                LOCK.release()
        self.send(json.dumps(result).encode(), status=code)


if __name__ == "__main__":
    import sys
    try:
        local = ThreadingHTTPServer(("127.0.0.1", 18791), Handler)
    except OSError:
        local = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    with local as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        if "--offline" not in sys.argv and monitor.LATEST.exists():
            threading.Thread(target=monitor.loop,daemon=True).start()
        if "--open" in sys.argv:
            webbrowser.open(url)
        server.serve_forever()
