"""Reflected XSS detection: a unique harmless marker reflected unescaped in an
HTML context. No script execution is needed or performed."""
from __future__ import annotations

from toride.attack.checks._common import send
from toride.core.result import Finding

NAME = "反射型 XSS"
CLASS = "xss"

# A marker that, if reflected verbatim, proves the response did not escape "<>.
MARKER = "trdx<q>\"'9z1"
RAW_UNESCAPED = "<q>"            # the dangerous substring in raw form
ESCAPED = "&lt;q&gt;"


def run(client, base_url, endpoints, ctx):
    findings: list[Finding] = []
    n = 0
    cookie = ctx.get("cookie")
    for ep in endpoints:
        ctype_html = True
        for param in sorted(ep.params):
            resp = send(client, ep, param, MARKER, cookie=cookie)
            ct = (resp.header("Content-Type") or "").lower()
            if "html" not in ct:
                continue
            body = resp.text()
            if RAW_UNESCAPED in body and MARKER in body and ESCAPED not in body:
                n += 1
                findings.append(Finding(
                    id=f"ATTACK-XSS-{n:03d}",
                    severity="high",
                    title=f"反射型 XSS の疑い: {ep.method} {ep.url} パラメータ {param}",
                    detail=(f"無害なマーカー {MARKER!r} が HTML 中にエスケープされず "
                            f"{RAW_UNESCAPED!r} のまま反射されました（スクリプト実行は試していません）。"),
                    fix=("出力時に必ずエスケープする（HTML 文脈では html.escape 等、"
                         "属性・JS・URL 文脈ではそれぞれの文脈に応じたエスケープ）。"
                         "テンプレートエンジンの自動エスケープを有効にし、"
                         "Content-Security-Policy も併用する。"),
                    location=f"{ep.url}?{param}=",
                ))
    return findings
