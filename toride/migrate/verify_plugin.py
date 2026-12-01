"""`toride verify`: check ONE existing translation against the original COBOL.

    toride verify --cobol X.cob (--python m.py | --java DIR) [--samples DIR] [--cases DIR]

"Bring your own translation" (DESIGN_OPTIONS.md, option C) for a single pair.  Same checks,
same statuses and same wording as ``toride migrate`` (docs/MIGRATE.md); nothing is translated
and nothing is copied.
"""
from __future__ import annotations

import os

from toride.migrate import pipeline
from toride.migrate import plugin as migrate_plugin
from toride.migrate.translators import PairTranslator, program_name

NAME = "verify"
HELP = "既にある翻訳 1 組（COBOL と Python / Java）を差分テストで突き合わせる"


def add_arguments(parser) -> None:
    parser.add_argument("--cobol", required=True, metavar="X.cob", help="元の COBOL")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--python", metavar="M.py", help="移行後の Python モジュール（契約 3: run(stdin, stdout, workdir)）")
    g.add_argument("--java", metavar="DIR", help="移行後の Java ソースのディレクトリ（契約 3: Main.run(...)）")
    parser.add_argument("--samples", metavar="DIR", help="sample/ と samples_extra/ のあるディレクトリ（入力の種）")
    parser.add_argument("--cases", metavar="DIR",
                        help="契約 2 の JSON（保存した反例など）のあるディレクトリ。これも流す")
    migrate_plugin.add_common_arguments(parser)


def run(args):
    from toride.migrate.difftest import load_samples
    if not os.path.isfile(args.cobol):
        migrate_plugin._usage_error(f"COBOL のファイルがない: {args.cobol}")
    lang = "python" if args.python else "java"
    entry = args.python or args.java
    if not os.path.exists(entry):
        migrate_plugin._usage_error(f"翻訳がない: {entry}")
    for opt in (args.samples, args.cases):
        if opt and not os.path.isdir(opt):
            migrate_plugin._usage_error(f"ディレクトリがない: {opt}")
    cfg = migrate_plugin.common_config(args, langs=(lang,), jobs=1)
    os.makedirs(args.out, exist_ok=True)
    prog = pipeline.Program(program_name(args.cobol), os.path.abspath(args.cobol), args.samples)
    if args.cases:
        prog.extra_cases = [c.with_(id=f"case-{c.id}") for c in load_samples(args.cases)]
    translator = PairTranslator({lang: entry}, args.main_class)
    detail = pipeline.run_pipeline([prog], cfg, translator, target=f"{args.cobol} vs {entry}",
                                   log=migrate_plugin.log)
    migrate_plugin.write_detail(detail, args.out, "verify.json")
    result = pipeline.build_result(detail, args.out, plugin="verify",
                                   title="翻訳 1 組の差分検証 + SAST 差分")
    result.artifacts["詳細 (verify.json)"] = "verify.json"
    return result
