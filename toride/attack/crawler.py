"""A small same-origin crawler: discovers links and forms, caps depth and pages,
and runs every URL through the loopback gate (via the client). Used to find
endpoints and parameters to test. Supports an optional logged-in session.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urljoin, urlsplit

from toride.attack.guard import GateError, LoopbackClient, validate


@dataclass
class Endpoint:
    url: str                       # URL without query
    method: str = "GET"
    params: set[str] = field(default_factory=set)   # query/form field names
    form: bool = False

    def key(self) -> tuple:
        return (self.method, self.url, tuple(sorted(self.params)))


class _LinkFormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []
        self.forms: list[dict] = []
        self._cur = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "form":
            self._cur = {"action": a.get("action", ""),
                         "method": (a.get("method") or "GET").upper(),
                         "fields": []}
        elif tag in ("input", "textarea", "select") and self._cur is not None:
            if a.get("name"):
                self._cur["fields"].append(a["name"])

    def handle_endtag(self, tag):
        if tag == "form" and self._cur is not None:
            self.forms.append(self._cur)
            self._cur = None


def _same_origin(a: str, b: str) -> bool:
    pa, pb = urlsplit(a), urlsplit(b)
    return (pa.scheme, pa.hostname, pa.port) == (pb.scheme, pb.hostname, pb.port)


def crawl(client: LoopbackClient, base_url: str, *, max_depth: int = 2,
          max_pages: int = 40) -> list[Endpoint]:
    """Breadth-first same-origin crawl. Returns discovered endpoints."""
    # Normalise base.
    validate(base_url, allow_private=client.allow_private)  # gate check up front
    seen_urls: set[str] = set()
    endpoints: dict[tuple, Endpoint] = {}
    queue: list[tuple[str, int]] = [(base_url, 0)]

    def add_endpoint(ep: Endpoint):
        existing = endpoints.get(ep.key())
        if existing:
            existing.params |= ep.params
        else:
            endpoints[ep.key()] = ep

    while queue and len(seen_urls) < max_pages:
        url, depth = queue.pop(0)
        split = urlsplit(url)
        bare = url.split("?", 1)[0]
        if url in seen_urls:
            continue
        seen_urls.add(url)

        # Record this URL's own query params as a GET endpoint.
        qs = dict(parse_qsl(split.query))
        if qs:
            add_endpoint(Endpoint(bare, "GET", set(qs.keys())))

        try:
            resp = client.get(url)
        except GateError:
            continue
        ctype = resp.header("Content-Type") or ""
        if "html" not in ctype.lower():
            continue
        parser = _LinkFormParser()
        try:
            parser.feed(resp.text())
        except Exception:
            pass

        for href in parser.links:
            nxt = urljoin(url, href)
            if not _same_origin(nxt, base_url):
                continue
            try:
                validate(nxt, allow_private=client.allow_private)
            except GateError:
                continue
            nsplit = urlsplit(nxt)
            nqs = dict(parse_qsl(nsplit.query))
            if nqs:
                add_endpoint(Endpoint(nxt.split("?", 1)[0], "GET", set(nqs.keys())))
            if depth < max_depth and nxt not in seen_urls:
                queue.append((nxt, depth + 1))

        for form in parser.forms:
            action = urljoin(url, form["action"] or url)
            if not _same_origin(action, base_url):
                continue
            try:
                validate(action, allow_private=client.allow_private)
            except GateError:
                continue
            add_endpoint(Endpoint(action.split("?", 1)[0], form["method"],
                                  set(form["fields"]), form=True))

    return list(endpoints.values())


def login(client: LoopbackClient, login_url: str, fields: dict[str, str]) -> str | None:
    """POST credentials to login_url; return the Set-Cookie value if any."""
    body = "&".join(f"{k}={v}" for k, v in fields.items())
    resp = client.post(login_url, body=body)
    cookie = resp.header("Set-Cookie")
    if cookie:
        return cookie.split(";", 1)[0]
    return None
