"""Fetch public HTTPS pages, pinning a public address on every redirect."""
import ipaddress
import re
import socket
import subprocess
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocked = []
        self.parts = []
        self.main = []
        self.content = []
        self.inside = set()

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "svg", "nav", "footer", "noscript", "form", "aside"):
            self.blocked.append(tag)
        if tag in ("main", "article"):
            self.inside.add(tag)
        if tag in ("br", "li", "tr", "p", "pre", "h1", "h2", "h3", "div"):
            self.handle_data("\n")

    def handle_endtag(self, tag):
        if self.blocked and tag == self.blocked[-1]:
            self.blocked.pop()
        self.inside.discard(tag)
        if tag in ("td", "th"):
            self.handle_data(" ")

    def handle_data(self, data):
        if self.blocked:
            return
        self.parts.append(data)
        if "main" in self.inside:
            self.main.append(data)
        if "article" in self.inside:
            self.content.append(data)

    def text(self):
        for parts in (self.content, self.main, self.parts):
            text = re.sub(r"\n\s*\n", "\n", "".join(parts)).strip()
            if len(text) >= 300:
                return text
        raise ValueError("网页正文不足，请粘贴原文")


def public_article(url):
    for _ in range(5):
        parts = urlsplit(url)
        host = (parts.hostname or "").encode("idna").decode()
        if (parts.scheme not in ("https", "http") or parts.port not in (None, 443)
                or parts.username is not None or not re.fullmatch(r"[a-zA-Z0-9.-]+", host)):
            raise ValueError("请使用公开 HTTPS 文章地址")
        addresses = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
        ip = ipaddress.ip_address(addresses[0][4][0])
        # Some desktop proxies synthesize RFC 2544 addresses for DNS names.
        proxy_name = (ip in ipaddress.ip_network("198.18.0.0/15")
                      and re.fullmatch(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", host)
                      and not host.lower().endswith((".internal", ".local", ".localhost", ".lan")))
        if (not ip.is_global and not proxy_name) or ip.is_multicast:
            raise ValueError("仅可读取公网网页")
        url = urlunsplit(("https", host, parts.path, parts.query, ""))
        data = subprocess.check_output([
            "curl", "-q", "--silent", "--fail", "--globoff", "--noproxy", "*",
            "--max-time", "25", "--max-filesize", "5000000", "--proto", "=https",
            "--resolve", f"{host}:443:{ip}", "--write-out",
            "\n%{http_code}\n%{content_type}\n%{redirect_url}", url
        ], timeout=30)
        body, status, mime, redirect = data.rsplit(b"\n", 3)
        if redirect:
            url = urljoin(url, redirect.decode())
            continue
        if status != b"200" or len(body) > 5000000:
            raise ValueError("网页不可读，请粘贴正文")
        text = body.decode("utf-8", "replace")
        if mime.startswith((b"text/plain", b"text/markdown")):
            return url, text.strip()
        if not mime.startswith(b"text/html"):
            raise ValueError("暂支持 HTML、Markdown 和纯文本")
        parser = Article()
        parser.feed(text)
        return url, parser.text()
    raise ValueError("重定向过多，请粘贴正文")
