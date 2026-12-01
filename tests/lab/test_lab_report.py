"""ラボ報告 (report.html): 0 件・複数件・エスケープ・外部参照なし・決定的。"""
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

import pytest

from toride.core.result import Finding, PluginResult, Table
from toride.lab import report
from toride.lab.report import render, safe_relative_href, write_report

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CREATED = "2026-12-01T03:04:05+00:00"

XSS = '<script>alert("xss")</script>'
PAYLOADS = [
    XSS,
    '"><img src=x onerror=alert(1)>',
    "'><svg/onload=alert(1)>",
    "</style><script>alert(2)</script>",
    "</title><script src=https://evil.example/x.js></script>",
    '<a href="javascript:alert(3)">x</a>',
    "<!-- --><iframe src=http://evil.example/></iframe>",
    "&lt;already&gt; & ampersand",
]


class Collector(HTMLParser):
    """報告の HTML を実際にパースし、出てきたタグと属性を集める。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.attrs = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += [(tag, k, v) for k, v in attrs]

    def handle_data(self, data):
        self.text.append(data)


def parse(html_text):
    c = Collector()
    c.feed(html_text)
    c.close()
    return c


def sample_results():
    migrate = PluginResult(
        plugin="migrate", title="レガシー移行の検証", target="examples/payroll", ok=True,
        summary="12 本中 11 本で動作の一致を確認。", created=CREATED,
        metrics={"一致率": 0.9167, "プログラム数": 12, "完了": True, "内訳": {"python": 11, "java": 10}, "空": None},
        tables=[Table("入力の作り方ごとの検出数", ["方法", "ケース数", "検出"], [["ランダム", 1000, 3], ["境界値", 120, 5]],
                      note="種は固定")],
        artifacts={"差分ログ": "migrate/diff.log", "日本語 名前.txt": "out/結果 一覧.txt"})
    attack = PluginResult(
        plugin="attack", title="自分のアプリへの攻撃テスト", target="http://127.0.0.1:8000", ok=False,
        summary="既知パターンで 2 件の穴。", created="2026-12-01T03:10:00+00:00",
        findings=[
            Finding("ATTACK-INFO-001", "info", "サーバーのバナー", detail="Server: demo"),
            Finding("ATTACK-XSS-001", "high", "反射型 XSS", detail="証拠: " + XSS, fix="出力時にエスケープする",
                    location="/search?q="),
            Finding("ATTACK-SQLI-001", "high", "SQL インジェクション", detail="' OR '1'='1", fix="プレースホルダーを使う"),
            Finding("ATTACK-HDR-001", "low", "セキュリティヘッダーなし"),
            Finding("ATTACK-TRAV-001", "medium", "パストラバーサル", detail="../../etc/passwd"),
        ])
    shield = PluginResult(plugin="shield", title="個人のセキュリティ点検", ok=True, created=CREATED,
                          metrics={"総合スコア": 82})
    return [attack, migrate, shield]


def save_all(results, run_dir):
    for i, r in enumerate(results):
        r.save(str(run_dir), f"{r.plugin}-{i}")


# --------------------------------------------------------------------------- 0 件
def test_zero_results(tmp_path):
    path = write_report(str(tmp_path))
    assert path == os.path.join(str(tmp_path), "report.html") and os.path.isfile(path)
    text = open(path, encoding="utf-8").read()
    assert text.startswith("<!DOCTYPE html>")
    assert 'lang="ja"' in text and "結果（*.result.json）がありません" in text
    assert "<section" not in text
    assert "script" not in parse(text).tags


def test_report_html_is_not_treated_as_a_result(tmp_path):
    write_report(str(tmp_path))
    write_report(str(tmp_path))                       # 2 回目: report.html があっても壊れない
    assert sorted(os.listdir(tmp_path)) == ["report.html"]


# --------------------------------------------------------------------------- 複数件
def test_multiple_results(tmp_path):
    save_all(sample_results(), tmp_path)
    text = open(write_report(str(tmp_path)), encoding="utf-8").read()
    doc = parse(text)
    body = "".join(doc.text)
    assert doc.tags.count("section") == 3
    for title in ("レガシー移行の検証", "自分のアプリへの攻撃テスト", "個人のセキュリティ点検"):
        assert title in body
    # ヘッダー: 実行時刻（最初〜最後）と全体の状態
    assert "2026-12-01T03:04:05+00:00 〜 2026-12-01T03:10:00+00:00" in body
    assert "全体の状態" in body and "要確認" in body
    assert "重要度 高: 2 件" in body and "重要度 中: 1 件" in body and "重要度 低: 1 件" in body and "重要度 参考: 1 件" in body
    # 概要・指標・表
    assert "12 本中 11 本で動作の一致を確認。" in body
    assert "一致率" in body and "0.9167" in body and "はい" in body and '"java": 10' in body
    assert "入力の作り方ごとの検出数" in body and "境界値" in body and "種は固定" in body
    assert doc.tags.count("table") == 1
    # 指摘は重要度の高い順に並ぶ
    order = [body.index(t) for t in ("反射型 XSS", "SQL インジェクション", "パストラバーサル", "セキュリティヘッダーなし", "サーバーのバナー")]
    section_start = body.index("指摘（重要度の高い順）")
    assert all(o > section_start for o in order) and order == sorted(order)
    assert "出力時にエスケープする" in body and "/search?q=" in body
    # 成果物は相対リンク
    hrefs = [v for tag, k, v in doc.attrs if tag == "a" and k == "href"]
    assert "migrate/diff.log" in hrefs
    assert "out/%E7%B5%90%E6%9E%9C%20%E4%B8%80%E8%A6%A7.txt" in hrefs
    # 目次はページ内リンク
    assert {"#r0", "#r1", "#r2"} <= set(hrefs)
    ids = {v for _t, k, v in doc.attrs if k == "id"}
    assert {"r0", "r1", "r2"} <= ids


def test_all_ok_status(tmp_path):
    ok = PluginResult(plugin="shield", title="点検", ok=True, created=CREATED)
    ok.save(str(tmp_path))
    body = "".join(parse(open(write_report(str(tmp_path)), encoding="utf-8").read()).text)
    assert "要対応の項目なし" in body and "要確認" not in body
    assert "安全の保証ではありません" in body          # 誇張しない


def test_japanese_ui_labels():
    text = render(sample_results())
    for label in ("ラボ報告", "実行時刻", "全体の状態", "指標", "表", "指摘", "直し方・固め方", "成果物", "対象", "重要度"):
        assert label in text


# --------------------------------------------------------------------------- エスケープ
def hostile_result(p):
    return PluginResult(
        plugin=p, title=p, target=p, ok=False, summary=p, created=p,
        metrics={p: p, "nested": {p: [p]}},
        findings=[Finding(id=p, severity="high", title=p, detail=p, fix=p, location=p)],
        tables=[Table(title=p, columns=[p, "b"], rows=[[p, p], [1, None]], note=p)],
        artifacts={p: p, "ok" + p: "sub/" + p})


ALLOWED_TAGS = {"html", "head", "meta", "title", "style", "body", "div", "header", "main", "footer", "nav", "section",
                "h1", "h2", "h3", "h4", "p", "span", "strong", "ul", "li", "a", "dl", "dt", "dd", "table", "caption",
                "thead", "tbody", "tr", "th", "td", "details", "summary", "code"}


def test_script_in_finding_is_inert(tmp_path):
    r = PluginResult(plugin="attack", title="攻撃テスト", ok=False, created=CREATED,
                     findings=[Finding("ATTACK-XSS-001", "high", "反射型 XSS", detail="証拠: " + XSS, fix=XSS)])
    r.save(str(tmp_path))
    text = open(write_report(str(tmp_path)), encoding="utf-8").read()
    assert "<script" not in text.lower()
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in text
    doc = parse(text)
    assert "script" not in doc.tags
    assert XSS in "".join(doc.text), "ペイロードは文字として読める（消さずに、無害な形で見せる）"


@pytest.mark.parametrize("payload", PAYLOADS)
def test_every_dynamic_field_is_escaped(payload):
    text = render([hostile_result(payload)])
    doc = parse(text)
    assert set(doc.tags) <= ALLOWED_TAGS, set(doc.tags) - ALLOWED_TAGS
    assert doc.tags.count("style") == 1 and doc.tags.count("title") == 1
    assert not any(k.lower().startswith("on") for _t, k, _v in doc.attrs), "イベント属性が作られていない"
    assert not any(k in ("src", "srcset", "action", "formaction", "style") for _t, k, _v in doc.attrs)
    for tag, k, v in doc.attrs:
        if k == "href":
            assert tag == "a" and not re.match(r"(?i)\s*[a-z][a-z0-9+.-]*:", v), v
    assert payload in "".join(doc.text) or "&lt;" in payload      # 文字としては残る


def test_no_javascript_at_all():
    text = render(sample_results() + [hostile_result(XSS)])
    doc = parse(text)
    assert "script" not in doc.tags
    assert "javascript:" not in " ".join(str(v) for _t, k, v in doc.attrs if k == "href")
    csp = [v for tag, k, v in doc.attrs if tag == "meta" and k == "content" and "default-src" in (v or "")]
    assert csp and "default-src 'none'" in csp[0] and "script-src" not in csp[0]


@pytest.mark.parametrize("path, expected", [
    ("a.txt", "a.txt"), ("dir/b c.html", "dir/b%20c.html"), ("x/y\"z", "x/y%22z"), ("a?b#c", "a%3Fb%23c"),
    ("javascript:alert(1)", None), ("JaVaScRiPt:alert(1)", None), ("data:text/html,x", None),
    ("http://evil.example/x", None), ("https://evil.example/x", None), ("//evil.example/x", None),
    ("/etc/passwd", None), ("\\\\server\\share", None), ("C:\\x", None), ("../secret", None), ("a/../../b", None),
    (" javascript:alert(1)", None), ("java\tscript:alert(1)", None), ("", None), (None, None), (123, None),
])
def test_artifact_links_only_for_safe_relative_paths(path, expected):
    assert safe_relative_href(path) == expected


def test_unsafe_artifact_is_shown_as_text_not_link():
    r = PluginResult(plugin="x", title="x", created=CREATED,
                     artifacts={"悪い": "javascript:alert(1)", "外部": "https://evil.example/a", "良い": "ok.txt"})
    doc = parse(render([r]))
    hrefs = [v for tag, k, v in doc.attrs if tag == "a" and k == "href"]
    assert hrefs == ["ok.txt"]
    assert "javascript:alert(1)" in "".join(doc.text)


# --------------------------------------------------------------------------- 外部参照なし
EXTERNAL_REF = re.compile(r"""(?ix) \b(?:src|href|srcset|action|poster|data|xlink:href)\s*=\s*["']?\s*(?:https?:)?//""")
CSS_EXTERNAL = re.compile(r"(?i)url\s*\(|@import|@font-face")


@pytest.mark.parametrize("results", [[], sample_results(), [hostile_result(p) for p in PAYLOADS]],
                         ids=["zero", "sample", "hostile"])
def test_no_external_resource_references(results):
    text = render(results)
    doc = parse(text)
    if not any("<" in r.title for r in results):
        # 生の HTML に対する検査。敵対的な入力では、エスケープされて「文字」になった src=https://… が
        # 本文に（無害な形で）現れるので、その場合は下の「パースした属性」の検査だけで判定する。
        assert not EXTERNAL_REF.search(text)
    assert not ({"script", "img", "link", "iframe", "object", "embed", "video", "audio", "source", "base", "form"}
                & set(doc.tags))
    for _tag, k, v in doc.attrs:                                  # 実際にタグの属性になったものすべて
        if k != "content":
            assert not re.match(r"(?i)\s*([a-z][a-z0-9+.-]*:|//)", v or ""), (k, v)
    assert not CSS_EXTERNAL.search(report.CSS), "CSS から外部のフォント・画像を読まない"
    assert "prefers-color-scheme:dark" in report.CSS.replace(" ", "")      # 明暗の両対応
    assert 'name="viewport"' in text                                        # スマホで読める


def test_report_module_has_no_network_imports():
    import ast
    with open(report.__file__, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
    assert mods <= {"__future__", "html", "json", "os", "sys", "typing", "urllib.parse", "toride.core.result"}


# --------------------------------------------------------------------------- 決定的
def test_deterministic_output(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    save_all(sample_results(), a)
    save_all(sample_results(), b)
    first = open(write_report(str(a)), encoding="utf-8").read()
    again = open(write_report(str(a)), encoding="utf-8").read()        # 同じフォルダーで 2 回（report.html がある状態）
    other = open(write_report(str(b)), encoding="utf-8").read()        # 別のフォルダー・同じ内容
    assert first == again == other
    assert render(sample_results()) == render(sample_results())


def test_results_are_ordered_by_file_name(tmp_path):
    PluginResult(plugin="zzz", title="後", created=CREATED).save(str(tmp_path))
    PluginResult(plugin="aaa", title="先", created=CREATED).save(str(tmp_path))
    body = "".join(parse(open(write_report(str(tmp_path)), encoding="utf-8").read()).text)
    assert body.index("先") < body.index("後")


# --------------------------------------------------------------------------- その他
def test_broken_result_file_is_reported_not_fatal(tmp_path):
    PluginResult(plugin="shield", title="点検", ok=True, created=CREATED).save(str(tmp_path))
    (tmp_path / "broken.result.json").write_text("{not json <script>alert(1)</script>", encoding="utf-8")
    (tmp_path / "wrong.result.json").write_text('{"plugin": "x"}', encoding="utf-8")
    text = open(write_report(str(tmp_path)), encoding="utf-8").read()
    doc = parse(text)
    body = "".join(doc.text)
    assert "読めなかった結果ファイル" in body and "broken.result.json" in body and "wrong.result.json" in body
    assert "点検" in body and "要確認" in body and "script" not in doc.tags


def test_module_entry_point(tmp_path):
    save_all(sample_results(), tmp_path)
    env = dict(os.environ, PYTHONPATH=REPO, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-m", "toride.lab.report", str(tmp_path)],
                       cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == os.path.join(str(tmp_path), "report.html")
    assert os.path.isfile(p.stdout.strip())
    p = subprocess.run([sys.executable, "-m", "toride.lab.report"], cwd=REPO, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    assert p.returncode == 2
    p = subprocess.run([sys.executable, "-m", "toride.lab.report", str(tmp_path / "missing")], cwd=REPO, env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert p.returncode == 2


def test_shield_result_renders(tmp_path):
    """shield の実際の結果（緊急トラックつき）が報告に載る。"""
    from toride.shield import scoring as S
    from toride.shield.plugin import build_result
    r = build_result(S.evaluate({"br_notice": "yes", "pw_reuse": "most"}))
    r.created = CREATED
    r.save(str(tmp_path))
    body = "".join(parse(open(write_report(str(tmp_path)), encoding="utf-8").read()).text)
    assert "最初の 24 時間" in body and "カテゴリ別スコア" in body and "どこにも送信されません" in body
