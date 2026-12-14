"""Local-only research UI."""
import json
import re
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import audit
from market import BASE

LOCK = threading.Lock()
STATIC = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/example": ("examples/article.txt", "text/plain")}
KEY = r"\d{8}-\d{6}-[a-f0-9]{8}"


def status(results):
    labels = list(dict.fromkeys(r.get("status", "旧版记录") for r in results))
    return " · ".join(labels) or "仅审阅"


def history():
    for path in sorted(audit.RUNS.glob("*/manifest.json"), reverse=True):
        if not re.fullmatch(KEY, path.parent.name):
            continue
        info = json.loads(path.read_text())
        results = json.loads((path.parent/"results.json").read_text())
        title = " · ".join(r["rule"]["name"] for r in results) or "无可回测规则"
        yield dict(id=path.parent.name, created=info["created"], parser=info["parser"],
                   title=info.get("title") or title, status=status(results),
                   closed=sum(1 for r in results if r.get("results") and r["results"]["base"][0]["trades"]),
                   calculated=sum(1 for r in results if r.get("results")),
                   scored=sum(1 for r in results if r.get("score",{}).get("points") is not None))


class Handler(BaseHTTPRequestHandler):
    def send(self, content, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if kind == "application/zip":
            self.send_header("Content-Disposition", f'attachment; filename="review-{self.path.split("/")[1]}.zip"')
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
            return self.send((BASE/file).read_bytes(), kind)
        if self.path == "/history":
            return self.send(json.dumps(list(history())).encode())
        match = re.fullmatch(f"/({KEY})/(report[.]html|review[.]zip)", self.path)
        if match:
            file = audit.RUNS / match[1] / match[2]
            if file.is_file():
                return self.send(file.read_bytes(), "text/html" if file.suffix == ".html" else "application/zip")
        self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.headers.get("Content-Type") != "application/json":
            return self.send_error(403)
        if self.path not in ("/demo", "/audit"):
            return self.send_error(404)
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or not 1 <= int(size) <= 400000:
            return self.send_error(413)
        if not LOCK.acquire(blocking=False):
            return self.send(json.dumps({"error": "已有研究运行中"}).encode(), status=409)
        try:
            self.connection.settimeout(15)
            data = json.loads(self.rfile.read(int(size)))
            if not isinstance(data, dict) or not isinstance(data.get("article"), str):
                raise ValueError("文章格式错误")
            options = data.get("options", {})
            fresh = data.get("fresh", False)
            if type(fresh) is not bool:
                raise ValueError("重新提取选项无效")
            folder = audit.demo(options) if self.path == "/demo" else audit.run(data["article"], options, fresh=fresh)
            result = {"id": folder.name, "status": status(json.loads((folder/"results.json").read_text())),
                      "parser": json.loads((folder/"manifest.json").read_text())["parser"]}
            code = 200
        except (OSError, subprocess.SubprocessError):
            result, code = {"error": "读取失败，请检查网络、Codex 登录和版本，或粘贴文章正文。"}, 502
        except (KeyError, TypeError, ValueError, RuntimeError) as error:
            result, code = {"error": str(error)}, 400
        finally:
            LOCK.release()
        self.send(json.dumps(result).encode(), status=code)


if __name__ == "__main__":
    import sys
    try:
        local = ThreadingHTTPServer(("127.0.0.1", 18767), Handler)
    except OSError:
        local = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    with local as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        if "--open" in sys.argv:
            webbrowser.open(url)
        server.serve_forever()
