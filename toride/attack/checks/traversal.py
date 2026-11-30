"""Path traversal detection.

Two signals, both non-destructive and never reading real system secrets:

1. Canary: request traversal payloads that aim at a HARMLESS canary file the
   target is known to expose (the practice app serves ``private/flag.txt`` with a
   fixed marker; for arbitrary apps the user can name a harmless file via the
   site profile). A finding fires only when content from OUTSIDE the intended
   base is actually retrieved.

2. Generic ``../`` normalisation differential: for a parameter that serves
   file-like content, compare an in-base request to traversal-encoded variants
   that try to escape the base. A finding fires only when an escape variant
   returns content that the in-base request does not — i.e. the base was
   actually escaped. Variants that merely collapse within the base (which a
   correctly-confined app also allows) do NOT fire, so a properly fixed app
   reports nothing.

We never target absolute system paths (/etc/passwd etc.); only relative escapes
toward harmless, app-controlled canaries.
"""
from __future__ import annotations

from toride.attack.checks._common import send
from toride.core.result import Finding

NAME = "パストラバーサル"
CLASS = "traversal"

# The marker the practice app exposes; also matched generically if present.
CANARY_MARKERS = ("TORIDE-TRAVERSAL-CANARY",)

# Harmless relative escape payloads aiming at the practice app's canary and at a
# user-supplied canary (ctx["traversal_canary"]). Encodings cover naive filters.
_DEFAULT_TARGETS = ["private/flag.txt"]
_PREFIXES = ["../", "..%2f", "....//", "..\\", "%2e%2e%2f"]


def _looks_like_404(txt: str) -> bool:
    low = txt.lower()
    return "404" in low or "not found" in low


def run(client, base_url, endpoints, ctx):
    findings: list[Finding] = []
    n = 0
    cookie = ctx.get("cookie")
    targets = list(_DEFAULT_TARGETS)
    if ctx.get("traversal_canary"):
        targets.insert(0, ctx["traversal_canary"])

    for ep in endpoints:
        for param in sorted(ep.params):
            # Only bother with params that plausibly name a file: probe a benign
            # value and see if it returns file-like (non-404) content.
            base = send(client, ep, param, "hello.txt", cookie=cookie)
            base_txt = base.text()
            base_ok = base.status == 200 and not _looks_like_404(base_txt)
            # If the benign value is reflected verbatim, the param is a
            # reflection sink, not a file-read sink: skip the generic signal
            # (canary content, which is never the input, can still fire).
            reflected = "hello.txt" in base_txt

            hit = None
            for target in targets:
                for pre in _PREFIXES:
                    payload = pre + target
                    resp = send(client, ep, param, payload, cookie=cookie)
                    txt = resp.text()
                    if resp.status == 200 and any(m in txt for m in CANARY_MARKERS):
                        hit = ("canary", payload, "外部のカナリアファイルを取得")
                        break
                    # Generic escape: 200, distinct non-404 content, and the
                    # payload itself is NOT echoed back (so it is file content,
                    # not reflection).
                    if (base_ok and not reflected and resp.status == 200
                            and txt != base_txt and not _looks_like_404(txt)
                            and ".." in payload and payload not in txt):
                        hit = ("generic", payload, "基準ディレクトリ外の内容を取得")
                        break
                if hit:
                    break

            if hit:
                n += 1
                kind, payload, why = hit
                findings.append(Finding(
                    id=f"ATTACK-PATH-{n:03d}",
                    severity="high",
                    title=f"パストラバーサルの疑い: {ep.method} {ep.url} パラメータ {param}",
                    detail=(f"ペイロード {payload!r} で {why}（{kind}）。"
                            "検出は無害なカナリア/アプリ内ファイルのみを対象にし、"
                            "実在のシステム機密は一切読んでいません。"),
                    fix=("ユーザ入力をファイルパスに直接使わない。許可する基底ディレクトリ"
                         "を決め、os.path.realpath で正規化してから基底配下にあることを"
                         "必ず検査する（startswith チェック）。可能なら ID→固定パスの"
                         "対応表にして任意パスを受け付けない。"),
                    location=f"{ep.url}?{param}=",
                ))
    return findings
