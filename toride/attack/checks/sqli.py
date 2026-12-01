"""SQL injection detection: error-based + boolean-based differential.

Non-destructive: no stacked queries, no UNION data extraction, no time-based
payloads. POST endpoints get only the single-quote error probe by default (a
boolean always-true probe could reach an UPDATE/DELETE); boolean probes are
sent to GET endpoints only unless explicitly opted in. Evidence is either a database error surfaced
by a broken-syntax probe, or a true/false differential that a literal value does
not produce.
"""
from __future__ import annotations

import re

from toride.attack.checks._common import send
from toride.core.result import Finding

NAME = "SQL インジェクション"
CLASS = "sqli"

_ERR = re.compile(
    r"(sqlite3\.|OperationalError|unrecognized token|near \"|syntax error|"
    r"SQLException|SQLSTATE|ORA-\d|mysql_fetch|psycopg2|near line|"
    r"you have an error in your sql)",
    re.I,
)


def run(client, base_url, endpoints, ctx):
    findings: list[Finding] = []
    n = 0
    for ep in endpoints:
        for param in sorted(ep.params):
            n_local = _probe(client, ep, param, ctx)
            if n_local:
                n += 1
                findings.append(n_local(n))
    return findings


def _probe(client, ep, param, ctx):
    cookie = ctx.get("cookie")
    # Baseline with a benign literal.
    base = send(client, ep, param, "toridez", cookie=cookie)
    base_txt = base.text()

    # 1) Error-based: an unbalanced quote should trigger a DB error if the value
    #    is concatenated into SQL.
    broken = send(client, ep, param, "toridez'", cookie=cookie)
    broken_txt = broken.text()
    error_hit = _ERR.search(broken_txt) and not _ERR.search(base_txt)

    # 2) Boolean-based differential — GET only by default. A POST form may
    #    feed an UPDATE/DELETE, where an always-true condition could change
    #    data; POST boolean probing needs the explicit opt-in
    #    ctx["sqli_post_boolean"] (--sqli-post-boolean).
    bool_hit = False
    if ep.method == "GET" or ctx.get("sqli_post_boolean"):
        t = send(client, ep, param, "toridez' OR '1'='1", cookie=cookie).text()
        f = send(client, ep, param, "toridez' OR '1'='2", cookie=cookie).text()
        # Injectable if TRUE differs from FALSE, and FALSE stays close to the
        # literal baseline (i.e. the OR really changed the result set).
        bool_hit = (t != f) and (len(t) > len(f)) and (abs(len(f) - len(base_txt)) <
                                                       max(1, len(base_txt)))

    if not (error_hit or bool_hit):
        return None

    how = []
    if error_hit:
        how.append("壊れたクォートで DB エラーが露出")
    if bool_hit:
        how.append("'1'='1 と '1'='2 で応答が変化（真偽差分）")
    evidence = "; ".join(how)

    def make(idx):
        return Finding(
            id=f"ATTACK-SQLI-{idx:03d}",
            severity="high",
            title=f"SQL インジェクションの疑い: {ep.method} {ep.url} パラメータ {param}",
            detail=(f"根拠: {evidence}。検出は最小限の SELECT 形プローブのみで、"
                    f"データ抽出・スタッククエリ・時間ベース攻撃は行っていません。"),
            fix=("入力を文字列連結で SQL に入れない。プレースホルダ（パラメータ化クエリ）"
                 "を使い、値はバインドする。例: cursor.execute('... WHERE x = ?', (v,))。"
                 "ORM 使用時も生 SQL 連結を避ける。"),
            location=f"{ep.url}?{param}=",
        )
    return make
