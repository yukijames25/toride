"""Cheap passive checks: missing security headers, insecure cookies, verbose
stack traces, directory listing. These never send attack payloads; they only
inspect responses already gathered during the scan plus the base page."""
from __future__ import annotations

from toride.core.result import Finding

NAME = "受動チェック（ヘッダ・Cookie・情報漏れ）"
CLASS = "passive"

_HEADER_CHECKS = [
    ("Content-Security-Policy", "low", "CSP",
     "Content-Security-Policy を設定し、スクリプト等の読み込み元を限定する。"),
    ("X-Content-Type-Options", "low", "X-Content-Type-Options",
     "X-Content-Type-Options: nosniff を設定して MIME スニッフィングを防ぐ。"),
    ("X-Frame-Options", "low", "X-Frame-Options/frame-ancestors",
     "X-Frame-Options: DENY か CSP frame-ancestors でクリックジャッキングを防ぐ。"),
]


def run(client, base_url, endpoints, ctx):
    findings: list[Finding] = []
    n = 0

    def nid(prefix):
        nonlocal n
        n += 1
        return f"ATTACK-PASV-{n:03d}"

    base = ctx.get("base_response") or client.get(base_url)
    frame_ok = (base.header("X-Frame-Options") or
                ("frame-ancestors" in (base.header("Content-Security-Policy") or "")))
    for header, sev, label, fix in _HEADER_CHECKS:
        present = base.header(header)
        if header == "X-Frame-Options":
            present = present or frame_ok
        if not present:
            findings.append(Finding(
                id=nid("hdr"), severity=sev,
                title=f"セキュリティヘッダ欠如: {label}",
                detail=f"{base_url} の応答に {label} がありません。",
                fix=fix, location=base_url))

    # Insecure cookies.
    for raw in ctx.get("cookie_headers", []):
        low = raw.lower()
        if "httponly" not in low:
            findings.append(Finding(
                id=nid("ck"), severity="medium",
                title="Cookie に HttpOnly がない",
                detail=f"Set-Cookie: {raw.split(';')[0]} … に HttpOnly がありません。",
                fix="セッション Cookie には HttpOnly を付け、JS から読めないようにする。",
                location=base_url))
        if "samesite" not in low:
            findings.append(Finding(
                id=nid("ck"), severity="low",
                title="Cookie に SameSite がない",
                detail=f"Set-Cookie: {raw.split(';')[0]} … に SameSite がありません。",
                fix="Cookie に SameSite=Lax（または Strict）を付け、CSRF を緩和する。",
                location=base_url))

    # Verbose stack traces / directory listing in gathered responses.
    seen = ctx.get("seen_responses", [])
    trace_flagged = dir_flagged = False
    for resp in seen:
        txt = resp.text(50000)
        if not trace_flagged and ("Traceback (most recent call last)" in txt
                                  or "Exception" in txt and "<pre>" in txt
                                  or "SQLException" in txt):
            trace_flagged = True
            findings.append(Finding(
                id=nid("err"), severity="medium",
                title="詳細なスタックトレース/内部エラーの露出",
                detail=f"{resp.url} がスタックトレースや内部エラー詳細を返しました。",
                fix="本番では詳細なエラーを表示せず、汎用のエラーページとログ記録に分離する。",
                location=resp.url))
        if not dir_flagged and "Index of /" in txt:
            dir_flagged = True
            findings.append(Finding(
                id=nid("dir"), severity="medium",
                title="ディレクトリ一覧の露出",
                detail=f"{resp.url} がディレクトリ一覧を返しました。",
                fix="ディレクトリ一覧（autoindex）を無効にする。",
                location=resp.url))
    return findings
