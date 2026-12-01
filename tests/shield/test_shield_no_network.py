"""shield は何も送信しない: ネットワークのモジュールを import していないことを 2 通りに確かめる。

1. 静的: toride/shield/ の全ソースを ast で読み、禁止モジュールの import がないこと。
2. 実行時: 別プロセスで shield を最後まで動かし、sys.modules に禁止モジュールが増えていないこと。
"""
import ast
import json
import os
import subprocess
import sys

import toride.shield

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG_DIR = os.path.dirname(os.path.abspath(toride.shield.__file__))

FORBIDDEN = {"socket", "urllib", "http", "requests", "ssl",
             # 同じ理由で禁止（通信・外部プロセス・ブラウザ起動）
             "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc", "asyncio", "webbrowser",
             "subprocess", "ctypes", "urllib3", "httpx", "aiohttp"}
DYNAMIC_IMPORT_NAMES = {"__import__", "import_module", "exec", "eval"}


def _sources():
    files = []
    for root, _dirs, names in os.walk(PKG_DIR):
        files += [os.path.join(root, n) for n in names if n.endswith(".py")]
    assert any(f.endswith("plugin.py") for f in files)
    return sorted(files)


def test_static_no_network_imports():
    bad = []
    for path in _sources():
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                if name.split(".")[0] in FORBIDDEN:
                    bad.append(f"{os.path.relpath(path, REPO)}:{node.lineno}: import {name}")
            # 動的 import で静的検査をすり抜けていないこと
            if isinstance(node, ast.Name) and node.id in DYNAMIC_IMPORT_NAMES:
                bad.append(f"{os.path.relpath(path, REPO)}:{node.lineno}: {node.id}")
            if isinstance(node, ast.Attribute) and node.attr in DYNAMIC_IMPORT_NAMES:
                bad.append(f"{os.path.relpath(path, REPO)}:{node.lineno}: .{node.attr}")
    assert not bad, "shield にネットワーク関連の import があります:\n" + "\n".join(bad)


def test_static_check_detects_a_planted_import(tmp_path):
    """検査そのものが働くこと（禁止 import を書いたら見つかる）。"""
    tree = ast.parse("import os\nfrom urllib import request\nimport http.client\n")
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add((node.module or "").split(".")[0])
    assert found & FORBIDDEN == {"urllib", "http"}


def test_static_shield_imports_only_stdlib_and_toride():
    allowed_toride = ("toride.shield", "toride.core.result")
    for path in _sources():
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, "相対 import は使わない（検査を単純に保つ）"
                mods = [node.module or ""]
            for m in mods:
                top = m.split(".")[0]
                if top == "toride":
                    assert m.startswith(allowed_toride), f"{path}: {m}"
                else:
                    assert top in sys.stdlib_module_names, f"{path}: 標準ライブラリ以外の import: {m}"


RUNTIME_SCRIPT = r"""
import json, sys
before = set(sys.modules)
import argparse, os
import toride.shield.plugin as plugin
import toride.shield.scoring, toride.shield.questions

ap = argparse.ArgumentParser()
plugin.add_arguments(ap)
example, out = sys.argv[1], sys.argv[2]
plugin.run(ap.parse_args(["--example", example]))
args = ap.parse_args(["--answers", example, "--quiet"])
args.out = out
result = plugin.run(args)
result.save(out)
# 対話モードも通す（入力は固定）
replies = iter(["1"] * 3 + ["q"])
plugin.interview(lambda prompt: next(replies), lambda line: None)

forbidden = set(json.loads(sys.argv[3]))
loaded = sorted(m for m in set(sys.modules) - before if m.split(".")[0] in forbidden)
already = sorted(m for m in before if m.split(".")[0] in forbidden)
print(json.dumps({"loaded": loaded, "already": already, "findings": len(result.findings)}))
"""


def test_runtime_no_network_modules_loaded(tmp_path):
    out = tmp_path / "run"
    out.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith("_PROXY")}
    env.update(PYTHONPATH=REPO, PYTHONIOENCODING="utf-8")
    # site の .pth が余計なモジュールを読むことがあるため、-S で素の状態から始める
    p = subprocess.run(
        [sys.executable, "-S", "-c", RUNTIME_SCRIPT, str(tmp_path / "answers.json"), str(out),
         json.dumps(sorted(FORBIDDEN))],
        cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert p.returncode == 0, p.stderr
    report = json.loads(p.stdout.strip().splitlines()[-1])
    assert report["findings"] > 0, "shield が実際に動いたこと"
    assert report["already"] == [], "起動時点で禁止モジュールが読まれている（検査の前提が崩れている）"
    assert report["loaded"] == [], f"shield の実行でネットワーク関連モジュールが読み込まれました: {report['loaded']}"
