"""python -m toride.migrate.sast --before ORIG --after MIGRATED [--json out.json]

Exit status: 0 = nothing introduced, 1 = something introduced, 2 = setup error (missing path,
nothing to scan, or --require-tools and a tool did not run).
"""
from __future__ import annotations

import argparse
import sys

from .diff import DEFAULT_MIN_SEVERITY, sast_diff
from .model import RAN, SEVERITIES
from .runner import DEFAULT_TIMEOUT, scan_paths


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m toride.migrate.sast",
        description="移行前後の SAST 差分（移行で新しく入った弱点の分類を報告する）。"
                    "パターン検査なので「検出 0 件」は脆弱性がないことの証明ではない。")
    p.add_argument("--before", required=True, nargs="+", metavar="PATH",
                   help="移行前（元の COBOL など）のファイルまたはディレクトリ")
    p.add_argument("--after", required=True, nargs="+", metavar="PATH",
                   help="移行後（Python / Java）のファイルまたはディレクトリ")
    p.add_argument("--json", metavar="FILE", help="差分と両方の検査結果を JSON で書き出す")
    p.add_argument("--min-severity", choices=SEVERITIES, default=DEFAULT_MIN_SEVERITY,
                   help=f"判定に使う最低の重大度（既定: {DEFAULT_MIN_SEVERITY}。それ未満は参考として表示）")
    p.add_argument("--strict-counts", action="store_true",
                   help="同じ分類で件数が増えた場合も「持ち込み」として扱う")
    p.add_argument("--require-tools", action="store_true",
                   help="bandit / semgrep が動かなかった場合は設定エラー（終了コード 2）にする")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                   help=f"外部ツール 1 回あたりの制限時間（秒、既定 {DEFAULT_TIMEOUT:g}）")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        before = scan_paths(args.before, timeout=args.timeout)
        after = scan_paths(args.after, timeout=args.timeout)
    except FileNotFoundError as exc:
        print(f"設定エラー: パスが見つかりません: {exc}", file=sys.stderr)
        return 2
    diff = sast_diff(before, after, min_severity=args.min_severity, strict_counts=args.strict_counts)
    if args.json:
        import json
        payload = {"diff": diff.to_dict(), "before": before.to_dict(), "after": after.to_dict()}
        try:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"設定エラー: JSON を書けません: {exc}", file=sys.stderr)
            return 2
    print("\n".join(diff.summary_lines()))
    if not diff.decidable:
        print("設定エラー: 比べるファイルがありません（対応: .cob .cbl .cobol .cpy / .py / .java）",
              file=sys.stderr)
        return 2
    if args.require_tools:
        not_run = [t for t in before.tools + after.tools if t.status != RAN]
        if not_run:
            print("設定エラー: --require-tools ですが、動かなかった検査があります: "
                  + "; ".join(t.describe() for t in not_run), file=sys.stderr)
            return 2
    return diff.exit_code


if __name__ == "__main__":
    sys.exit(main())
