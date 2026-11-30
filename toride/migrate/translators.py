"""Translators: who produces the migrated program (DESIGN_OPTIONS.md, section 1).

    Translator.translate(cobol_path, out_dir, lang, feedback=None) -> TranslationResult

``rule``      the bundled rule-based back ends (default; free, offline, deterministic)
``provided``  bring your own translation: verify what is already in ``D/<NAME>/<lang>/``
``external``  run a command chosen by the user (e.g. a script that calls the user's AI of
              choice).  OFF unless selected.  toride ships no cloud client and needs no API
              key: the only thing that leaves this process is the argv of that command.

A translator never raises for an ordinary failure; it returns a TranslationResult whose
``status`` says what happened (``ok`` / ``unsupported`` / ``failed``).  Stdlib only.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field

LANGS = ("python", "java")
OK, UNSUPPORTED, FAILED = "ok", "unsupported", "failed"
PLACEHOLDERS = ("{src}", "{out}", "{lang}", "{feedback}", "{name}")
DEFAULT_COMMAND_TIMEOUT = 600.0
_RUNTIME_FILES = {"toride_rt.py"}          # never the entry module


@dataclass
class TranslationResult:
    status: str                    # ok | unsupported | failed
    lang: str
    out_dir: str = ""
    entry: str = ""                # python: path of the module; java: source directory
    main_class: str = "Main"       # java only
    feature: str = ""              # unsupported: which construct
    line: int = 0                  # unsupported / parse error: 1-based COBOL line (0 = unknown)
    message: str = ""
    translator: str = ""
    log: str = ""                  # tail of the external command's output (never compared)
    files: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == OK

    def to_dict(self) -> dict:
        return {"status": self.status, "lang": self.lang, "translator": self.translator,
                "out_dir": self.out_dir, "entry": self.entry, "main_class": self.main_class,
                "feature": self.feature, "line": self.line, "message": self.message,
                "log": self.log, "files": list(self.files)}


def program_name(cobol_path: str) -> str:
    """Directory-safe program name: the file stem."""
    stem = os.path.splitext(os.path.basename(cobol_path))[0]
    return re.sub(r"[^A-Za-z0-9._-]", "_", stem) or "program"


def _list_files(directory: str) -> list[str]:
    out = []
    for root, _dirs, names in os.walk(directory):
        for n in sorted(names):
            out.append(os.path.relpath(os.path.join(root, n), directory).replace(os.sep, "/"))
    return sorted(out)


def find_entry(directory: str, lang: str, name: str, main_class: str = "Main") -> tuple[str, str]:
    """Locate the contract-3 entry point in ``directory``.

    Returns ``(entry, "")`` or ``("", reason)``.  Python: the module that defines ``run``;
    Java: the directory, which must hold ``<main_class>.java``.
    """
    if not os.path.isdir(directory):
        return "", f"ディレクトリがない: {directory}"
    if lang == "java":
        for root, _dirs, names in os.walk(directory):
            if main_class + ".java" in names:
                return directory, ""
        return "", f"{main_class}.java が {directory} にない（契約 3: public static int run(...) を持つクラス）"
    names = sorted(n for n in os.listdir(directory) if n.endswith(".py") and n not in _RUNTIME_FILES)
    if not names:
        return "", f".py が {directory} にない"
    wanted = [name.lower() + ".py", name + ".py", "main.py", "Main.py"]
    for w in wanted:
        if w in names:
            return os.path.join(directory, w), ""
    with_run = []
    for n in names:
        try:
            with open(os.path.join(directory, n), encoding="utf-8", errors="replace") as fh:
                if re.search(r"^def run\s*\(", fh.read(), re.M):
                    with_run.append(n)
        except OSError:
            continue
    if len(with_run) == 1:
        return os.path.join(directory, with_run[0]), ""
    if len(names) == 1:
        return os.path.join(directory, names[0]), ""
    return "", (f"入口のモジュールを決められない（{directory} に {', '.join(names)}）。"
                f"{name.lower()}.py か main.py という名前にしてください")


class Translator:
    name = "translator"
    supports_feedback = False

    def translate(self, cobol_path: str, out_dir: str, lang: str,
                  feedback: str | None = None) -> TranslationResult:
        raise NotImplementedError

    def describe(self) -> str:
        return self.name


# --------------------------------------------------------------------------------------------
class RuleTranslator(Translator):
    """The bundled rule-based back ends.  Imported lazily: a missing or broken back end is
    reported as a failed translation of that language, not as a crash."""

    name = "rule"

    def translate(self, cobol_path, out_dir, lang, feedback=None):
        res = TranslationResult(FAILED, lang, out_dir=out_dir, translator=self.name)
        if lang not in LANGS:
            res.message = f"未知の言語: {lang}"
            return res
        try:
            from toride.migrate.cobol.errors import CobolError, UnsupportedFeature
        except Exception as e:  # noqa: BLE001 - front end missing: say so, do not crash
            res.message = f"COBOL フロントエンドを読み込めない: {type(e).__name__}: {e}"
            return res
        try:
            if lang == "python":
                from toride.migrate.backends.python.gen import translate_file
            else:
                from toride.migrate.backends.java.gen import translate_file
        except Exception as e:  # noqa: BLE001
            res.message = f"{lang} のバックエンドを読み込めない: {type(e).__name__}: {e}"
            return res
        os.makedirs(out_dir, exist_ok=True)
        try:
            path = translate_file(cobol_path, out_dir)
        except UnsupportedFeature as e:
            res.status, res.feature, res.line = UNSUPPORTED, e.feature, e.line
            res.message = str(e)
            return res
        except CobolError as e:
            res.line = e.line
            res.message = f"COBOL を読めなかった: {e}"
            return res
        except Exception as e:  # noqa: BLE001 - a back-end bug must not abort the other programs
            res.message = f"変換器の内部エラー: {type(e).__name__}: {e}"
            return res
        res.status = OK
        res.entry = out_dir if lang == "java" else os.fspath(path)
        res.files = _list_files(out_dir)
        return res


# --------------------------------------------------------------------------------------------
class ProvidedTranslator(Translator):
    """Bring your own translation: ``<provided_dir>/<NAME>/<lang>/`` is copied to the output
    tree and verified.  Nothing is generated."""

    name = "provided"

    def __init__(self, provided_dir: str, main_class: str = "Main") -> None:
        self.provided_dir = os.path.abspath(provided_dir)
        self.main_class = main_class

    def describe(self) -> str:
        return f"provided ({self.provided_dir})"

    def translate(self, cobol_path, out_dir, lang, feedback=None):
        name = program_name(cobol_path)
        res = TranslationResult(FAILED, lang, out_dir=out_dir, translator=self.name,
                                main_class=self.main_class)
        src = os.path.join(self.provided_dir, name, lang)
        if not os.path.isdir(src):
            res.message = f"持ち込みの翻訳がない: {src}"
            return res
        try:
            if os.path.abspath(src) != os.path.abspath(out_dir):
                shutil.rmtree(out_dir, ignore_errors=True)
                shutil.copytree(src, out_dir, symlinks=False,
                                ignore=shutil.ignore_patterns("__pycache__", "*.class", "*.pyc"))
        except OSError as e:
            res.message = f"持ち込みの翻訳をコピーできない: {e}"
            return res
        entry, why = find_entry(out_dir, lang, name, self.main_class)
        if not entry:
            res.message = why
            return res
        res.status, res.entry, res.files = OK, entry, _list_files(out_dir)
        return res


class PairTranslator(Translator):
    """One existing translation used in place (``toride verify``).  Nothing is copied."""

    name = "pair"

    def __init__(self, entries: dict[str, str], main_class: str = "Main") -> None:
        self.entries = {k: os.path.abspath(v) for k, v in entries.items()}
        self.main_class = main_class

    def translate(self, cobol_path, out_dir, lang, feedback=None):
        entry = self.entries.get(lang, "")
        res = TranslationResult(FAILED, lang, translator=self.name, main_class=self.main_class)
        if lang == "python":
            if not os.path.isfile(entry):
                res.message = f"Python モジュールがない: {entry}"
                return res
            res.out_dir = os.path.dirname(entry)
        else:
            _e, why = find_entry(entry, "java", "", self.main_class)
            if why:
                res.message = why
                return res
            res.out_dir = entry
        res.status, res.entry = OK, entry
        return res


# --------------------------------------------------------------------------------------------
def parse_command(template: str) -> list[str]:
    """Split the user's command template once, with shell-like quoting but WITHOUT a shell.
    Placeholders are substituted later inside the already-split argv elements, so a path
    with spaces or shell metacharacters can never become extra arguments or commands."""
    try:
        argv = shlex.split(template)
    except ValueError as e:
        raise ValueError(f"--translator-cmd を解釈できない: {e}") from e
    if not argv:
        raise ValueError("--translator-cmd が空です")
    joined = " ".join(argv)
    for needed in ("{src}", "{out}"):
        if needed not in joined:
            raise ValueError(f"--translator-cmd には {needed} が必要です（使える置き換え: "
                             + " ".join(PLACEHOLDERS) + "）")
    return argv


def substitute(argv_template: list[str], values: dict[str, str]) -> list[str]:
    out = []
    for arg in argv_template:
        # single pass, so a value that itself contains "{out}" etc. is never re-expanded
        out.append(re.sub(r"\{(src|out|lang|feedback|name)\}",
                          lambda m: values.get(m.group(1), ""), arg))
    return out


class ExternalTranslator(Translator):
    """Runs a user-supplied command.  The command receives the COBOL source path ({src}),
    the directory to write into ({out}), the target language ({lang}), the program name
    ({name}) and, in a repair round, a text file of counterexamples ({feedback}; an empty
    string on the first call).  What that command does with the source (for example sending
    it to a cloud AI) is the user's choice; toride prints a notice once."""

    name = "external"
    supports_feedback = True

    def __init__(self, command: str, timeout: float = DEFAULT_COMMAND_TIMEOUT,
                 main_class: str = "Main") -> None:
        self.command = command
        self.argv_template = parse_command(command)
        self.timeout = float(timeout)
        self.main_class = main_class
        self.uses_feedback = any("{feedback}" in a for a in self.argv_template)

    def describe(self) -> str:
        return f"external ({self.command})"

    def notice(self) -> str:
        return ("注意: --translator external — COBOL のソースを、利用者が指定した外部コマンドに渡します"
                f"（その先の送信先は利用者の責任。toride 自身は何も送信しません）: {self.command}")

    def translate(self, cobol_path, out_dir, lang, feedback=None):
        name = program_name(cobol_path)
        res = TranslationResult(FAILED, lang, out_dir=out_dir, translator=self.name,
                                main_class=self.main_class)
        os.makedirs(out_dir, exist_ok=True)
        argv = substitute(self.argv_template, {
            "src": os.path.abspath(cobol_path), "out": os.path.abspath(out_dir), "lang": lang,
            "name": name, "feedback": os.path.abspath(feedback) if feedback else ""})
        try:
            proc = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=self.timeout, shell=False,
                                  start_new_session=True)
        except subprocess.TimeoutExpired:
            res.message = f"外部コマンドが時間切れ（{self.timeout:g} 秒）"
            return res
        except OSError as e:
            res.message = f"外部コマンドを起動できない: {e}"
            return res
        res.log = proc.stdout.decode("utf-8", "replace")[-2000:]
        if proc.returncode != 0:
            res.message = f"外部コマンドが終了コード {proc.returncode} で失敗"
            return res
        entry, why = find_entry(out_dir, lang, name, self.main_class)
        if not entry:
            res.message = "外部コマンドは成功したが翻訳が見つからない: " + why
            return res
        res.status, res.entry, res.files = OK, entry, _list_files(out_dir)
        return res
