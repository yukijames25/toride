"""Run the scanners and normalise their output into a SastReport.

External tools are optional: bandit and semgrep are used when they are on PATH, otherwise their
status is ``skipped`` with the reason (never a silent pass) and toride's own stdlib checks still
run. Nothing here talks to the network:

* semgrep is given LOCAL rule files only (``rules/*.yml`` in this package), ``--metrics=off`` and
  ``--disable-version-check``, and a scrubbed environment whose proxy variables point at a dead
  loopback port, so even an unexpected request cannot leave the machine;
* bandit makes no network requests.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from typing import Iterable, Sequence

from . import cobol_checks, java_checks, python_checks
from .model import (FAILED, RAN, SEVERITIES, SKIPPED, SastFinding, SastReport, ToolStatus,
                    category_for, dedupe, normalize_cwe)

RULES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules")
PYTHON_RULES = os.path.join(RULES_DIR, "python.yml")
JAVA_RULES = os.path.join(RULES_DIR, "java.yml")

DEFAULT_TIMEOUT = 300.0        # seconds, per external tool run
VERSION_TIMEOUT = 30.0

COBOL_EXTENSIONS = cobol_checks.COBOL_EXTENSIONS
PYTHON_EXTENSIONS = (".py",)
JAVA_EXTENSIONS = (".java",)
_SKIP_DIRS = {".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv", ".tox",
              ".mypy_cache", ".pytest_cache"}
_BATCH = 400                   # files per external tool invocation (keeps argv short)

# bandit reports eval/exec as CWE-78 and XML parsing as CWE-20; map them onto our categories
BANDIT_CWE_OVERRIDE = {
    "B102": "CWE-95", "B307": "CWE-95",
    **{f"B{n}": "CWE-611" for n in (313, 314, 315, 316, 317, 318, 319, 320, 405, 406, 407, 408, 409, 410, 411)},
}
# bandit "notes" rather than weaknesses: import-time hints (B4xx), assert, try/except/pass/continue.
# They are kept in the report but as ``info`` so that they do not decide the verdict by default.
BANDIT_INFO_IDS = {"B101", "B110", "B112"} | {f"B{n}" for n in range(401, 416)}
_SEMGREP_SEVERITY = {"INFO": "info", "INVENTORY": "info", "EXPERIMENT": "info", "LOW": "low",
                     "WARNING": "medium", "MEDIUM": "medium", "ERROR": "high", "HIGH": "high",
                     "CRITICAL": "high"}
_NOT_INSTALLED = "{tool} が未導入（PATH にない）— スキップ。toride 自前の検査だけで代替"


# --------------------------------------------------------------------------------------------
# files
# --------------------------------------------------------------------------------------------
def collect_files(paths: Iterable[str], extensions: Sequence[str]) -> list[str]:
    """Absolute paths of the files under ``paths`` with one of ``extensions`` (sorted, unique).
    A path that does not exist raises FileNotFoundError: a typo must not look like a clean scan."""
    exts = tuple(e.lower() for e in extensions)
    found: set[str] = set()
    for p in paths:
        p = os.path.abspath(os.fspath(p))
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
                for n in names:
                    if n.lower().endswith(exts):
                        found.add(os.path.join(root, n))
        elif os.path.isfile(p):
            if p.lower().endswith(exts):
                found.add(p)
        else:
            raise FileNotFoundError(p)
    return sorted(found)


def _snippet(path: str, line: int, cache: dict[str, list[str]]) -> str:
    if path not in cache:
        try:
            with open(path, "rb") as fh:
                cache[path] = fh.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            cache[path] = []
    lines = cache[path]
    return lines[line - 1] if 1 <= line <= len(lines) else ""


# --------------------------------------------------------------------------------------------
# external tools
# --------------------------------------------------------------------------------------------
def find_tool(name: str) -> str | None:
    """Path of an external tool, or None. Only PATH is consulted."""
    return shutil.which(name)


def offline_env(state_dir: str | None = None) -> dict[str, str]:
    """Minimal environment for external tools: no inherited tokens, telemetry off, and every
    proxy variable pointing at a closed loopback port so that outbound HTTP(S) cannot succeed."""
    dead = "http://127.0.0.1:9"
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "SEMGREP_SEND_METRICS": "off",
        "SEMGREP_ENABLE_VERSION_CHECK": "0",
        "HTTP_PROXY": dead, "HTTPS_PROXY": dead, "ALL_PROXY": dead,
        "http_proxy": dead, "https_proxy": dead, "all_proxy": dead,
        "NO_PROXY": "", "no_proxy": "",
    }
    home = state_dir or os.environ.get("HOME", "")
    if home:
        env["HOME"] = home
    if state_dir:
        env["SEMGREP_SETTINGS_FILE"] = os.path.join(state_dir, "semgrep-settings.yml")
        env["XDG_CACHE_HOME"] = os.path.join(state_dir, "cache")
        env["XDG_CONFIG_HOME"] = os.path.join(state_dir, "config")
    for keep in ("TMPDIR", "TEMP", "TMP", "SYSTEMROOT"):
        if keep in os.environ:
            env[keep] = os.environ[keep]
    return env


def _check_local_config(config: str) -> str:
    """semgrep also accepts registry names ('auto', 'p/python', 'r/...') and URLs as --config.
    Those would fetch rules over the network, so only existing local files are allowed."""
    path = os.path.abspath(config)
    if "://" in config or not os.path.isfile(path) or not path.lower().endswith((".yml", ".yaml")):
        raise ValueError(f"semgrep config must be an existing local .yml file, got: {config!r}")
    return path


def semgrep_argv(executable: str, configs: Sequence[str], targets: Sequence[str]) -> list[str]:
    """The exact semgrep command line toride uses (asserted on by the tests)."""
    if not configs:
        raise ValueError("at least one local semgrep config is required")
    argv = [executable, "scan"]
    for c in configs:
        argv += ["--config", _check_local_config(c)]
    argv += ["--metrics=off", "--disable-version-check", "--oss-only", "--no-rewrite-rule-ids",
             "--no-git-ignore", "--json", "--quiet", "--"]
    argv += list(targets)
    return argv


def bandit_argv(executable: str, targets: Sequence[str]) -> list[str]:
    return [executable, "--format", "json", "--quiet", "--exit-zero", "--", *targets]


_VERSION_CACHE: dict[tuple[str, float], str] = {}


def _version(argv: list[str], env: dict[str, str]) -> str:
    """First line of ``tool --version`` ('' if it cannot be read). Cached per executable file."""
    try:
        key = (argv[0], os.stat(argv[0]).st_mtime)
    except OSError:
        key = (argv[0], 0.0)
    if key in _VERSION_CACHE:
        return _VERSION_CACHE[key]
    try:
        cp = subprocess.run(argv, capture_output=True, text=True, timeout=VERSION_TIMEOUT, env=env,
                            stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    text = (cp.stdout or cp.stderr or "").strip().splitlines()
    _VERSION_CACHE[key] = text[0].strip() if text else ""
    return _VERSION_CACHE[key]


def _batches(files: Sequence[str]) -> list[list[str]]:
    return [list(files[i:i + _BATCH]) for i in range(0, len(files), _BATCH)]


def _tail(text: str, limit: int = 300) -> str:
    text = " ".join((text or "").split())
    return text[-limit:]


def run_bandit(files: Sequence[str], timeout: float = DEFAULT_TIMEOUT) -> tuple[ToolStatus, list[SastFinding]]:
    exe = find_tool("bandit")
    if exe is None:
        return ToolStatus("bandit", SKIPPED, _NOT_INSTALLED.format(tool="bandit"), language="python"), []
    if not files:
        return ToolStatus("bandit", SKIPPED, "対象の Python ファイルがない", language="python"), []
    env = offline_env()
    version = _version([exe, "--version"], env)
    findings: list[SastFinding] = []
    warnings: list[str] = []
    cache: dict[str, list[str]] = {}
    argv: list[str] = []
    for batch in _batches(files):
        argv = bandit_argv(exe, batch)
        try:
            cp = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env,
                                stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return ToolStatus("bandit", FAILED, f"{timeout:g} 秒で時間切れ", version, argv[:6], language="python"), findings
        except OSError as exc:
            return ToolStatus("bandit", FAILED, f"起動できない: {exc}", version, argv[:6], language="python"), findings
        try:
            data = json.loads(cp.stdout)
        except ValueError:
            return ToolStatus("bandit", FAILED, f"JSON を読めない (exit {cp.returncode}): {_tail(cp.stderr)}",
                              version, argv[:6], language="python"), findings
        for err in data.get("errors", []):
            warnings.append(f"{err.get('filename', '?')}: {err.get('reason', '解析できない')}")
        for r in data.get("results", []):
            test_id = str(r.get("test_id", ""))
            cwe = BANDIT_CWE_OVERRIDE.get(test_id) or normalize_cwe((r.get("issue_cwe") or {}).get("id"))
            severity = str(r.get("issue_severity", "LOW")).lower()
            if severity not in SEVERITIES:
                severity = "low"
            if test_id in BANDIT_INFO_IDS:
                severity = "info"
            path = os.path.abspath(r.get("filename", ""))
            line = int(r.get("line_number") or 1)
            line_range = r.get("line_range") or [line]
            findings.append(SastFinding(
                tool="bandit", rule_id=test_id, cwe=cwe, category=category_for(cwe), severity=severity,
                file=path, line=line, message=str(r.get("issue_text", "")),
                snippet=_snippet(path, line, cache), end_line=max(line_range)))
    status = ToolStatus("bandit", RAN, "", version, argv[:6] + (["..."] if len(argv) > 6 else []),
                        warnings, len(findings), "python")
    return status, findings


def run_semgrep(files: Sequence[str], config: str, language: str,
                timeout: float = DEFAULT_TIMEOUT) -> tuple[ToolStatus, list[SastFinding]]:
    exe = find_tool("semgrep")
    if exe is None:
        return ToolStatus("semgrep", SKIPPED, _NOT_INSTALLED.format(tool="semgrep"), language=language), []
    if not files:
        return ToolStatus("semgrep", SKIPPED, "対象のファイルがない", language=language), []
    findings: list[SastFinding] = []
    warnings: list[str] = []
    cache: dict[str, list[str]] = {}
    argv: list[str] = []
    with tempfile.TemporaryDirectory(prefix="toride-semgrep-") as state:
        env = offline_env(state)
        version = _version([exe, "--version"], env)
        shown: list[str] = []
        for batch in _batches(files):
            argv = semgrep_argv(exe, [config], batch)
            shown = argv[:argv.index("--") + 1] + ["..."]
            try:
                cp = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env,
                                    stdin=subprocess.DEVNULL, cwd=state)
            except subprocess.TimeoutExpired:
                return ToolStatus("semgrep", FAILED, f"{timeout:g} 秒で時間切れ", version, shown, language=language), findings
            except OSError as exc:
                return ToolStatus("semgrep", FAILED, f"起動できない: {exc}", version, shown, language=language), findings
            try:
                data = json.loads(cp.stdout)
            except ValueError:
                return ToolStatus("semgrep", FAILED, f"JSON を読めない (exit {cp.returncode}): {_tail(cp.stderr)}",
                                  version, shown, language=language), findings
            for r in data.get("results", []):
                extra = r.get("extra") or {}
                meta = extra.get("metadata") or {}
                cwe = normalize_cwe(meta.get("cwe"))
                severity = str(meta.get("toride-severity") or "").lower()
                if severity not in SEVERITIES:
                    severity = _SEMGREP_SEVERITY.get(str(extra.get("severity", "")).upper(), "medium")
                path = os.path.abspath(os.path.join(state, r.get("path", "")))
                line = int((r.get("start") or {}).get("line") or 1)
                findings.append(SastFinding(
                    tool="semgrep", rule_id=str(r.get("check_id", "")).rsplit(".", 1)[-1], cwe=cwe,
                    category=str(meta.get("category") or "") or category_for(cwe), severity=severity,
                    file=path, line=line, message=str(extra.get("message", "")),
                    snippet=_snippet(path, line, cache),
                    end_line=int((r.get("end") or {}).get("line") or line)))
            errors = data.get("errors", [])
            fatal = [e for e in errors if str(e.get("level", "")).lower() == "error"]
            for e in errors:
                if e not in fatal:
                    warnings.append(_tail(f"{e.get('type', '')}: {e.get('message', '')}", 200))
            if cp.returncode not in (0, 1) or fatal:
                reason = "; ".join(_tail(f"{e.get('type', '')}: {e.get('message', '')}", 200) for e in fatal) \
                    or _tail(cp.stderr) or "不明なエラー"
                return ToolStatus("semgrep", FAILED, f"exit {cp.returncode}: {reason}", version, shown,
                                  warnings, len(findings), language), findings
    return ToolStatus("semgrep", RAN, "", version, shown, warnings, len(findings), language), findings


# --------------------------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------------------------
def _as_list(paths: str | os.PathLike | Iterable[str | os.PathLike]) -> list[str]:
    if isinstance(paths, (str, os.PathLike)):
        return [os.fspath(paths)]
    return [os.fspath(p) for p in paths]


def _builtin(tool: str, language: str, files: Sequence[str], module) -> tuple[ToolStatus, list[SastFinding]]:
    findings: list[SastFinding] = []
    warnings: list[str] = []
    for path in files:
        try:
            findings += module.scan_file(path)
        except SyntaxError as exc:
            warnings.append(f"{path}: 構文エラーで解析できない (line {exc.lineno})")
        except (OSError, ValueError, RecursionError) as exc:
            warnings.append(f"{path}: 読めない・解析できない ({type(exc).__name__}: {exc})")
    if not files:
        return ToolStatus(tool, SKIPPED, "対象のファイルがない", language=language), []
    return ToolStatus(tool, RAN, "", "builtin", [], warnings, len(findings), language), findings


def scan_cobol(paths, *, timeout: float = DEFAULT_TIMEOUT) -> SastReport:
    """Pattern checks on COBOL sources (.cob .cbl .cobol .cpy). No external tool exists for this
    side, so the only engine is ``toride-cobol``. ``timeout`` is accepted for API symmetry."""
    targets = _as_list(paths)
    files = collect_files(targets, COBOL_EXTENSIONS)
    status, findings = _builtin(cobol_checks.TOOL, "cobol", files, cobol_checks)
    return SastReport(language="cobol", targets=targets, files=files, tools=[status],
                      findings=dedupe(findings))


def scan_python(paths, *, timeout: float = DEFAULT_TIMEOUT, use_bandit: bool = True,
                use_semgrep: bool = True) -> SastReport:
    """bandit + semgrep (local rules) + stdlib ast checks on .py files."""
    targets = _as_list(paths)
    files = collect_files(targets, PYTHON_EXTENSIONS)
    tools: list[ToolStatus] = []
    findings: list[SastFinding] = []
    for enabled, name, run in (
            (use_bandit, "bandit", lambda: run_bandit(files, timeout)),
            (use_semgrep, "semgrep", lambda: run_semgrep(files, PYTHON_RULES, "python", timeout))):
        if enabled:
            status, got = run()
        else:
            status, got = ToolStatus(name, SKIPPED, "呼び出し側が無効にした", language="python"), []
        tools.append(status)
        findings += got
    status, got = _builtin(python_checks.TOOL, "python", files, python_checks)
    tools.append(status)
    findings += got
    return SastReport(language="python", targets=targets, files=files, tools=tools,
                      findings=dedupe(findings))


def scan_java(paths, *, timeout: float = DEFAULT_TIMEOUT, use_semgrep: bool = True) -> SastReport:
    """semgrep (local rules) + stdlib regex checks on .java files."""
    targets = _as_list(paths)
    files = collect_files(targets, JAVA_EXTENSIONS)
    if use_semgrep:
        status, findings = run_semgrep(files, JAVA_RULES, "java", timeout)
    else:
        status, findings = ToolStatus("semgrep", SKIPPED, "呼び出し側が無効にした", language="java"), []
    tools = [status]
    status, got = _builtin(java_checks.TOOL, "java", files, java_checks)
    tools.append(status)
    return SastReport(language="java", targets=targets, files=files, tools=tools,
                      findings=dedupe(findings + got))


def scan_paths(paths, *, timeout: float = DEFAULT_TIMEOUT) -> SastReport:
    """Scan whatever is under ``paths``: COBOL, Python and Java files are each sent to their
    scanners and the reports merged. With no recognised file the report has ``files == []``
    (``report.problems()`` says so) — callers must treat that as a setup error, not as clean."""
    targets = _as_list(paths)
    reports = []
    if collect_files(targets, COBOL_EXTENSIONS):
        reports.append(scan_cobol(targets, timeout=timeout))
    if collect_files(targets, PYTHON_EXTENSIONS):
        reports.append(scan_python(targets, timeout=timeout))
    if collect_files(targets, JAVA_EXTENSIONS):
        reports.append(scan_java(targets, timeout=timeout))
    if not reports:
        return SastReport(language="unknown", targets=targets)
    merged = SastReport.merge(reports)
    merged.targets = targets
    return merged
