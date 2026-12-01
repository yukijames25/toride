"""toride command line. The lab (B) is a thin shell; C/D/A are plugins.

A plugin is a module `toride.<pkg>.plugin` exposing:
    NAME: str                      sub-command name
    HELP: str                      one-line help
    add_arguments(parser) -> None  argparse options
    run(args) -> PluginResult | list[PluginResult]
Results are saved under --out (default .toride/runs/<timestamp>/) and rendered to one HTML file.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib
import os
import sys

from toride import __version__
from toride.core.result import PluginResult

PLUGIN_MODULES = [
    "toride.migrate.plugin",   # C: legacy migration + differential verification
    "toride.migrate.verify_plugin",  # C: verify one existing COBOL / translation pair
    "toride.attack.plugin",    # D: attack tests against your own local app
    "toride.shield.plugin",    # A: personal security checkup (offline questionnaire)
]


def _load_plugins():
    plugins, missing = [], []
    for modname in PLUGIN_MODULES:
        try:
            plugins.append(importlib.import_module(modname))
        except ModuleNotFoundError as exc:      # plugin not installed: lab still works
            missing.append((modname, str(exc)))
    return plugins, missing


def default_run_dir() -> str:
    ts = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return os.path.join(".toride", "runs", ts)


def main(argv: list[str] | None = None) -> int:
    plugins, missing = _load_plugins()
    ap = argparse.ArgumentParser(prog="toride", description="toride (砦): ローカルで動くセキュリティ・ラボ")
    ap.add_argument("--version", action="version", version=f"toride {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    for p in plugins:
        sp = sub.add_parser(p.NAME, help=p.HELP)
        sp.add_argument("--out", default=None, help="結果を置くディレクトリ（既定: .toride/runs/<時刻>/）")
        sp.add_argument("--no-html", action="store_true", help="HTML 報告を作らない")
        p.add_arguments(sp)
        sp.set_defaults(_plugin=p)
    lp = sub.add_parser("lab", help="プラグインの一覧を表示")
    lp.set_defaults(_plugin=None)
    rp = sub.add_parser("report", help="保存済みの結果 (*.result.json) から HTML 報告を作り直す")
    rp.add_argument("run_dir")
    rp.set_defaults(_plugin=None)

    args = ap.parse_args(argv)
    if args.cmd is None:
        ap.print_help()
        return 2
    if args.cmd == "lab":
        print(f"toride {__version__} — plugins:")
        for p in plugins:
            print(f"  {p.NAME:10s} {p.HELP}")
        for modname, why in missing:
            print(f"  (unavailable) {modname}: {why}")
        return 0
    if args.cmd == "report":
        from toride.lab.report import write_report
        print(write_report(args.run_dir))
        return 0

    run_dir = args.out or default_run_dir()
    os.makedirs(run_dir, exist_ok=True)
    args.out = run_dir
    res = args._plugin.run(args)
    results = res if isinstance(res, list) else [res]
    for i, r in enumerate(results):
        assert isinstance(r, PluginResult)
        r.save(run_dir, r.plugin if i == 0 else f"{r.plugin}-{i}")
        print(f"[{r.plugin}] {'OK' if r.ok else 'ATTENTION'}: {r.summary}")
    if not args.no_html:
        try:
            from toride.lab.report import write_report
            print("report:", write_report(run_dir))
        except ModuleNotFoundError:
            pass
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
