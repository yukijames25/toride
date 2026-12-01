"""B: 結果 JSON (*.result.json) → 1 枚の HTML 報告 (report.html)。

約束:
- 自己完結: CSS はインライン、JavaScript なし（折りたたみは <details>）。外部のフォント・画像・スクリプトを読まない。
- 結果の文字列は攻撃者が決められる（attack の証拠に XSS の文字列が入る等）。動的な文字列は **すべて** html.escape する。
  念のため CSP（default-src 'none'）も付け、万一エスケープ漏れがあってもスクリプトと外部通信が動かないようにする。
- 成果物（artifacts）は相対パスのときだけリンクにする（javascript: や http: などはリンクにしない）。
- 同じ入力からは同じ HTML（現在時刻などを埋め込まない）。

    python -m toride.lab.report <run_dir>
"""
from __future__ import annotations

import html
import json
import os
import sys
from typing import Any
from urllib.parse import quote          # 文字列の変換だけ（通信はしない）

from toride.core.result import SEVERITIES, PluginResult, load_results

REPORT_NAME = "report.html"
SEVERITY_ORDER = tuple(reversed(SEVERITIES))                    # high → info
SEVERITY_JA = {"high": "高", "medium": "中", "low": "低", "info": "参考"}
OPEN_BY_DEFAULT = {"high", "medium"}

CSS = """
:root{color-scheme:light dark;--bg:#f4f5f2;--card:#fff;--ink:#1c2321;--sub:#5b6663;--line:#d9ddd8;
--accent:#1f5f52;--ok:#1b6e45;--okbg:#e2f1e8;--warn:#8a4b00;--warnbg:#fbeed7;
--high:#a3271f;--highbg:#fbe6e3;--medium:#8a4b00;--mediumbg:#fbeed7;--low:#235a8c;--lowbg:#e3eef8;
--info:#4f5a57;--infobg:#eceeeb;--code:#eef0ec}
@media (prefers-color-scheme:dark){:root{--bg:#141817;--card:#1d2321;--ink:#e6eae8;--sub:#a0aba7;--line:#343c39;
--accent:#7fcdb9;--ok:#7ed6a5;--okbg:#17362a;--warn:#f0b866;--warnbg:#3b2c12;
--high:#ff9d94;--highbg:#42201d;--medium:#f0b866;--mediumbg:#3b2c12;--low:#8fc1ee;--lowbg:#1a2f42;
--info:#b3bdb9;--infobg:#2a312f;--code:#262d2b}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.75;font-size:16px;
font-family:"Hiragino Sans","Hiragino Kaku Gothic ProN","Yu Gothic UI","Yu Gothic","Noto Sans JP","Noto Sans CJK JP",Meiryo,system-ui,sans-serif}
.wrap{max-width:60rem;margin:0 auto;padding:1.25rem 1rem 3rem}
header.top{border-bottom:3px solid var(--accent);padding-bottom:1rem;margin-bottom:1.25rem}
.brand{font-size:.8rem;letter-spacing:.18em;color:var(--accent);font-weight:700;margin:0}
h1{font-size:1.5rem;line-height:1.35;margin:.2rem 0 .6rem}
h2{font-size:1.2rem;line-height:1.4;margin:0}
h3{font-size:.95rem;margin:1.4rem 0 .5rem;color:var(--sub);letter-spacing:.04em}
p{margin:.4rem 0}
.meta{color:var(--sub);font-size:.875rem;margin:0}
.status{display:inline-block;font-weight:700;border-radius:.3rem;padding:.15rem .6rem;font-size:.875rem;white-space:nowrap}
.status.ok{color:var(--ok);background:var(--okbg)}
.status.attn{color:var(--warn);background:var(--warnbg)}
.overall{display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:center;margin:.6rem 0}
.counts{display:flex;flex-wrap:wrap;gap:.4rem;margin:.6rem 0 0;padding:0;list-style:none}
.sev{display:inline-block;border-radius:.3rem;padding:.05rem .5rem;font-size:.8rem;font-weight:700;white-space:nowrap}
.sev-high{color:var(--high);background:var(--highbg)}
.sev-medium{color:var(--medium);background:var(--mediumbg)}
.sev-low{color:var(--low);background:var(--lowbg)}
.sev-info{color:var(--info);background:var(--infobg)}
nav.toc{margin:1rem 0 0}
nav.toc ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:.3rem}
nav.toc a{color:var(--accent)}
section.plugin{background:var(--card);border:1px solid var(--line);border-radius:.6rem;padding:1.1rem 1rem;margin:0 0 1.25rem}
.phead{display:flex;flex-wrap:wrap;gap:.4rem .8rem;align-items:center}
.tag{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.8rem;color:var(--sub);
border:1px solid var(--line);border-radius:.3rem;padding:0 .4rem}
.summary{margin:.7rem 0 0;white-space:pre-wrap;overflow-wrap:anywhere}
dl.metrics{display:grid;grid-template-columns:repeat(auto-fill,minmax(11rem,1fr));gap:.5rem;margin:0}
dl.metrics div{border:1px solid var(--line);border-radius:.4rem;padding:.45rem .6rem;min-width:0}
dl.metrics dt{font-size:.78rem;color:var(--sub);overflow-wrap:anywhere}
dl.metrics dd{margin:0;font-weight:700;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:.4rem}
table{border-collapse:collapse;width:100%;font-size:.9rem}
caption{text-align:left;font-weight:700;padding:.5rem .6rem;caption-side:top}
th,td{text-align:left;vertical-align:top;padding:.4rem .6rem;border-top:1px solid var(--line);overflow-wrap:anywhere}
th{color:var(--sub);font-size:.8rem;white-space:nowrap}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.note{color:var(--sub);font-size:.85rem;margin:.35rem 0 1rem}
details.finding{border:1px solid var(--line);border-left:.3rem solid var(--info);border-radius:.4rem;margin:.5rem 0}
details.f-high{border-left-color:var(--high)}
details.f-medium{border-left-color:var(--medium)}
details.f-low{border-left-color:var(--low)}
details.finding>summary{cursor:pointer;padding:.55rem .7rem;font-weight:700;overflow-wrap:anywhere}
details.finding>summary:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.fbody{padding:0 .8rem .7rem;border-top:1px solid var(--line)}
.fbody h4{font-size:.8rem;color:var(--sub);margin:.7rem 0 .15rem;letter-spacing:.04em}
.pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:0}
.fix{background:var(--code);border-radius:.4rem;padding:.5rem .7rem}
.fid{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.78rem;color:var(--sub);font-weight:400}
ul.artifacts{margin:0;padding-left:1.2rem}
ul.artifacts a{color:var(--accent)}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.85em;overflow-wrap:anywhere}
.empty{background:var(--card);border:1px dashed var(--line);border-radius:.6rem;padding:1.5rem 1rem;color:var(--sub)}
footer{color:var(--sub);font-size:.8rem;margin-top:2rem;border-top:1px solid var(--line);padding-top:.8rem}
@media print{body{background:#fff}section.plugin{break-inside:auto;border-color:#999}details.finding{break-inside:avoid}}
"""


def esc(value: Any) -> str:
    """動的な文字列は必ずここを通す（属性値にも使えるよう引用符もエスケープ）。"""
    return html.escape("" if value is None else str(value), quote=True)


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "はい" if value else "いいえ"
    if isinstance(value, float):
        return f"{value:.4g}" if value == value and abs(value) < 1e15 else str(value)
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return str(value)


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def safe_relative_href(path: Any) -> str | None:
    """相対パスだけをリンクにする。スキーム付き・絶対パス・親ディレクトリへの移動は None（文字として表示）。"""
    if not isinstance(path, str) or not path or path != path.strip():
        return None
    p = path.replace("\\", "/")
    if p.startswith("/") or any(ord(ch) < 0x20 for ch in p):
        return None
    first = p.split("/", 1)[0]
    if ":" in first or ".." in p.split("/"):
        return None
    return quote(p, safe="/-_.~")


def _load(run_dir: str) -> tuple[list[PluginResult], list[tuple[str, str]]]:
    """load_results で読む。壊れたファイルがあれば 1 つずつ読み直し、読めないものは報告に載せる。"""
    try:
        return load_results(run_dir), []
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeDecodeError):
        results, errors = [], []
        for fn in sorted(os.listdir(run_dir)):
            if not fn.endswith(".result.json"):
                continue
            try:
                with open(os.path.join(run_dir, fn), encoding="utf-8") as fh:
                    results.append(PluginResult.from_dict(json.load(fh)))
            except (ValueError, TypeError, KeyError, AttributeError, UnicodeDecodeError) as exc:
                errors.append((fn, f"{type(exc).__name__}: {exc}"))
        return results, errors


def _sev_counts(results: list[PluginResult]) -> dict[str, int]:
    counts = {s: 0 for s in SEVERITY_ORDER}
    for r in results:
        for f in r.findings:
            counts[f.severity] += 1
    return counts


def _counts_html(counts: dict[str, int]) -> str:
    items = "".join(
        f'<li><span class="sev sev-{s}">重要度 {SEVERITY_JA[s]}: {counts[s]} 件</span></li>' for s in SEVERITY_ORDER)
    return f'<ul class="counts">{items}</ul>'


def _status_html(ok: bool) -> str:
    return ('<span class="status ok">✓ 要対応の項目なし</span>' if ok
            else '<span class="status attn">! 要確認</span>')


def _metrics_html(metrics: dict[str, Any]) -> str:
    if not metrics:
        return ""
    cells = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(_fmt(v))}</dd></div>" for k, v in metrics.items())
    return f'<h3>指標</h3><dl class="metrics">{cells}</dl>'


def _table_html(t) -> str:
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in t.columns)
    body = []
    for row in t.rows:
        cells = row if isinstance(row, (list, tuple)) else [row]
        tds = "".join(f'<td class="num">{esc(_fmt(c))}</td>' if _is_num(c) else f"<td>{esc(_fmt(c))}</td>"
                      for c in cells)
        body.append(f"<tr>{tds}</tr>")
    if not body:
        body.append(f'<tr><td colspan="{max(1, len(t.columns))}">（行がありません）</td></tr>')
    note = f'<p class="note">{esc(t.note)}</p>' if t.note else '<p class="note"></p>'
    return (f'<div class="scroll"><table><caption>{esc(t.title)}</caption>'
            f'<thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>{note}')


def _finding_html(f) -> str:
    parts = []
    if f.location:
        parts.append(f'<h4>場所</h4><p class="pre"><code>{esc(f.location)}</code></p>')
    if f.detail:
        parts.append(f'<h4>内容</h4><p class="pre">{esc(f.detail)}</p>')
    if f.fix:
        parts.append(f'<h4>直し方・固め方</h4><p class="pre fix">{esc(f.fix)}</p>')
    if not parts:
        parts.append('<p class="note">（詳細はありません）</p>')
    open_attr = " open" if f.severity in OPEN_BY_DEFAULT else ""
    return (f'<details class="finding f-{f.severity}"{open_attr}><summary>'
            f'<span class="sev sev-{f.severity}">{SEVERITY_JA[f.severity]}</span> {esc(f.title)} '
            f'<span class="fid">{esc(f.id)}</span></summary><div class="fbody">{"".join(parts)}</div></details>')


def _findings_html(findings: list) -> str:
    if not findings:
        return '<h3>指摘</h3><p class="note">指摘はありません。</p>'
    out = ["<h3>指摘（重要度の高い順）</h3>"]
    for sev in SEVERITY_ORDER:
        group = [f for f in findings if f.severity == sev]       # 元の順序を保つ（プラグインが決めた優先順）
        if group:
            out.append(f'<h4><span class="sev sev-{sev}">重要度 {SEVERITY_JA[sev]}</span> {len(group)} 件</h4>')
            out.extend(_finding_html(f) for f in group)
    return "".join(out)


def _artifacts_html(artifacts: dict[str, str]) -> str:
    if not artifacts:
        return ""
    items = []
    for name, path in artifacts.items():
        href = safe_relative_href(path)
        if href is None:
            items.append(f"<li>{esc(name)}: <code>{esc(path)}</code>（相対パスではないためリンクにしていません）</li>")
        else:
            items.append(f'<li><a href="{esc(href)}">{esc(name)}</a> <code>{esc(path)}</code></li>')
    return f'<h3>成果物（この報告と同じフォルダーからの相対パス）</h3><ul class="artifacts">{"".join(items)}</ul>'


def _plugin_html(i: int, r: PluginResult) -> str:
    target = f'<p class="meta">対象: {esc(r.target)}</p>' if r.target else ""
    summary = f'<p class="summary">{esc(r.summary)}</p>' if r.summary else ""
    tables = ("<h3>表</h3>" + "".join(_table_html(t) for t in r.tables)) if r.tables else ""
    return (f'<section class="plugin" id="r{i}"><div class="phead"><h2>{esc(r.title)}</h2>'
            f'<span class="tag">{esc(r.plugin)}</span>{_status_html(r.ok)}</div>'
            f'{target}<p class="meta">実行時刻: {esc(r.created)}</p>{summary}'
            f'{_metrics_html(r.metrics)}{tables}{_findings_html(r.findings)}{_artifacts_html(r.artifacts)}</section>')


def render(results: list[PluginResult], load_errors: list[tuple[str, str]] | None = None) -> str:
    """結果のリスト → HTML 文字列（純粋関数。同じ入力なら同じ出力）。"""
    load_errors = load_errors or []
    times = sorted(str(r.created) for r in results if r.created)
    if not times:
        when = "—"
    elif times[0] == times[-1]:
        when = times[0]
    else:
        when = f"{times[0]} 〜 {times[-1]}"
    all_ok = all(r.ok for r in results) and not load_errors

    head = ['<header class="top"><p class="brand">TORIDE 砦</p><h1>ラボ報告</h1>',
            f'<p class="meta">実行時刻: {esc(when)} ／ 結果 {len(results)} 件</p>']
    if results or load_errors:
        head.append(f'<div class="overall"><strong>全体の状態</strong>{_status_html(all_ok)}</div>')
        head.append(_counts_html(_sev_counts(results)))
    if len(results) > 1:
        links = "".join(
            f'<li><a href="#r{i}">{esc(r.title)}</a> <span class="tag">{esc(r.plugin)}</span> {_status_html(r.ok)}</li>'
            for i, r in enumerate(results))
        head.append(f'<nav class="toc" aria-label="目次"><ul>{links}</ul></nav>')
    head.append("</header>")

    body = []
    if load_errors:
        rows = "".join(f"<li><code>{esc(fn)}</code>: {esc(why)}</li>" for fn, why in load_errors)
        body.append(f'<section class="plugin"><div class="phead"><h2>読めなかった結果ファイル</h2>'
                    f'{_status_html(False)}</div><ul>{rows}</ul></section>')
    if not results:
        body.append('<p class="empty">このフォルダーには結果（*.result.json）がありません。'
                    "<code>toride migrate</code>・<code>toride attack</code>・<code>toride shield</code> "
                    "のどれかを実行すると、ここに結果が並びます。</p>")
    body.extend(_plugin_html(i, r) for i, r in enumerate(results))

    footer = ("<footer><p>この報告は 1 枚の HTML で完結しており、開いても外部とは通信しません"
              "（スクリプト・外部のフォントや画像は使っていません）。</p>"
              "<p>「要対応の項目なし」は、調べた範囲・既知のパターンで見つからなかったという意味で、"
              "安全の保証ではありません。</p></footer>")
    return ("<!DOCTYPE html>\n<html lang=\"ja\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; form-action 'none'\">\n"
            "<meta name=\"referrer\" content=\"no-referrer\">\n"
            "<title>toride ラボ報告</title>\n"
            f"<style>{CSS}</style>\n</head>\n<body>\n<div class=\"wrap\">\n"
            + "".join(head) + "\n<main>\n" + "\n".join(body) + "\n</main>\n" + footer
            + "\n</div>\n</body>\n</html>\n")


def write_report(run_dir: str) -> str:
    """run_dir の *.result.json をすべて読み、run_dir/report.html を書いて、そのパスを返す。"""
    results, errors = _load(run_dir)
    path = os.path.join(run_dir, REPORT_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render(results, errors))
    return path


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print("使い方: python -m toride.lab.report <run_dir>", file=sys.stderr)
        return 2
    if not os.path.isdir(argv[0]):
        print(f"フォルダーがありません: {argv[0]}", file=sys.stderr)
        return 2
    print(write_report(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
