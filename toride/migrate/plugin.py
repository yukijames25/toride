"""Plugin C (contract 5): one command from a legacy project to migration + verification + report.

    toride migrate <path> [--lang python|java|both] [--translator rule|provided|external]
                          [--budget N] [--strategies random,boundary,coverage] [--seed S]
                          [--malformed-rate r] [--jobs N] [--out DIR]

For every COBOL program under <path>: translate, build, differential-test against the original
built by cobc, SAST-diff original vs migrated, and report a per-program status.  See
docs/MIGRATE.md for exactly what each status claims.  Nothing leaves the machine unless the user
selects ``--translator external`` with a command of their own.
"""
from __future__ import annotations

import json
import os
import sys

from toride.migrate import pipeline
from toride.migrate.translators import (DEFAULT_COMMAND_TIMEOUT, ExternalTranslator,
                                        ProvidedTranslator, RuleTranslator)

NAME = "migrate"
HELP = "レガシー（COBOL）の移行 + 差分テストによる検証 + SAST 差分を 1 コマンドで"


def _usage_error(message: str):
    print(f"toride {NAME}: error: {message}", file=sys.stderr)
    raise SystemExit(2)


def add_common_arguments(parser) -> None:
    """Options shared by ``migrate`` and ``verify``."""
    parser.add_argument("--budget", type=int, default=300,
                        help="入力生成の方式ごとの件数（既定 300）")
    parser.add_argument("--strategies", default="random,boundary,coverage",
                        help="入力の作り方（カンマ区切り。既定 random,boundary,coverage）")
    parser.add_argument("--seed", type=int, default=0, help="入力生成の種（既定 0。同じ種なら同じ入力）")
    parser.add_argument("--malformed-rate", type=float, default=0.0,
                        help="random 方式に混ぜる不正な入力の割合（既定 0）")
    parser.add_argument("--timeout", type=float, default=5.0, help="1 入力あたりの制限秒（既定 5）")
    parser.add_argument("--program-timeout", type=float, default=900.0,
                        help="1 プログラムあたりの制限秒の目安（既定 900。超えたら打ち切って、そこまでを報告）")
    parser.add_argument("--no-sast", action="store_true", help="SAST 差分をしない")
    parser.add_argument("--main-class", default="Main", help="Java の入口クラス（既定 Main）")


def add_arguments(parser) -> None:
    parser.add_argument("path", help="古いプロジェクトのディレクトリ（*.cob / *.cbl / *.cobol を再帰的に探す）か、1 つのファイル")
    parser.add_argument("--lang", choices=("python", "java", "both"), default="python",
                        help="移行先の言語（既定 python）")
    parser.add_argument("--translator", choices=("rule", "provided", "external"), default="rule",
                        help="rule: 同梱の規則ベース変換器（既定・無料・オフライン）／"
                             "provided: 持ち込みの翻訳を検証だけする／external: 利用者が指定したコマンドに訳させる")
    parser.add_argument("--provided-dir", metavar="D",
                        help="--translator provided: 翻訳の置き場所（D/<NAME>/<lang>/）")
    parser.add_argument("--translator-cmd", metavar="CMD",
                        help='--translator external: 実行するコマンド。{src} {out} {lang} {name} {feedback} が置き換わる'
                             '（例: "python my_ai.py {src} {out} {lang} {feedback}"）。シェルは通さない')
    parser.add_argument("--translator-timeout", type=float, default=DEFAULT_COMMAND_TIMEOUT,
                        help="外部コマンド 1 回の制限秒（既定 600）")
    parser.add_argument("--repair-rounds", type=int, default=0, metavar="K",
                        help=f"--translator external: 違いが出たら反例を {{feedback}} で渡して直させる回数"
                             f"（既定 0、最大 {pipeline.MAX_REPAIR_ROUNDS}）")
    parser.add_argument("--jobs", type=int, default=2, help="同時に処理するプログラム数（既定 2）")
    parser.add_argument("--no-samples", action="store_true",
                        help="sample/ と samples_extra/ を入力の種に使わない")
    add_common_arguments(parser)


def parse_strategies(text: str) -> tuple[str, ...]:
    names = tuple(dict.fromkeys(s.strip() for s in text.split(",") if s.strip()))
    bad = [s for s in names if s not in pipeline.STRATEGIES]
    if bad:
        _usage_error(f"--strategies: 未知の方式 {', '.join(bad)}（使えるのは {', '.join(pipeline.STRATEGIES)}）")
    return names


def common_config(args, **extra) -> pipeline.Config:
    if args.budget < 0:
        _usage_error("--budget は 0 以上")
    if not 0.0 <= args.malformed_rate <= 1.0:
        _usage_error("--malformed-rate は 0〜1")
    if args.timeout <= 0 or args.program_timeout <= 0:
        _usage_error("--timeout / --program-timeout は正の数")
    return pipeline.Config(strategies=parse_strategies(args.strategies), budget=args.budget,
                           seed=args.seed, malformed_rate=args.malformed_rate, timeout=args.timeout,
                           program_timeout=args.program_timeout, sast=not args.no_sast,
                           out=args.out, **extra)


def make_translator(args):
    if args.translator != "external" and (args.translator_cmd or args.repair_rounds):
        _usage_error("--translator-cmd / --repair-rounds は --translator external のときだけ使えます"
                     "（外部コマンドは、明示したときだけ動きます）")
    if args.translator != "provided" and args.provided_dir:
        _usage_error("--provided-dir は --translator provided のときだけ使えます")
    if args.translator == "rule":
        return RuleTranslator()
    if args.translator == "provided":
        if not args.provided_dir:
            _usage_error("--translator provided には --provided-dir D が必要です")
        if not os.path.isdir(args.provided_dir):
            _usage_error(f"--provided-dir がディレクトリではない: {args.provided_dir}")
        return ProvidedTranslator(args.provided_dir, args.main_class)
    if not args.translator_cmd:
        _usage_error('--translator external には --translator-cmd "<コマンド {src} {out} {lang}>" が必要です')
    if not 0 <= args.repair_rounds <= pipeline.MAX_REPAIR_ROUNDS:
        _usage_error(f"--repair-rounds は 0〜{pipeline.MAX_REPAIR_ROUNDS}")
    if args.translator_timeout <= 0:
        _usage_error("--translator-timeout は正の数")
    try:
        tr = ExternalTranslator(args.translator_cmd, args.translator_timeout, args.main_class)
    except ValueError as e:
        _usage_error(str(e))
    if args.repair_rounds and not tr.uses_feedback:
        _usage_error("--repair-rounds を使うには --translator-cmd に {feedback} が必要です")
    return tr


def write_detail(detail: dict, out: str, name: str = "migrate.json") -> str:
    path = os.path.join(out, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(detail, fh, ensure_ascii=False, indent=2)
    return path


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def run(args):
    if not os.path.exists(args.path):
        _usage_error(f"パスがない: {args.path}")
    translator = make_translator(args)
    langs = ("python", "java") if args.lang == "both" else (args.lang,)
    if args.jobs < 1:
        _usage_error("--jobs は 1 以上")
    cfg = common_config(args, langs=langs, jobs=args.jobs, repair_rounds=args.repair_rounds,
                        use_samples=not args.no_samples)
    os.makedirs(args.out, exist_ok=True)
    programs = pipeline.discover_programs(args.path, exclude=(args.out,))
    if isinstance(translator, ExternalTranslator):
        log(translator.notice())
    log(f"toride migrate: {len(programs)} 本のプログラム／翻訳 {translator.describe()}／言語 {', '.join(langs)}"
        f"／{', '.join(cfg.strategies)} 各 {cfg.budget} 件")
    detail = pipeline.run_pipeline(programs, cfg, translator, target=os.path.abspath(args.path), log=log)
    write_detail(detail, args.out)
    return pipeline.build_result(detail, args.out)
