"""Ties the crawler and checks together into a scan, recording every response
so passive checks and open-redirect detection can reuse the evidence."""
from __future__ import annotations

from dataclasses import dataclass, field

from toride.attack import crawler
from toride.attack.checks import ALL_CHECKS
from toride.attack.guard import (DEFAULT_MAX_REQUESTS, DEFAULT_RATE, DEFAULT_TIMEOUT,
                                 GateError, LoopbackClient, PrivateAllow,
                                 RequestCapError, Response,
                                 redirect_leaves_loopback, validate)
from toride.core.result import Finding


class RecordingClient(LoopbackClient):
    """A LoopbackClient that keeps every response and observed Set-Cookie."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.seen: list[Response] = []
        self.cookie_headers: list[str] = []

    def request(self, method, url, **kw):
        resp = super().request(method, url, **kw)
        self.seen.append(resp)
        sc = resp.header("Set-Cookie")
        if sc:
            self.cookie_headers.append(sc)
        return resp


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    endpoints: list = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def scan(base_url: str, *, profile: dict | None = None,
         login_url: str | None = None, user: str | None = None,
         password: str | None = None, max_requests: int = DEFAULT_MAX_REQUESTS,
         rate: float = DEFAULT_RATE, timeout: float = DEFAULT_TIMEOUT,
         allow_private: PrivateAllow | None = None,
         max_depth: int = 2, max_pages: int = 40,
         sqli_post_boolean: bool = False) -> ScanResult:
    profile = profile or {}
    client = RecordingClient(max_requests=max_requests, rate=rate, timeout=timeout,
                             allow_private=allow_private)

    # ---- login / sessions from profile or command line ----------------
    sessions: dict[str, str] = {}
    cookie: str | None = None
    login_targets = []
    if login_url and user and password:
        fields = {"name": user, "pw": password}
        login_targets.append((user, login_url, fields))
    for acct in profile.get("accounts", []):
        lu = acct.get("login_url") or login_url
        if lu and acct.get("fields"):
            login_targets.append((acct.get("name", "acct"), lu, acct["fields"]))
    for name, lu, fields in login_targets:
        try:
            c = crawler.login(client, lu, fields)
            if c:
                sessions[name] = c
                cookie = cookie or c
        except GateError:
            pass

    # ---- crawl ---------------------------------------------------------
    base_resp = client.get(base_url)
    endpoints = crawler.crawl(client, base_url, max_depth=max_depth, max_pages=max_pages)
    # Seed endpoints from the profile.
    skipped: list[Finding] = []
    for ep in profile.get("endpoints", []):
        try:   # same gate (and same proven ip:port) as everything else
            validate(ep["url"], allow_private=allow_private)
        except GateError as exc:
            skipped.append(Finding(
                id="ATTACK-SKIP-PROFILE", severity="info",
                title=f"プロファイルのエンドポイントを拒否: {ep.get('url')!r}",
                detail=str(exc), fix="loopback（または証明済みの ip:port）の URL だけを書く。",
                location=str(ep.get("url"))))
            continue
        endpoints.append(crawler.Endpoint(
            url=ep["url"], method=ep.get("method", "GET"),
            params=set(ep.get("params", [])), form=ep.get("form", False)))

    ctx = {
        "cookie": cookie,
        "sessions": sessions,
        "seen_responses": client.seen,
        "cookie_headers": client.cookie_headers,
        "base_response": base_resp,
        "admin_paths": profile.get("admin_paths", []),
        "traversal_canary": profile.get("traversal_canary"),
        "sqli_post_boolean": bool(sqli_post_boolean),
    }

    findings: list[Finding] = list(skipped)
    for check in ALL_CHECKS:
        try:
            findings.extend(check.run(client, base_url, endpoints, ctx))
        except RequestCapError as exc:
            findings.append(Finding(
                id="ATTACK-CAP", severity="info",
                title="リクエスト上限に達したためスキャンを打ち切り",
                detail=f"{exc}（{check.NAME} の途中。以降のチェックは未実施）",
                fix="--max-requests を増やして再実行する。", location=base_url))
            break
        except Exception as exc:  # a broken check must not abort the scan
            findings.append(Finding(
                id=f"ATTACK-ERR-{check.CLASS}", severity="info",
                title=f"チェック {check.NAME} が例外で停止",
                detail=str(exc), fix="(内部エラー)", location=base_url))

    # ---- open redirect: redirects were recorded, never followed --------
    n = 0
    for src, loc in client.redirects_seen:
        if redirect_leaves_loopback(loc, src, allow_private=allow_private):
            n += 1
            findings.append(Finding(
                id=f"ATTACK-OPENREDIR-{n:03d}", severity="medium",
                title=f"オープンリダイレクト（外部へ）: {src}",
                detail=f"{src} が loopback 外 {loc!r} へのリダイレクトを返しました"
                       "（toride は追従していません）。",
                fix="リダイレクト先を許可リストで検証し、外部 URL への誘導を禁止する。",
                location=src))

    metrics = {
        "requests": client.count,
        "endpoints": len(endpoints),
        "findings": len(findings),
        "high": sum(1 for f in findings if f.severity == "high"),
        "medium": sum(1 for f in findings if f.severity == "medium"),
    }
    return ScanResult(findings=findings, endpoints=endpoints, metrics=metrics)
