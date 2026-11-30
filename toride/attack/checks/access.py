"""Broken access control / IDOR detection.

Given one account + anonymous (default) or two test accounts (from the site
profile), check:
  * object ids reachable by a user who should not see them (another user or
    anonymous), and
  * admin-looking paths reachable without the admin role.

Non-destructive: only GETs of a few low object ids; never writes or deletes.
"""
from __future__ import annotations

from urllib.parse import urlencode, urlsplit

from toride.core.result import Finding

NAME = "認可漏れ / IDOR"
CLASS = "access"

_ID_PARAMS = {"id", "uid", "user", "userid", "account", "no", "num", "pid", "oid", "note"}


def _looks_denied(status, txt):
    if status in (401, 403):
        return True
    low = txt.lower()
    return any(s in low for s in ("403", "401", "forbidden", "unauthor",
                                  "ログイン", "login", "権限"))


def _fetch(client, url, param, value, cookie):
    full = url + "?" + urlencode({param: value})
    headers = {"Cookie": cookie} if cookie else None
    return client.get(full, headers=headers)


def run(client, base_url, endpoints, ctx):
    findings: list[Finding] = []
    n = 0
    sessions = ctx.get("sessions") or {}      # name -> cookie
    # ---- IDOR on id-bearing endpoints ----------------------------------
    for ep in endpoints:
        id_params = [p for p in ep.params if p.lower() in _ID_PARAMS]
        for param in id_params:
            # Anonymous: can an unauthenticated client read several objects?
            got = []
            for val in ("1", "2", "3"):
                r = _fetch(client, ep.url, param, val, cookie=None)
                if r.status == 200 and not _looks_denied(r.status, r.text()):
                    got.append((val, r.text()))
            distinct = {t for _v, t in got}
            if len(got) >= 2 and len(distinct) >= 2:
                n += 1
                findings.append(Finding(
                    id=f"ATTACK-AUTHZ-{n:03d}",
                    severity="high",
                    title=f"認可漏れ/IDOR の疑い: {ep.method} {ep.url} ({param})",
                    detail=(f"未認証の状態で複数のオブジェクト（{param}=1,2,3）が"
                            "それぞれ 200 で異なる内容を返しました。所有者/認証の確認が"
                            "行われていない可能性があります。"),
                    fix=("オブジェクト取得時に必ず「現在のユーザがそのオブジェクトの"
                         "所有者か（またはアクセス権を持つか）」をサーバ側で検査する。"
                         "推測可能な連番 ID だけに依存しない。未認証アクセスは 401/403 で拒否。"),
                    location=f"{ep.url}?{param}=",
                ))
                continue
            # Two accounts: A's object fetched with B's session.
            if len(sessions) >= 2:
                names = list(sessions)
                a, b = names[0], names[1]
                ra = _fetch(client, ep.url, param, "1", cookie=sessions[a])
                rb = _fetch(client, ep.url, param, "1", cookie=sessions[b])
                if (ra.status == 200 and rb.status == 200
                        and ra.text() == rb.text()
                        and not _looks_denied(rb.status, rb.text())):
                    n += 1
                    findings.append(Finding(
                        id=f"ATTACK-AUTHZ-{n:03d}",
                        severity="high",
                        title=f"水平権限昇格/IDOR: {ep.method} {ep.url} ({param})",
                        detail=(f"ユーザ {a} のオブジェクトを {b} のセッションでも同じ内容で"
                                "取得できました。"),
                        fix="所有者チェックをサーバ側で必須にする。",
                        location=f"{ep.url}?{param}=",
                    ))

    # ---- admin-looking paths reachable without role --------------------
    admin_paths = set(ctx.get("admin_paths") or [])
    for ep in endpoints:
        path = urlsplit(ep.url).path
        if "admin" in path.lower():
            admin_paths.add(ep.url)
    for url in sorted(admin_paths):
        r = client.get(url)   # no cookie = anonymous
        if r.status == 200 and not _looks_denied(r.status, r.text()):
            n += 1
            findings.append(Finding(
                id=f"ATTACK-AUTHZ-{n:03d}",
                severity="high",
                title=f"管理用パスが無認可で到達可能: {url}",
                detail="管理者向けに見えるパスが、ログイン/ロールなしで 200 を返しました。",
                fix=("管理機能はサーバ側でロール（権限）を検査してから表示する。"
                     "未認証/非管理者は 403 で拒否する。"),
                location=url,
            ))
    return findings
