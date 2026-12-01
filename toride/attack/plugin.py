"""Plugin D (contract 5): attack tests against your OWN local app (loopback only).

    toride attack http://127.0.0.1:8000 [--profile site.json]
                  [--login-url URL --user U --password P] [--max-requests N]
    toride attack --demo

--demo starts the bundled practice app twice (vulnerable + fixed) on ephemeral
loopback ports, scans both, and shows the contrast.
"""
from __future__ import annotations

import json
import threading

from toride.attack import guard, scanner
from toride.attack.practice_app import CANARY, make_server
from toride.core.result import Finding, PluginResult, Table

NAME = "attack"
HELP = "自分のローカルアプリへの攻撃テスト（loopback 限定）"

NOTHING_FOUND = "既知パターンでは見つからなかった（脆弱性ゼロの証明ではない）"
_CLASSES = {"sqli": "SQLi", "xss": "XSS", "traversal": "パストラバーサル",
            "access": "認可漏れ/IDOR"}


def add_arguments(parser) -> None:
    parser.add_argument("target", nargs="?", default=None,
                        help="対象 URL（例 http://127.0.0.1:8000）。--demo 指定時は不要")
    parser.add_argument("--profile", help="サイトプロファイル JSON（ログイン情報・追加エンドポイント）")
    parser.add_argument("--login-url", help="ログインフォームの URL")
    parser.add_argument("--user", help="ログインユーザ名")
    parser.add_argument("--password", help="ログインパスワード")
    parser.add_argument("--max-requests", type=int, default=guard.DEFAULT_MAX_REQUESTS,
                        help="総リクエスト上限")
    parser.add_argument("--rate", type=float, default=guard.DEFAULT_RATE,
                        help="1 秒あたりの最大リクエスト数（既定 20）")
    parser.add_argument("--max-depth", type=int, default=2, help="クロール深さ")
    parser.add_argument("--max-pages", type=int, default=40, help="クロール最大ページ数")
    parser.add_argument("--allow-private", metavar="IP",
                        help="RFC1918 の自分のコンテナを対象に加える（所有証明が必要）")
    parser.add_argument("--proof-token", help="--allow-private の所有証明トークン")
    parser.add_argument("--sqli-post-boolean", action="store_true",
                        help="POST フォームにも SQLi の真偽プローブ（' OR '1'='1）を送る。"
                             "UPDATE/DELETE に届くとデータが変わる恐れがあるため既定はオフ")
    parser.add_argument("--demo", action="store_true",
                        help="練習用アプリ（脆弱版/修正版）を起動して両方を自動スキャン")


def _findings_table(findings) -> Table:
    rows = [[f.id, f.severity, f.title, f.location] for f in findings]
    return Table("検出一覧", ["id", "severity", "title", "location"], rows)


def _summarize(findings) -> tuple[bool, str, dict]:
    by_class: dict[str, int] = {}
    for f in findings:
        for cls in _CLASSES:
            if f.id.startswith(f"ATTACK-{ _prefix(cls) }"):
                by_class[cls] = by_class.get(cls, 0) + 1
    high = sum(1 for f in findings if f.severity == "high")
    medium = sum(1 for f in findings if f.severity == "medium")
    metrics = {"high": high, "medium": medium,
               "classes_found": sorted(by_class)}
    if high == 0 and medium == 0:
        summary = NOTHING_FOUND
    else:
        parts = [f"{_CLASSES[c]}×{n}" for c, n in sorted(by_class.items())]
        summary = (f"high {high} / medium {medium} 件。"
                   + ("検出: " + ", ".join(parts) if parts else ""))
    return (high == 0 and medium == 0), summary, metrics


def _prefix(cls: str) -> str:
    return {"sqli": "SQLI", "xss": "XSS", "traversal": "PATH",
            "access": "AUTHZ"}[cls]


def _scan_to_result(target, title, **kw) -> PluginResult:
    res = scanner.scan(target, **kw)
    ok, summary, extra = _summarize(res.findings)
    ep_rows = [[e.method, e.url, ",".join(sorted(e.params))] for e in res.endpoints]
    tables = [_findings_table(res.findings),
              Table("発見したエンドポイント", ["method", "url", "params"], ep_rows)]
    metrics = dict(res.metrics)
    metrics.update(extra)
    return PluginResult(plugin="attack", title=title, target=target, ok=ok,
                        summary=summary, metrics=metrics, findings=res.findings,
                        tables=tables)


def _run_demo() -> list[PluginResult]:
    results = []
    contrast_rows = []
    for fixed, label in ((False, "脆弱版"), (True, "修正版")):
        httpd = make_server(fixed=fixed, port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            target = f"http://127.0.0.1:{port}/"
            r = _scan_to_result(
                target, f"練習用アプリ（{label}）のスキャン",
                login_url=f"{target}login", user="alice", password="alicepw",
                rate=0)
            r.metrics["mode"] = label
            results.append(r)
            contrast_rows.append([label, r.metrics.get("high", 0),
                                  r.metrics.get("medium", 0), r.summary])
        finally:
            httpd.shutdown()
            httpd.server_close()
    # Attach the contrast table to the first result for the HTML report.
    results[0].tables.insert(0, Table(
        "脆弱版 vs 修正版 の対比", ["mode", "high", "medium", "summary"], contrast_rows,
        note=f"練習用アプリのカナリア: {CANARY}"))
    return results


def _proof_flow(args) -> guard.PrivateAllow | None:
    ip = args.allow_private
    if not ip:
        return None
    if not guard.is_rfc1918(ip):
        raise SystemExit(f"--allow-private は RFC1918 のみ対象: {ip}")
    # Infer port from target.
    from urllib.parse import urlsplit
    sp = urlsplit(args.target or "")
    port = sp.port or (443 if sp.scheme == "https" else 80)
    scheme = sp.scheme or "http"
    if sp.hostname != ip:
        raise SystemExit(f"--allow-private の IP は対象 URL のホストと同じにしてください: {ip}")
    if not args.proof_token:
        token = guard.issue_proof_token(ip, port)
        raise SystemExit(
            "所有証明が必要です。次のトークンを対象に配置してから再実行してください:\n"
            f"  トークン: {token}\n"
            f"  配置先 : {scheme}://{ip}:{port}{guard.PROOF_PATH}"
            "（本文はトークンだけ。許可されるのはこの ip:port のみ）\n"
            f"  再実行 : toride attack {args.target} --allow-private {ip} "
            f"--proof-token {token}")
    allow = guard.verify_proof_of_control(ip, port, args.proof_token, scheme=scheme)
    return allow


def run(args) -> PluginResult | list[PluginResult]:
    if args.demo:
        return _run_demo()
    if not args.target:
        raise SystemExit("対象 URL を指定してください（または --demo）")

    allow_private = _proof_flow(args)
    # Fail closed: validate before anything else.
    guard.validate(args.target, allow_private=allow_private)

    profile = None
    if args.profile:
        with open(args.profile, encoding="utf-8") as fh:
            profile = json.load(fh)

    return _scan_to_result(
        args.target, "ローカルアプリの攻撃テスト",
        profile=profile, login_url=args.login_url, user=args.user,
        password=args.password, max_requests=args.max_requests, rate=args.rate,
        max_depth=args.max_depth, max_pages=args.max_pages,
        allow_private=allow_private,
        sqli_post_boolean=getattr(args, "sqli_post_boolean", False))
