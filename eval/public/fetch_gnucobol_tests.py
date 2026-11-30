#!/usr/bin/env python3
"""GnuCOBOL 3.1.2 のテストスイートから、移行検証の評価に使える公開プログラムを取り出す。

toride 本体は MIT、GnuCOBOL のテストは GPL。だからテスト本文はリポジトリに入れず、
このスクリプトで git 管理外のキャッシュ（eval/public/.cache/）に展開する。
コミットするのは、このスクリプトと、名前・ハッシュだけの一覧（gnucobol_manifest.json）。

使い方:
    python eval/public/fetch_gnucobol_tests.py                 # 取得 → 抽出 → 選別 → 一覧を書く
    python eval/public/fetch_gnucobol_tests.py --srcdir DIR    # 展開済みのソースを使う
    python eval/public/fetch_gnucobol_tests.py --tarball FILE  # 手元の tarball を使う
    python eval/public/fetch_gnucobol_tests.py --verify        # 一覧を書き換えず、再抽出・再検証して突き合わせる
    python eval/public/fetch_gnucobol_tests.py --extract-only  # cobc なしで抽出だけ

標準ライブラリのみ。選別（コンパイルと実行）には cobc 3.1.2 が要る。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARBALL_URL = "http://archive.ubuntu.com/ubuntu/pool/universe/g/gnucobol3/gnucobol3_3.1.2.orig.tar.xz"
TARBALL_NAME = "gnucobol3_3.1.2.orig.tar.xz"
TARBALL_SHA256 = "597005d71fd7d65b90cbe42bbfecd5a9ec0445388639404662e70d53ddf22574"
SRC_TOPDIR = "gnucobol-3.1.2"
DEFAULT_SUITE_GLOBS = ("run_*.at", "data_*.at")
MANIFEST_NAME = "gnucobol_manifest.json"
RUN_TIMEOUT_S = 5.0
COMPILE_TIMEOUT_S = 120.0

# ----------------------------------------------------------------------------
# 取得と展開
# ----------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def obtain_srcdir(cache: Path, tarball: Path | None) -> Path:
    """tarball を（なければ取得して）ハッシュ確認し、キャッシュに展開してソースの場所を返す。"""
    cache.mkdir(parents=True, exist_ok=True)
    if tarball is None:
        tarball = cache / TARBALL_NAME
        if not tarball.exists():
            print(f"download: {TARBALL_URL}", file=sys.stderr)
            tmp = tarball.with_suffix(".part")
            # 既定の User-Agent（Python-urllib）はミラーに 403 で断られることがある
            req = urllib.request.Request(TARBALL_URL, headers={"User-Agent": "fetch-gnucobol-tests/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
            tmp.replace(tarball)
    got = sha256_file(tarball)
    if got != TARBALL_SHA256:
        raise SystemExit(f"SHA-256 が一致しません: {tarball}\n  期待 {TARBALL_SHA256}\n  実際 {got}")
    dest = cache / "src"
    srcdir = dest / SRC_TOPDIR
    stamp = dest / ".unpacked-sha256"
    if not (stamp.exists() and stamp.read_text().strip() == got and srcdir.is_dir()):
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        with tarfile.open(tarball, "r:xz") as tf:
            tf.extractall(dest, filter="data")
        stamp.write_text(got + "\n")
    return srcdir


# ----------------------------------------------------------------------------
# autotest (.at) の読み取り — m4 の引用規則を必要な分だけ実装する
# ----------------------------------------------------------------------------

QUADRIGRAPHS = (("@<:@", "["), ("@:>@", "]"), ("@S|@", "$"), ("@%:@", "#"),
                ("@{:@", "("), ("@:}@", ")"), ("@&t@", ""))
MACRO_RE = re.compile(r"\b(AT_[A-Z_]+)\b")


class AtParseError(Exception):
    pass


def collect_args(text: str, pos: int) -> tuple[list[str], int]:
    """text[pos] == '(' から始まるマクロ引数を集める。m4 と同じく:
    各引数の先頭の（引用外の）空白は捨てる。[ ] は入れ子になり、いちばん外の 1 段だけ外す。
    引用外の ( ) は入れ子として数える。引用外の dnl は行末まで読み捨てる。"""
    assert text[pos] == "("
    i = pos + 1
    n = len(text)
    args: list[str] = []
    cur: list[str] = []
    paren = 0
    at_start = True
    while True:
        if i >= n:
            raise AtParseError("引数が閉じていない")
        c = text[i]
        if at_start and c in " \t\n":
            i += 1
            continue
        at_start = False
        if c == "[":
            depth = 1
            j = i + 1
            while depth:
                if j >= n:
                    raise AtParseError("[ が閉じていない")
                d = text[j]
                if d == "[":
                    depth += 1
                elif d == "]":
                    depth -= 1
                j += 1
            cur.append(text[i + 1:j - 1])
            i = j
        elif c == "(":
            paren += 1
            cur.append(c)
            i += 1
        elif c == ")":
            if paren == 0:
                args.append("".join(cur))
                return args, i + 1
            paren -= 1
            cur.append(c)
            i += 1
        elif c == "," and paren == 0:
            args.append("".join(cur))
            cur = []
            at_start = True
            i += 1
        elif c == "#":
            j = text.find("\n", i)
            j = n if j < 0 else j
            cur.append(text[i:j])
            i = j
        elif text.startswith("dnl", i) and not (i > 0 and (text[i - 1].isalnum() or text[i - 1] == "_")) \
                and not (i + 3 < n and (text[i + 3].isalnum() or text[i + 3] == "_")):
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
        else:
            cur.append(c)
            i += 1


def rescan(s: str) -> str:
    """マクロ本体に展開された引数がもう一度読まれるときの処理: 引用をもう 1 段外す
    （`data[[i]]` → `data[i]`）。引用外の # から行末は注釈としてそのまま通る。
    最後に quadrigraph（@<:@ など）を文字に戻す。"""
    out: list[str] = []
    depth = 0
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "[":
            if depth > 0:
                out.append(c)
            depth += 1
        elif c == "]":
            depth -= 1
            if depth > 0:
                out.append(c)
            elif depth < 0:
                raise AtParseError("] が余っている")
        elif c == "#" and depth == 0:
            j = s.find("\n", i)
            j = n if j < 0 else j
            out.append(s[i:j])
            i = j
            continue
        else:
            out.append(c)
        i += 1
    if depth != 0:
        raise AtParseError("[ が閉じていない（再走査）")
    r = "".join(out)
    for q, ch in QUADRIGRAPHS:
        r = r.replace(q, ch)
    return r


def parse_at(text: str) -> list[dict]:
    """.at ファイル 1 本を、AT_SETUP〜AT_CLEANUP ごとのテストケースに分ける。"""
    cases: list[dict] = []
    cur: dict | None = None
    pos = 0
    while True:
        m = MACRO_RE.search(text, pos)
        if not m:
            break
        ls = text.rfind("\n", 0, m.start()) + 1
        if "#" in text[ls:m.start()]:  # 注釈の中
            e = text.find("\n", m.end())
            pos = len(text) if e < 0 else e
            continue
        name = m.group(1)
        line = text.count("\n", 0, m.start()) + 1
        if m.end() < len(text) and text[m.end()] == "(":
            try:
                args, pos = collect_args(text, m.end())
            except AtParseError as e:
                raise AtParseError(f"{line} 行目 {name}: {e}") from None
        else:
            args, pos = [], m.end()
        if name == "AT_SETUP":
            cur = {"name": rescan(args[0]) if args else "", "line": line, "keywords": "",
                   "data": [], "checks": [], "skip_if": [], "xfail_if": [], "other": [], "problems": []}
            cases.append(cur)
            continue
        if cur is None:
            continue
        try:
            if name == "AT_CLEANUP":
                cur = None
            elif name == "AT_KEYWORDS":
                cur["keywords"] = rescan(args[0]) if args else ""
            elif name == "AT_DATA":
                raw = args[1] if len(args) > 1 else ""
                cur["data"].append({"name": rescan(args[0]), "content": rescan(raw), "line": line,
                                    "m4_ambiguous": bool(re.search(r"\b(dnl|m4_\w+|AS_[A-Z_]+|AT_[A-Z_]+)\b", raw))})
            elif name == "AT_CHECK":
                a = [rescan(x) for x in args] + [""] * 4
                cur["checks"].append({"cmd": a[0], "status": a[1].strip() or "0",
                                      "stdout": a[2], "stderr": a[3], "line": line})
            elif name == "AT_SKIP_IF":
                cur["skip_if"].append(rescan(args[0]) if args else "")
            elif name == "AT_XFAIL_IF":
                cur["xfail_if"].append(rescan(args[0]) if args else "")
            else:
                cur["other"].append(name)
        except AtParseError as e:
            cur["problems"].append(f"{line} 行目 {name}: {e}")
    return cases


# ----------------------------------------------------------------------------
# テストの形を調べる（静的）
# ----------------------------------------------------------------------------

COBOL_EXT = (".cob", ".cbl", ".cobol")
COMPILE_RE = re.compile(r"^\$COMPILE((?:\s+-\S+)*)\s+([\w.-]+)\s*$")
RUN_RE = re.compile(r"^(?:\$COBCRUN_DIRECT\s+)?\./([\w-]+)\s*$")
HARMLESS_FLAG_RE = re.compile(r"^-(w|W[\w=-]*)$")  # 警告の出し方だけを変える
FREE_DIRECTIVE_RE = re.compile(
    r"(>>\s*SOURCE\s+(FORMAT\s+)?(IS\s+)?FREE|\$\s*SET\s+SOURCEFORMAT\s*\"?\s*FREE|>>\s*SET\s+SOURCEFORMAT\s*\"?\s*FREE)", re.I)


def slugify(s: str, limit: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return (s[:limit].rstrip("-")) or "x"


def shape(case: dict) -> dict:
    """テストが「COBOL ソース 1 本を素直に翻訳して 1 回動かす」形かを調べる。
    返り値: reasons（外す理由）, source, test_flags, format, expected_exit, expected_stdout。"""
    reasons: list[str] = []
    info: dict = {"reasons": reasons, "source": None, "test_flags": [], "format": "fixed",
                  "expected_exit": None, "expected_stdout": None, "expected_stderr": ""}
    if case["problems"]:
        reasons.append("parse-problem")
    if any(d["m4_ambiguous"] for d in case["data"]):
        reasons.append("m4-macro-in-body")
    if case["xfail_if"]:
        reasons.append("xfail")
    cob = [d for d in case["data"] if d["name"].lower().endswith(COBOL_EXT)]
    other = [d for d in case["data"] if not d["name"].lower().endswith(COBOL_EXT)]
    if len(cob) == 0:
        reasons.append("no-cobol-source")
    elif len(cob) > 1:
        reasons.append("multiple-cobol-sources")
    if other:
        reasons.append("extra-data-or-c-files")
    if len(cob) == 1:
        info["source"] = cob[0]["name"]
        if FREE_DIRECTIVE_RE.search(cob[0]["content"]):
            info["format"] = "free"
    compiles, runs, rest = [], [], []
    for ch in case["checks"]:
        cmd = ch["cmd"].strip()
        if cmd.startswith("$COMPILE ") or cmd.startswith("$COMPILE\t"):
            compiles.append(ch)
        elif RUN_RE.match(cmd):
            runs.append(ch)
        else:
            rest.append(ch)
    if rest:
        if any(re.match(r"^\s*[A-Za-z_][A-Za-z0-9_]*=", c["cmd"]) for c in rest):
            reasons.append("env-var-in-command")
        elif any("$RUN_PROG_MANUAL" in c["cmd"] for c in rest):
            reasons.append("manual-screen-test")
        else:
            reasons.append("other-commands")
    if len(compiles) != 1:
        reasons.append("no-plain-compile" if not compiles else "multiple-compiles")
    else:
        m = COMPILE_RE.match(compiles[0]["cmd"].strip())
        if not m:
            reasons.append("compile-command-not-plain")
        else:
            flags = m.group(1).split()
            info["test_flags"] = flags
            if m.group(2) != info["source"]:
                reasons.append("compile-command-not-plain")
            if "-free" in flags:
                info["format"] = "free"
            if any(f != "-free" and not HARMLESS_FLAG_RE.match(f) for f in flags):
                reasons.append("special-compile-flags")
            if compiles[0]["status"] != "0":
                reasons.append("compile-expected-to-fail")
    if len(runs) != 1:
        reasons.append("no-run" if not runs else "multiple-runs")
    else:
        r = runs[0]
        m = RUN_RE.match(r["cmd"].strip())
        if info["source"] and m.group(1) != Path(info["source"]).stem:
            reasons.append("run-command-not-plain")
        if not re.fullmatch(r"\d+", r["status"]):
            reasons.append("exit-code-not-literal")
        else:
            info["expected_exit"] = int(r["status"])
        if r["stdout"].strip() in ("ignore", "stdout", "expout", "stdout-nolog", "ignore-nolog"):
            reasons.append("stdout-not-literal")
        else:
            info["expected_stdout"] = r["stdout"]
        info["expected_stderr"] = r["stderr"]
    return info


# ----------------------------------------------------------------------------
# COBOL ソースの字面を調べる（正規表現の水準。構文解析はしない）
# ----------------------------------------------------------------------------

LITERAL_RE = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")
WORD_RE = re.compile(r"[A-Z0-9][A-Z0-9_$-]*")

VERBS = """ACCEPT ADD ALLOCATE ALTER CALL CANCEL CLOSE COMMIT COMPUTE CONTINUE DELETE DISPLAY DIVIDE
ENTRY EVALUATE EXIT FREE GENERATE GO GOBACK IF INITIALIZE INITIATE INSPECT JSON MERGE MOVE MULTIPLY
OPEN PERFORM RAISE READ RELEASE RETURN REWRITE ROLLBACK SEARCH SET SORT START STOP STRING SUBTRACT
TERMINATE TRANSFORM UNLOCK UNSTRING USE WRITE XML""".split()

NONDETERMINISTIC_WORDS = {
    "CURRENT-DATE", "WHEN-COMPILED", "RANDOM", "SECONDS-PAST-MIDNIGHT", "FORMATTED-CURRENT-DATE",
    "LOCALE-DATE", "LOCALE-TIME", "LOCALE-COMPARE", "LOCALE-TIME-FROM-SECONDS",
    "MONETARY-DECIMAL-POINT", "MONETARY-THOUSANDS-SEPARATOR", "NUMERIC-DECIMAL-POINT",
    "NUMERIC-THOUSANDS-SEPARATOR", "CURRENCY-SYMBOL", "FORMATTED-TIME", "FORMATTED-DATETIME",
    "MODULE-DATE", "MODULE-TIME", "MODULE-PATH", "MODULE-SOURCE", "MODULE-FORMATTED-DATE",
    "MODULE-CALLER-ID", "MODULE-ID",
}
ENV_WORDS = {"ENVIRONMENT-NAME", "ENVIRONMENT-VALUE", "ARGUMENT-NUMBER", "ARGUMENT-VALUE", "COMMAND-LINE"}
SCREEN_WORDS = {"SCREEN", "CRT", "CURSOR", "BLINK", "HIGHLIGHT", "LOWLIGHT", "REVERSE-VIDEO", "BELL",
                "FOREGROUND-COLOR", "BACKGROUND-COLOR", "EOL", "EOS"}
REPORT_WORDS = {"REPORT", "REPORTS", "RD", "INITIATE", "GENERATE", "TERMINATE"}
SORT_WORDS = {"SORT", "MERGE", "RELEASE", "RETURN", "SD"}
CALL_WORDS = {"CALL", "CANCEL", "CHAIN", "CHAINING", "ENTRY"}

# docs/COBOL_SUBSET.md（v1）に書いてある語だけ。迷う語は入れない（保守的）。
SUBSET_WORDS = set("""
IDENTIFICATION DIVISION PROGRAM-ID ENVIRONMENT INPUT-OUTPUT FILE-CONTROL SELECT ASSIGN TO ORGANIZATION
IS LINE SEQUENTIAL FILE STATUS DATA SECTION FD WORKING-STORAGE PROCEDURE
PIC PICTURE USAGE DISPLAY COMP BINARY COMP-4 COMP-3 PACKED-DECIMAL SIGN LEADING TRAILING SEPARATE
OCCURS TIMES INDEXED BY REDEFINES VALUE VALUES FILLER JUSTIFIED JUST RIGHT BLANK WHEN
ZERO ZEROS ZEROES SPACE SPACES HIGH-VALUE HIGH-VALUES LOW-VALUE LOW-VALUES QUOTE QUOTES ALL THRU THROUGH
MOVE INITIALIZE SET TRUE UP DOWN ADD SUBTRACT MULTIPLY DIVIDE FROM INTO GIVING REMAINDER COMPUTE
ROUNDED ON SIZE ERROR NOT END-ADD END-SUBTRACT END-MULTIPLY END-DIVIDE END-COMPUTE
IF ELSE END-IF THEN EQUAL GREATER LESS THAN OR AND NUMERIC ALPHABETIC POSITIVE NEGATIVE
EVALUATE ALSO OTHER END-EVALUATE PERFORM UNTIL WITH TEST BEFORE AFTER VARYING END-PERFORM
GO EXIT PARAGRAPH CONTINUE NEXT SENTENCE STOP RUN RETURN-CODE NO ADVANCING END-DISPLAY
ACCEPT END-ACCEPT STRING DELIMITED POINTER OVERFLOW END-STRING UNSTRING TALLYING END-UNSTRING
INSPECT REPLACING CONVERTING FIRST INITIAL FOR OPEN INPUT OUTPUT EXTEND READ AT END END-READ
WRITE END-WRITE CLOSE RECORD SEARCH END-SEARCH ASCENDING DESCENDING KEY FUNCTION
""".split())
SUBSET_FUNCTIONS = {"LENGTH", "UPPER-CASE", "LOWER-CASE", "MOD", "REM", "INTEGER", "INTEGER-PART",
                    "MAX", "MIN", "NUMVAL", "ABS", "REVERSE", "TRIM"}


def strip_source(src: str, fmt: str) -> str:
    """注釈と文字列定数を落とし、大文字にした本文を返す（字面の検査用）。"""
    lines = []
    for ln in src.split("\n"):
        if fmt == "fixed":
            ln = ln.expandtabs(8)
            if len(ln) > 6 and ln[6] in "*/":
                continue
            ln = ln[7:72] if len(ln) > 6 and ln[6] in "-dD " else ln[6:72]
        ln = LITERAL_RE.sub('""', ln)
        k = ln.find("*>")
        if k >= 0:
            ln = ln[:k]
        lines.append(ln)
    return "\n".join(lines).upper()


def banned_features(body: str, words: set[str]) -> list[str]:
    """選別条件 (d): 再現できない・対象外の機能を字面で見つける。"""
    r = []
    if words & CALL_WORDS:
        r.append("uses-call")
    if words & SORT_WORDS:
        r.append("uses-sort")
    if words & SCREEN_WORDS or re.search(r"\b(DISPLAY|ACCEPT)\b[^.]*?\bAT\s+(LINE\b|COLUMN\b|COL\b|\d)", body):
        r.append("uses-screen")
    if words & REPORT_WORDS:
        r.append("uses-report-writer")
    if "RELATIVE" in words or re.search(r"\bINDEXED\b(?!\s+BY\b)", body):
        r.append("uses-indexed-or-relative-file")
    if re.search(r"\bACCEPT\b[^.]*?\bFROM\b", body):
        r.append("uses-accept-from")
    if words & ENV_WORDS or re.search(r"\bENVIRONMENT\b(?!\s+DIVISION\b)", body):
        r.append("uses-environment")
    if words & NONDETERMINISTIC_WORDS:
        r.append("uses-time-locale-random")
    return r


def subset_check(src: str, body: str, fmt: str, reserved: set[str] | None) -> tuple[bool, list[str]]:
    """docs/COBOL_SUBSET.md の範囲に収まっていそうかを、字面だけで保守的に見る。
    予約語（cobc --list-reserved）のうち範囲表にない語が 1 つでもあれば範囲外とする。"""
    why: list[str] = []
    if reserved is None:
        return False, ["reserved-word-list-unavailable"]
    if fmt != "fixed":
        why.append("free-format")
    if ">>" in body or re.search(r"^\s*\$", body, re.M):
        why.append("directive")
    if len(re.findall(r"\bPROGRAM-ID\b", body)) != 1 or re.search(r"\bFUNCTION-ID\b", body):
        why.append("not-single-program")
    if re.search(r"\b(N|X|B|H|Z|NX|BX|L)\"\"", body):
        why.append("special-literal")
    if re.search(r"\b\d+(\.\d+)?E[+-]?\d", body):
        why.append("float-literal")
    if re.search(r"^\s*(66|78)\s", body, re.M):
        why.append("level-66-78")
    for m in re.finditer(r"\bPIC(?:TURE)?\s+(?:IS\s+)?(\S+)", body):
        pic = m.group(1).rstrip(".")
        if re.search(r"[^9XASVZ*,.+$B0/()\d CRD-]", pic):
            why.append("pic:" + pic[:12])
            break
    for m in re.finditer(r"\bPOINTER\b", body):
        if not re.search(r"\bWITH\s+$", body[max(0, m.start() - 12):m.start()]):
            why.append("word:POINTER")
            break
    if fmt == "fixed":
        ind = {ln.expandtabs(8)[6] for ln in src.split("\n") if len(ln.expandtabs(8)) > 6}
        if "-" in ind:
            why.append("continuation-line")
        if ind & {"D", "d"}:
            why.append("debugging-line")
    if re.search(r'""[-A-Z0-9]|[-A-Z0-9]""', body):
        why.append("literal-adjacent-to-word")
    if "&" in body:
        why.append("concatenation-operator")
    if not re.search(r"\bPROGRAM-ID\s*\.\s*[A-Z0-9-]+\s*\.", body):
        why.append("program-id-clause")
    # PIC 文字列は語として数えない。1 文字の語（X, Y など文脈依存の予約語）は利用者の名前とみなす
    toks = [t for t in WORD_RE.findall(re.sub(r"\b(PIC(?:TURE)?)\s+(?:IS\s+)?\S+", r"\1 ", body)) ]
    bad_words, bad_funcs = set(), set()
    for i, t in enumerate(toks):
        if i and toks[i - 1] == "FUNCTION":
            if t not in SUBSET_FUNCTIONS:
                bad_funcs.add(t)
            continue
        if len(t) > 1 and t in reserved and t not in SUBSET_WORDS:
            bad_words.add(t)
    why += ["word:" + w for w in sorted(bad_words)]
    why += ["function:" + f for f in sorted(bad_funcs)]
    return (not why), why


def reserved_words(cobc: str) -> set[str] | None:
    try:
        out = subprocess.run([cobc, "--list-reserved"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    words = set()
    for ln in out.splitlines()[1:]:
        p = ln.split()
        if len(p) >= 2 and p[1] in ("Yes", "No") and WORD_RE.fullmatch(p[0]):
            words.add(p[0])
    return words or None


# ----------------------------------------------------------------------------
# 実機での確認（cobc -x で翻訳し、空の標準入力で 2 回動かす）
# ----------------------------------------------------------------------------


def clean_env() -> dict:
    """COB_* などを持ち込まない最小の環境。"""
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C", "TZ": "UTC", "HOME": "/nonexistent"}


def validate(cobc: str, source_name: str, source: bytes, fmt: str, exp_exit: int, exp_stdout: bytes) -> str | None:
    """問題なければ None、あれば外す理由を返す。"""
    env = clean_env()
    exe = Path(source_name).stem
    with tempfile.TemporaryDirectory(prefix="toride-gc-") as td:
        d1, d2 = Path(td, "a"), Path(td, "b")
        d1.mkdir()
        d2.mkdir()
        (d1 / source_name).write_bytes(source)
        cmd = [cobc, "-x"] + (["-free"] if fmt == "free" else []) + [source_name]
        try:
            c = subprocess.run(cmd, cwd=d1, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=COMPILE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return "compile-failed-plain-cobc"
        if c.returncode != 0 or not (d1 / exe).exists():
            return "compile-failed-plain-cobc"
        shutil.copy2(d1 / exe, d2 / exe)
        (d1 / source_name).unlink()
        outs = []
        for d in (d1, d2):  # 2 回目は別の空ディレクトリで（1 回目が作ったファイルに頼らせない）
            try:
                r = subprocess.run(["./" + exe], cwd=d, env=env, capture_output=True,
                                   stdin=subprocess.DEVNULL, timeout=RUN_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                return "run-timeout"
            outs.append((r.returncode, r.stdout))
        if outs[0] != outs[1]:
            return "nondeterministic"
        if outs[0][0] != exp_exit:
            return "exit-code-mismatch"
        if outs[0][1] != exp_stdout:
            return "stdout-mismatch"
    return None


# ----------------------------------------------------------------------------
# 全体の流れ
# ----------------------------------------------------------------------------


def enc(s: str) -> bytes:
    # .at は ASCII 以外のバイトを含みうるので、latin-1 で 1 バイト = 1 文字として往復させる
    return s.encode("latin-1")


def extract_all(srcdir: Path, outdir: Path, suite_globs) -> list[dict]:
    """全ケースを outdir/<suite>/<nnn>-<slug>/ に書き出し、ケースの一覧を返す。"""
    atdir = srcdir / "tests" / "testsuite.src"
    if not atdir.is_dir():
        raise SystemExit(f"テストスイートが見つかりません: {atdir}")
    files = sorted({p for g in suite_globs for p in atdir.glob(g)})
    if outdir.exists():
        shutil.rmtree(outdir)
    result = []
    for at in files:
        suite = at.stem
        cases = parse_at(at.read_bytes().decode("latin-1"))
        for n, case in enumerate(cases, 1):
            info = shape(case)
            cid = f"{n:03d}-{slugify(case['name'])}"
            cdir = outdir / suite / cid
            cdir.mkdir(parents=True)
            for d in case["data"]:
                fn = re.sub(r"[^\w.#-]", "_", d["name"]) or "_"
                (cdir / fn).write_bytes(enc(d["content"]))
            if info["expected_stdout"] is not None:
                (cdir / "expected.stdout").write_bytes(enc(info["expected_stdout"]))
            meta = {
                "suite": suite, "id": cid, "name": case["name"], "at_file": f"tests/testsuite.src/{at.name}",
                "line": case["line"], "keywords": case["keywords"],
                "data_files": [d["name"] for d in case["data"]],
                "checks": [{"cmd": c["cmd"], "status": c["status"]} for c in case["checks"]],
                "skip_if": case["skip_if"], "xfail": bool(case["xfail_if"]),
                "source": info["source"], "format": info["format"], "compile_flags": info["test_flags"],
                "expected_exit": info["expected_exit"],
                "expected_stderr_nonempty": bool(info["expected_stderr"].strip()),
                "shape_reasons": info["reasons"],
            }
            (cdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            result.append({"suite": suite, "id": cid, "case": case, "info": info, "dir": cdir})
    return result


def select(items: list[dict], cobc: str | None, jobs: int) -> tuple[list[dict], dict, dict]:
    reserved = reserved_words(cobc) if cobc else None
    selected, primary, occurrences = [], {}, {}
    todo = []
    for it in items:
        info, case = it["info"], it["case"]
        reasons = list(info["reasons"])
        src = body = None
        if info["source"]:
            src = next(d["content"] for d in case["data"] if d["name"] == info["source"])
            body = strip_source(src, info["format"])
            it["words"] = set(WORD_RE.findall(body))
            reasons += banned_features(body, it["words"])
        it.update(src=src, body=body, reasons=reasons)
        if not reasons:
            todo.append(it)

    def run(it):
        i = it["info"]
        return validate(cobc, i["source"], enc(it["src"]), i["format"], i["expected_exit"], enc(i["expected_stdout"]))

    if todo and not cobc:
        raise SystemExit("cobc が見つかりません（選別には GnuCOBOL 3.1.2 が必要。抽出だけなら --extract-only）")
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        for it, why in zip(todo, ex.map(run, todo)):
            if why:
                it["reasons"].append(why)
    for it in items:
        mp = it["dir"] / "meta.json"
        meta = json.loads(mp.read_text(encoding="utf-8"))
        meta["selected"] = not it["reasons"]
        meta["reject_reasons"] = it["reasons"]
        mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        if it["reasons"]:
            primary[it["reasons"][0]] = primary.get(it["reasons"][0], 0) + 1
            for r in it["reasons"]:
                occurrences[r] = occurrences.get(r, 0) + 1
            continue
        info, case, src, body = it["info"], it["case"], it["src"], it["body"]
        ok, why = subset_check(src, body, info["format"], reserved)
        tags = []
        if info["format"] == "free":
            tags.append("free-format")
        if case["skip_if"]:
            tags.append("has-skip-if")
        if info["expected_stderr"].strip():
            tags.append("test-expects-stderr")
        if info["expected_exit"]:
            tags.append("nonzero-exit")
        if re.search(r"\bSELECT\b", body):
            tags.append("uses-files")
        if re.search(r"\bACCEPT\b", body):
            tags.append("reads-stdin")
        if any(f != "-free" for f in info["test_flags"]):
            tags.append("test-warning-flags")
        b = enc(src)
        selected.append({
            "suite": it["suite"], "id": it["id"], "name": case["name"], "line": case["line"],
            "source": info["source"], "format": info["format"],
            "sha256": hashlib.sha256(b).hexdigest(), "lines": src.count("\n"),
            "expected_exit": info["expected_exit"],
            "expected_stdout_sha256": hashlib.sha256(enc(info["expected_stdout"])).hexdigest(),
            "features": sorted(it["words"] & set(VERBS)), "tags": tags,
            "in_subset_guess": ok, "out_of_subset_why": why,
        })
    return selected, dict(sorted(primary.items(), key=lambda kv: (-kv[1], kv[0]))), dict(sorted(occurrences.items()))


def cobc_version(cobc: str) -> str:
    try:
        return subprocess.run([cobc, "--version"], capture_output=True, text=True, timeout=30).stdout.splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return "unknown"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GnuCOBOL 3.1.2 のテストスイートから評価用プログラムを取り出して選別する")
    ap.add_argument("--cache", type=Path, default=HERE / ".cache", help="キャッシュの場所（git 管理外）")
    ap.add_argument("--tarball", type=Path, help="手元の gnucobol3_3.1.2.orig.tar.xz（SHA-256 を確認する）")
    ap.add_argument("--srcdir", type=Path, help="展開済みの gnucobol-3.1.2 ディレクトリ（取得と展開を省く）")
    ap.add_argument("--suites", nargs="*", default=list(DEFAULT_SUITE_GLOBS), help="対象の .at（glob）")
    ap.add_argument("--manifest", type=Path, default=HERE / MANIFEST_NAME)
    ap.add_argument("--cobc", default="cobc")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--extract-only", action="store_true", help="抽出だけ（cobc 不要、一覧は書かない）")
    ap.add_argument("--verify", action="store_true", help="一覧を書き換えず、再抽出・再検証した結果と突き合わせる")
    a = ap.parse_args(argv)

    srcdir = a.srcdir if a.srcdir else obtain_srcdir(a.cache, a.tarball)
    outdir = a.cache / "gnucobol-tests"
    items = extract_all(srcdir, outdir, a.suites)
    if a.extract_only:
        print(f"extracted={len(items)} dir={outdir}")
        return 0
    cobc = shutil.which(a.cobc)
    selected, primary, occurrences = select(items, cobc, a.jobs)
    manifest = {
        "corpus": "GnuCOBOL 3.1.2 testsuite (tests/testsuite.src)",
        "license_note": "テスト本文は GPL-3.0-or-later（GnuCOBOL）。このリポジトリには含めない。ここにあるのは名前とハッシュだけ。",
        "tarball_url": TARBALL_URL, "tarball_sha256": TARBALL_SHA256,
        "suites": sorted({it["suite"] for it in items}),
        "validated_with": cobc_version(cobc),
        "counts": {"extracted": len(items), "selected": len(selected), "rejected": len(items) - len(selected),
                   "in_subset_guess": sum(1 for s in selected if s["in_subset_guess"])},
        "rejected_by_primary_reason": primary,
        "rejected_reason_occurrences": occurrences,
        "selected": selected,
    }
    c = manifest["counts"]
    summary = (f"extracted={c['extracted']} selected={c['selected']} rejected={c['rejected']} "
               f"in_subset_guess={c['in_subset_guess']}")
    text = json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"
    if a.verify:
        if not a.manifest.exists():
            print(f"VERIFY FAIL {summary} (一覧がない: {a.manifest})")
            return 1
        old = json.loads(a.manifest.read_text(encoding="utf-8"))
        ignore = ("validated_with",)
        same = all(old.get(k) == v for k, v in manifest.items() if k not in ignore)
        if same:
            print(f"VERIFY OK {summary} manifest={a.manifest.name}")
            return 0
        o = {(s["suite"], s["id"]): s["sha256"] for s in old.get("selected", [])}
        n = {(s["suite"], s["id"]): s["sha256"] for s in selected}
        print(f"VERIFY FAIL {summary} only_in_manifest={len(o.keys() - n.keys())} "
              f"only_now={len(n.keys() - o.keys())} "
              f"hash_changed={sum(1 for k in o.keys() & n.keys() if o[k] != n[k])}")
        for k in sorted(o.keys() ^ n.keys())[:20]:
            print("  differs:", "/".join(k))
        return 1
    a.manifest.write_text(text, encoding="utf-8")
    print(f"{summary} manifest={a.manifest} cache={outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
