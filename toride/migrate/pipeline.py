"""Plugin C pipeline: translate -> build -> differential test -> SAST diff, per program.

    detail = run_pipeline(programs, config, translator)      # plain dict, JSON-serialisable
    result = build_result(detail, out_dir)                    # toride.core.result.PluginResult

What a status claims (see docs/MIGRATE.md):
    verified          0 differences on N compared inputs.  NOT a proof of equivalence.
    different         at least one input where the migrated program behaves differently
    unsupported       the rule-based translator met a construct outside its subset (feature + line)
    translate-failed  no translation was produced (parse error, missing file, command failed)
    build-failed      the translation does not compile / load
    no-reference      the original could not be built (no cobc, or it does not compile):
                      the translation is delivered but UNVERIFIED
    not-compared      the original completed none of the inputs: nothing was compared
    internal-error    toride itself failed on this program (reported, never hidden)

One failing program never aborts the others.  Stdlib only; nothing here opens a socket.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from toride.core.result import Finding, PluginResult, Table
from toride.migrate import translators as tr_mod
from toride.migrate.translators import LANGS, Translator, TranslationResult, program_name

COBOL_EXTENSIONS = (".cob", ".cbl", ".cobol")
STRATEGIES = ("random", "boundary", "coverage")

VERIFIED, DIFFERENT, UNSUPPORTED = "verified", "different", "unsupported"
TRANSLATE_FAILED, BUILD_FAILED = "translate-failed", "build-failed"
NO_REFERENCE, NOT_COMPARED, INTERNAL_ERROR = "no-reference", "not-compared", "internal-error"
# worst first: the status of a program migrated to several languages is the worst of them
STATUS_ORDER = (DIFFERENT, INTERNAL_ERROR, BUILD_FAILED, TRANSLATE_FAILED, UNSUPPORTED,
                NO_REFERENCE, NOT_COMPARED, VERIFIED)
SEVERITY = {DIFFERENT: "high", INTERNAL_ERROR: "high", BUILD_FAILED: "high",
            TRANSLATE_FAILED: "medium", UNSUPPORTED: "medium", NO_REFERENCE: "medium",
            NOT_COMPARED: "medium"}
NOT_A_PROOF = "同じと証明したわけではない"
UNVERIFIED = "UNVERIFIED（未検証）"
MAX_REPAIR_ROUNDS = 5


def verified_wording(n: int) -> str:
    return f"{n} 件の入力で差なし（{NOT_A_PROOF}）"


@dataclass
class Config:
    langs: tuple[str, ...] = ("python",)
    strategies: tuple[str, ...] = STRATEGIES
    budget: int = 300                 # cases per strategy
    seed: int = 0
    malformed_rate: float = 0.0
    timeout: float = 5.0              # seconds per test case
    program_timeout: float = 900.0    # soft wall-clock limit per program
    jobs: int = 2                     # programs processed in parallel
    repair_rounds: int = 0
    sast: bool = True
    use_samples: bool = True
    max_failures: int = 20            # failing cases kept (and saved) per strategy
    cache_dir: str | None = None
    out: str = "."

    def to_dict(self) -> dict:
        return {"langs": list(self.langs), "strategies": list(self.strategies),
                "budget": self.budget, "seed": self.seed, "malformed_rate": self.malformed_rate,
                "timeout": self.timeout, "program_timeout": self.program_timeout,
                "jobs": self.jobs, "repair_rounds": self.repair_rounds, "sast": self.sast,
                "use_samples": self.use_samples}


@dataclass
class Program:
    name: str
    source: str
    samples_dir: str | None = None
    extra_cases: list = field(default_factory=list)     # TestCase objects supplied by the caller


# --------------------------------------------------------------------------------------------
# discovery
# --------------------------------------------------------------------------------------------
def discover_programs(path: str, exclude: tuple[str, ...] = ()) -> list[Program]:
    """A single COBOL file, or every ``*.cob / *.cbl / *.cobol`` under a directory.

    Corpus layout ``<NAME>/<NAME>.cob`` (or a directory holding exactly one program) with
    ``sample/`` or ``samples_extra/`` next to the source: those samples become seed inputs.
    Hidden directories and ``exclude`` (e.g. the output directory) are skipped.
    """
    path = os.path.abspath(path)
    excluded = [os.path.abspath(e) for e in exclude if e]
    sources: list[str] = []
    if os.path.isfile(path):
        sources.append(path)
    elif os.path.isdir(path):
        for root, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                             and os.path.join(root, d) not in excluded)
            for n in sorted(names):
                if n.lower().endswith(COBOL_EXTENSIONS):
                    sources.append(os.path.join(root, n))
    per_dir: dict[str, int] = {}
    for s in sources:
        per_dir[os.path.dirname(s)] = per_dir.get(os.path.dirname(s), 0) + 1
    programs, used = [], set()
    for s in sources:
        d = os.path.dirname(s)
        name = program_name(s)
        if name in used:            # same stem in two directories: keep both, visibly
            base = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.relpath(os.path.splitext(s)[0],
                                                                     path if os.path.isdir(path) else d))
            name, i = base, 2
            while name in used:
                name, i = f"{base}_{i}", i + 1
        used.add(name)
        samples = None
        alone = per_dir[d] == 1 or os.path.basename(d) == os.path.splitext(os.path.basename(s))[0]
        if alone and any(os.path.isdir(os.path.join(d, x)) for x in ("sample", "samples_extra")):
            samples = d
        programs.append(Program(name, s, samples))
    return programs


def _rel(path: str, base: str) -> str:
    """``path`` relative to ``base`` when it lies inside it, with forward slashes."""
    if not path:
        return path
    try:
        r = os.path.relpath(os.path.abspath(path), os.path.abspath(base))
    except ValueError:
        return path
    return path if r.startswith("..") else r.replace(os.sep, "/")


def _count_lines(path: str) -> int:
    try:
        with open(path, "rb") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def _show(data: bytes, limit: int = 3000) -> str:
    text = bytes(data[:limit]).decode("ascii", "backslashreplace")
    text = "".join(ch if ch in "\n\t" or " " <= ch <= "~" else f"\\x{ord(ch):02x}" for ch in text)
    if len(data) > limit:
        text += f"\n... (あと {len(data) - limit} バイト)"
    return text


# --------------------------------------------------------------------------------------------
# test inputs (generated once per program, shared by every target language)
# --------------------------------------------------------------------------------------------
def _build_cases(prog: Program, cfg: Config, deadline: float, notes: list[str]):
    """Returns (groups, coverage_dict_or_None, probe_mode).  ``groups`` is a list of
    (name, [TestCase]).  Runs the instrumented original to guide the coverage strategy and
    to report the COBOL line coverage reached by ALL generated inputs together."""
    from toride.migrate import difftest as dt
    from toride.migrate.difftest.targets import TargetSetupError

    spec = dt.extract_input_spec(prog.source)
    samples: list = []
    if cfg.use_samples and prog.samples_dir:
        try:
            samples = dt.load_samples(prog.samples_dir)
        except Exception as e:  # noqa: BLE001 - a broken sample directory is not fatal
            notes.append(f"サンプル入力を読めなかった: {type(e).__name__}: {e}")
    samples = list(samples) + list(prog.extra_cases)
    groups: list[tuple[str, list]] = []
    if samples:
        groups.append(("sample", samples))

    probe = None
    try:
        probe = dt.CobolCoverageProbe(prog.source, cache_dir=cfg.cache_dir, timeout=cfg.timeout).prepare()
        probe.reset()
    except (TargetSetupError, OSError) as e:
        notes.append(f"COBOL のカバレッジを測れない: {str(e).splitlines()[0]}")
        probe = None
    try:
        def timed(it):
            for c in it:
                if time.monotonic() > deadline:
                    notes.append("プログラムごとの制限時間に達したので入力の生成を打ち切った")
                    return
                yield c

        if probe is not None:
            for c in timed(samples):
                probe.run(c)
        for strat in cfg.strategies:
            if cfg.budget <= 0:
                break
            if strat == "coverage":
                if probe is None:
                    notes.append("coverage 方式は、カバレッジを測れないので実行しなかった")
                    continue
                cases = list(timed(dt.generate("coverage", spec, cfg.budget, cfg.seed,
                                               feedback=probe.signature, samples=samples)))
            else:
                cases = list(timed(dt.generate(strat, spec, cfg.budget, cfg.seed, samples=samples,
                                               malformed_rate=cfg.malformed_rate)))
                if probe is not None:
                    for c in timed(cases):
                        probe.run(c)
            groups.append((strat, cases))
        coverage = None
        if probe is not None and probe.runs:
            try:
                coverage = probe.line_coverage().to_dict()
            except TargetSetupError as e:
                notes.append(f"カバレッジの集計に失敗: {str(e).splitlines()[0]}")
        return groups, coverage, (probe.mode if probe is not None else None)
    finally:
        if probe is not None:
            probe.close()


# --------------------------------------------------------------------------------------------
# one candidate
# --------------------------------------------------------------------------------------------
def _make_candidate(tr: TranslationResult, cfg: Config):
    from toride.migrate import difftest as dt
    if tr.lang == "python":
        return dt.PythonTarget(tr.entry, timeout=cfg.timeout)
    return dt.JavaTarget(tr.entry, tr.main_class, cache_dir=cfg.cache_dir, timeout=cfg.timeout)


def _counterexample_details(ref, cand, report, limit: int = 5) -> list[dict]:
    """Input / expected / actual of the first failures, minimized when possible."""
    out = []
    for f in report.failures[:limit]:
        case = f.minimized or f.case
        try:
            ro, co = (ref.run(case), cand.run(case)) if f.minimized is not None else (f.reference, f.candidate)
        except Exception:  # noqa: BLE001
            case, ro, co = f.case, f.reference, f.candidate
        diff = f.minimized_diff if (f.minimized is not None and f.minimized_diff) else f.diff
        out.append({"id": f.case.id, "origin": f.case.origin, "kind": f.kind,
                    "minimized": f.minimized is not None, "case": case, "expected": ro,
                    "actual": co, "diff": diff.render()})
    return out


def render_counterexamples(name: str, lang: str, details: list[dict], total_different: int,
                           build_error: str = "") -> str:
    """Plain text for people and for the external translator's ``{feedback}`` file."""
    lines = [f"# toride: counterexamples for {name} ({lang})",
             "# expected = the original COBOL program (built by cobc); actual = the migrated program.",
             "# Compared byte for byte: stdout, exit code, files written to the working directory.", ""]
    if build_error:
        lines += ["## BUILD FAILED: the migrated program did not compile / load", build_error.strip(), ""]
    if details:
        lines.append(f"{total_different} input(s) differ; showing {len(details)}"
                     " (minimized where possible).")
    for i, d in enumerate(details, 1):
        case, ro, co = d["case"], d["expected"], d["actual"]
        lines += ["", f"## counterexample {i}: {d['id']} ({d['origin']}, {d['kind']}"
                      f"{', minimized' if d['minimized'] else ''})",
                  "### input: stdin", _show(case.stdin) or "(empty)"]
        for fname, data in sorted(case.files.items()):
            lines += [f"### input: file {fname}", _show(data) or "(empty)"]
        lines += ["### expected: stdout", _show(ro.stdout) or "(empty)",
                  f"### expected: exit code\n{ro.exit_code}"]
        for fname, data in sorted(ro.files.items()):
            lines += [f"### expected: file {fname}", _show(data) or "(empty)"]
        lines += ["### actual: stdout", _show(co.stdout) or "(empty)",
                  f"### actual: exit code\n{co.exit_code}"]
        for fname, data in sorted(co.files.items()):
            lines += [f"### actual: file {fname}", _show(data) or "(empty)"]
        if co.timed_out:
            lines.append("### actual: TIMED OUT")
        if co.error:
            lines += ["### actual: error", str(co.error)]
        if co.stderr_tail:
            lines += ["### actual: stderr (tail)", co.stderr_tail[-1500:]]
        lines += ["### first difference", d["diff"]]
    return "\n".join(lines) + "\n"


def _test_candidate(ref, cand, groups, cfg: Config, deadline: float, notes: list[str]):
    """Differential test over every group.  Returns (total DiffReport, per-group dicts)."""
    from toride.migrate import difftest as dt
    from toride.migrate.difftest.engine import DiffReport

    total = DiffReport(reference_name="cobol", candidate_name=getattr(cand, "name", ""))
    per_group: dict[str, dict] = {}
    cut = [False]

    def timed(cases):
        for c in cases:
            if time.monotonic() > deadline:
                cut[0] = True
                return
            yield c

    for gname, cases in groups:
        rep = dt.differential_test(ref, cand, timed(cases), max_failures=cfg.max_failures,
                                   max_minimize=5)
        d = rep.to_dict()
        d["generated"] = len(cases)
        per_group[gname] = d
        total.merge(rep)
    if cut[0]:
        notes.append("プログラムごとの制限時間に達したので突き合わせを打ち切った（比べた件数は表のとおり）")
    return total, per_group


def _sast(prog: Program, tr: TranslationResult, cfg: Config, cobol_report, out: str) -> dict:
    from toride.migrate import sast
    target = tr.entry if (tr.translator == "pair" and tr.lang == "python") else (tr.out_dir or tr.entry)
    after = sast.scan_python(target) if tr.lang == "python" else sast.scan_java(target)
    diff = sast.sast_diff(cobol_report, after)
    d = diff.to_dict()
    findings = []
    for f in diff.to_plugin_result(prog.name).findings:
        fd = {"id": f.id, "severity": f.severity, "title": f.title, "detail": f.detail,
              "location": f.location, "introduced": f.id.startswith("SAST-INTRODUCED")}
        path, _, line = f.location.rpartition(":")
        if path and os.path.isabs(path):
            fd["location"] = f"{_rel(path, out)}:{line}"
        findings.append(fd)
    return {"introduced": diff.introduced_count, "decidable": diff.decidable, "clean": diff.clean,
            "verdict": diff.verdict, "problems": list(diff.problems), "findings": findings,
            "carried_over_categories": len(diff.carried_over), "diff": d}


def _migrate_lang(prog: Program, lang: str, cfg: Config, translator: Translator,
                  reference: Callable[[], tuple], get_groups: Callable[[], list],
                  cobol_sast: Callable[[], object], deadline: float) -> dict:
    """``reference()`` -> (CobolTarget or None, why not); built lazily, only once a
    translation exists, and shared by every language of the program."""
    from toride.migrate.difftest import save_failures
    from toride.migrate.difftest.targets import TargetSetupError

    t0 = time.monotonic()
    out = cfg.out
    notes: list[str] = []
    res: dict = {"lang": lang, "status": INTERNAL_ERROR, "message": "", "notes": notes,
                 "compared": 0, "different": 0, "equal": 0, "reference_timeout": 0,
                 "reference_error": 0, "strategies": {}, "counterexamples": [],
                 "counterexample_dir": "", "repair": [], "sast": None, "migrated_dir": ""}
    in_place = translator.name == "pair"
    out_dir = "" if in_place else os.path.join(out, "migrated", prog.name, lang)
    cex_dir = os.path.join(out, "counterexamples", prog.name, lang)
    if translator.name in ("rule", "external") and os.path.isdir(out_dir):
        shutil.rmtree(out_dir, ignore_errors=True)      # never mistake a stale translation for a new one
    shutil.rmtree(cex_dir, ignore_errors=True)

    tr = translator.translate(prog.source, out_dir, lang)
    rounds = 0
    while True:
        res["translation"] = tr.to_dict()
        res["translation"]["out_dir"] = _rel(tr.out_dir, out)
        res["translation"]["entry"] = _rel(tr.entry, out)
        res["migrated_dir"] = _rel(tr.out_dir, out) if tr.ok else ""
        res["compared"] = res["different"] = res["equal"] = 0
        res["strategies"], res["counterexamples"], res["counterexample_dir"] = {}, [], ""
        feedback_text = ""
        if tr.status == tr_mod.UNSUPPORTED:
            res["status"] = UNSUPPORTED
            res["message"] = f"未対応の構文: {tr.feature}（{os.path.basename(prog.source)} の {tr.line} 行目）" \
                if tr.line else f"未対応の構文: {tr.feature}（行は不明）"
            break
        if not tr.ok:
            res["status"], res["message"] = TRANSLATE_FAILED, tr.message
            break
        ref, ref_error = reference()
        # ---- build ----
        cand = _make_candidate(tr, cfg)
        build_error = ""
        try:
            cand.prepare()
        except TargetSetupError as e:
            build_error = str(e)
        except Exception as e:  # noqa: BLE001
            build_error = f"{type(e).__name__}: {e}"
        try:
            if build_error:
                res["status"] = BUILD_FAILED
                res["message"] = "移行後のコードをビルドできない: " + build_error.strip().splitlines()[0][:300]
                res["build_error"] = build_error[-4000:]
                feedback_text = render_counterexamples(prog.name, lang, [], 0, build_error[-4000:])
            elif ref is None:
                res["status"] = NO_REFERENCE
                res["message"] = (f"{UNVERIFIED}: 元の COBOL を実行できないので検証できなかった（{ref_error}）。"
                                  "翻訳は出力したが、動作が同じかどうかは一切確かめていない")
            else:
                total, per_group = _test_candidate(ref, cand, get_groups(), cfg, deadline, notes)
                res["strategies"] = per_group
                for k in ("compared", "different", "equal", "reference_timeout", "reference_error",
                          "candidate_error", "candidate_timeout"):
                    res[k] = getattr(total, k)
                if total.different:
                    res["status"] = DIFFERENT
                    details = _counterexample_details(ref, cand, total)
                    text = render_counterexamples(prog.name, lang, details, total.different)
                    paths = save_failures(total, cex_dir)
                    with open(os.path.join(cex_dir, "README.txt"), "w", encoding="utf-8") as fh:
                        fh.write(text)
                    res["counterexamples"] = [_rel(p, out) for p in paths]
                    res["counterexample_dir"] = _rel(cex_dir, out)
                    res["first_diff"] = details[0]["diff"] if details else ""
                    res["message"] = (f"比べた {total.compared} 件のうち {total.different} 件で動作が違う"
                                      f"（反例: {_rel(cex_dir, out)}/）")
                    feedback_text = text
                elif total.compared == 0:
                    res["status"] = NOT_COMPARED
                    res["message"] = (f"比べられた入力が 0 件（生成 {total.total} 件、元が時間切れ "
                                      f"{total.reference_timeout}・異常終了 {total.reference_error}）。"
                                      "動作が同じかどうかは確かめられていない")
                else:
                    res["status"] = VERIFIED
                    res["message"] = verified_wording(total.compared)
        finally:
            cand.close()
        # ---- repair loop (external translator only, only when asked) ----
        if (feedback_text and translator.supports_feedback and rounds < cfg.repair_rounds
                and time.monotonic() < deadline):
            rounds += 1
            fb_dir = os.path.join(out, "feedback", prog.name, lang)
            os.makedirs(fb_dir, exist_ok=True)
            fb_path = os.path.join(fb_dir, f"round-{rounds}.txt")
            with open(fb_path, "w", encoding="utf-8") as fh:
                fh.write(feedback_text)
            res["repair"].append({"round": rounds, "status_before": res["status"],
                                  "different_before": res["different"],
                                  "feedback": _rel(fb_path, out)})
            tr = translator.translate(prog.source, out_dir, lang, feedback=fb_path)
            continue
        break
    for r in res["repair"]:
        r.setdefault("status_after", None)
    if res["repair"]:
        res["repair"][-1]["status_after"] = res["status"]
        for a, b in zip(res["repair"], res["repair"][1:]):
            a["status_after"] = b["status_before"]
        notes.append(f"外部翻訳の直しを {len(res['repair'])} 回依頼した（最後の状態: {res['status']}）")
    # ---- SAST diff (static: also done when the program could not be verified) ----
    if cfg.sast and tr.ok:
        try:
            res["sast"] = _sast(prog, tr, cfg, cobol_sast(), out)
        except Exception as e:  # noqa: BLE001
            res["sast"] = {"introduced": 0, "decidable": False, "clean": False, "findings": [],
                           "verdict": f"SAST 差分を実行できなかった: {type(e).__name__}: {e}",
                           "problems": [str(e)], "error": True}
    res["seconds"] = round(time.monotonic() - t0, 2)
    return res


# --------------------------------------------------------------------------------------------
# one program
# --------------------------------------------------------------------------------------------
def migrate_program(prog: Program, cfg: Config, translator: Translator) -> dict:
    """Never raises: an unexpected failure becomes status ``internal-error``."""
    t0 = time.monotonic()
    deadline = t0 + cfg.program_timeout
    info: dict = {"name": prog.name, "source": prog.source, "lines": _count_lines(prog.source),
                  "samples_dir": prog.samples_dir, "status": INTERNAL_ERROR, "langs": {},
                  "reference": {"status": "not-needed", "message": ""}, "coverage": None,
                  "cases_generated": {}, "notes": []}
    ref_holder: dict = {}
    try:
        from toride.migrate import difftest as dt
        from toride.migrate.difftest import targets as dt_targets
        from toride.migrate import sast

        def reference():
            """(target or None, why not) - built once, on first use."""
            if "ref" not in ref_holder:
                ref, why = None, ""
                try:
                    ref = dt.CobolTarget(prog.source, cache_dir=cfg.cache_dir, timeout=cfg.timeout)
                    ref.prepare()
                    info["reference"] = {"status": "ok", "message": ""}
                except dt_targets.TargetSetupError as e:
                    ref = None
                    if not dt_targets.cobc_available():
                        why = "cobc（GnuCOBOL）が見つからない"
                        info["reference"] = {"status": "no-cobc", "message": why}
                    else:
                        first = [ln for ln in str(e).splitlines() if ln.strip()]
                        why = "元の COBOL が cobc でコンパイルできない: " + " / ".join(first[:3])[:400]
                        info["reference"] = {"status": "compile-failed", "message": str(e)[-4000:]}
                ref_holder["ref"], ref_holder["why"] = ref, why
            return ref_holder["ref"], ref_holder["why"]

        def groups():
            if "groups" not in ref_holder:
                g, cov, mode = _build_cases(prog, cfg, deadline, info["notes"])
                ref_holder["groups"] = g
                info["coverage"] = cov
                info["coverage_probe"] = mode
                info["cases_generated"] = {n: len(c) for n, c in g}
            return ref_holder["groups"]

        def cobol_sast():
            if "sast" not in ref_holder:
                ref_holder["sast"] = sast.scan_cobol(prog.source)
            return ref_holder["sast"]

        for lang in cfg.langs:
            try:
                info["langs"][lang] = _migrate_lang(prog, lang, cfg, translator, reference,
                                                    groups, cobol_sast, deadline)
            except Exception as e:  # noqa: BLE001
                info["langs"][lang] = {
                    "lang": lang, "status": INTERNAL_ERROR, "compared": 0, "different": 0,
                    "message": f"toride の内部エラー: {type(e).__name__}: {e}",
                    "traceback": traceback.format_exc()[-3000:], "notes": [], "sast": None,
                    "counterexamples": [], "counterexample_dir": "", "migrated_dir": "", "repair": [],
                    "strategies": {}}
    except Exception as e:  # noqa: BLE001
        info["notes"].append(f"toride の内部エラー: {type(e).__name__}: {e}")
        info["traceback"] = traceback.format_exc()[-3000:]
    finally:
        ref = ref_holder.get("ref")
        if ref is not None:
            try:
                ref.close()
            except Exception:  # noqa: BLE001
                pass
    statuses = [r["status"] for r in info["langs"].values()] or [INTERNAL_ERROR]
    info["status"] = min(statuses, key=STATUS_ORDER.index)
    info["seconds"] = round(time.monotonic() - t0, 2)
    return info


# --------------------------------------------------------------------------------------------
# all programs
# --------------------------------------------------------------------------------------------
def _tools() -> dict:
    from toride.migrate.difftest import targets as t
    from toride.migrate.difftest.coverage import gcov_available
    info = {"cobc": t.cobc_available(), "javac": t.javac_available(), "gcov": gcov_available(),
            "python": sys.version.split()[0]}
    if info["cobc"]:
        info["cobc_version"] = t.cobc_version()
    return info


def run_pipeline(programs: list[Program], cfg: Config, translator: Translator, *,
                 target: str = "", log: Callable[[str], None] | None = None) -> dict:
    """Migrate + verify every program.  Returns the full machine-readable detail."""
    say = log or (lambda _m: None)
    t0 = time.monotonic()
    lock = threading.Lock()
    done = [0]

    def work(prog: Program) -> dict:
        try:
            info = migrate_program(prog, cfg, translator)
        except BaseException as e:  # noqa: BLE001 - last line of defence: keep the other programs
            if isinstance(e, KeyboardInterrupt):
                raise
            info = {"name": prog.name, "source": prog.source, "lines": 0, "status": INTERNAL_ERROR,
                    "langs": {}, "notes": [f"toride の内部エラー: {type(e).__name__}: {e}"],
                    "reference": {"status": "unknown", "message": ""}, "coverage": None,
                    "cases_generated": {}, "seconds": 0.0}
        with lock:
            done[0] += 1
            parts = [f"{lang}={r['status']}" + (f"({r['compared']})" if r.get("compared") else "")
                     for lang, r in info["langs"].items()]
            say(f"[{done[0]}/{len(programs)}] {info['name']}: {' '.join(parts) or info['status']}"
                f" ({info['seconds']:.1f}s)")
        return info

    jobs = max(1, min(int(cfg.jobs), len(programs) or 1))
    if jobs == 1:
        results = [work(p) for p in programs]
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(work, programs))

    counts = {s: 0 for s in STATUS_ORDER}
    for r in results:
        counts[r["status"]] += 1
    lang_rows = [lr for r in results for lr in r["langs"].values()]
    compared = sum(lr.get("compared", 0) for lr in lang_rows)
    introduced = sum((lr.get("sast") or {}).get("introduced", 0) for lr in lang_rows)
    sast_unchecked = sum(1 for lr in lang_rows if lr.get("sast") and not lr["sast"].get("decidable"))
    cov = [r["coverage"]["line_percent"] for r in results
           if r.get("coverage") and r["coverage"].get("line_percent") is not None]
    detail = {
        "schema": "toride.migrate/1",
        "target": target, "translator": translator.describe(), "config": cfg.to_dict(),
        "tools": _tools(),
        "totals": {"programs": len(results), **{s.replace("-", "_"): n for s, n in counts.items()},
                   "translations": len(lang_rows),
                   "translations_verified": sum(1 for lr in lang_rows if lr["status"] == VERIFIED),
                   "cases_compared": compared, "sast_introduced": introduced,
                   "sast_not_checked": sast_unchecked,
                   "cobol_line_coverage_mean": round(sum(cov) / len(cov), 2) if cov else None,
                   "wall_seconds": round(time.monotonic() - t0, 2)},
        "ok": bool(results) and counts[VERIFIED] == len(results) and introduced == 0,
        "note": "verified = no difference observed on the compared inputs; this is not a proof of "
                "equivalence. SAST: known patterns only; not a proof of absence of vulnerabilities.",
        "programs": results,
    }
    return detail


# --------------------------------------------------------------------------------------------
# PluginResult
# --------------------------------------------------------------------------------------------
_FIX = {
    DIFFERENT: "反例（counterexamples/ の JSON と README.txt）で違いを再現し、移行後のコードを直してから、もう一度実行する。"
               "`toride verify --cobol 元.cob --python 直した.py --cases 反例のディレクトリ` で同じ入力を流せる。",
    UNSUPPORTED: "この構文は同梱の規則ベース変換器の対象外（docs/COBOL_SUBSET.md）。人や他のツールで訳したものを "
                 "--translator provided で検証するか、--translator external を使う。",
    TRANSLATE_FAILED: "メッセージの原因を直す（持ち込みの置き場所・外部コマンドの終了コードなど）。",
    BUILD_FAILED: "移行後のコードのコンパイルエラーを直す。Java は javac / java（JDK）が要る。",
    NO_REFERENCE: "GnuCOBOL（cobc）を入れる、または元の COBOL が `cobc -x` でコンパイルできるようにしてから再実行する。"
                  "それまでは、この翻訳の動作は未検証として扱う。",
    NOT_COMPARED: "元のプログラムが完走する入力が無かった。sample/stdin.txt などで実際の入力例を与えるか、--timeout を延ばす。",
    INTERNAL_ERROR: "toride の不具合の可能性がある。migrate.json の traceback を添えて報告してください。",
}


def build_result(detail: dict, out: str, *, plugin: str = "migrate",
                 title: str = "レガシー移行 + 差分検証 + SAST 差分") -> PluginResult:
    totals = detail["totals"]
    findings: list[Finding] = []
    rows = []
    artifacts: dict[str, str] = {}
    if plugin == "migrate":
        artifacts["詳細 (migrate.json)"] = "migrate.json"
    for prog in detail["programs"]:
        cov = prog.get("coverage") or {}
        cov_txt = cov.get("line_percent")
        if cov_txt is None:
            cov_txt = f"{cov['lines_covered']} 行" if cov.get("lines_covered") else "-"
        if not prog["langs"]:
            rows.append([prog["name"], "-", prog["status"], 0, 0, cov_txt, "-", prog.get("seconds", 0),
                         "; ".join(prog.get("notes", []))])
            findings.append(Finding(id=f"MIGRATE-{prog['name']}-{INTERNAL_ERROR}", severity="high",
                                    title=f"{prog['name']}: {INTERNAL_ERROR}",
                                    detail="\n".join(prog.get("notes", [])), fix=_FIX[INTERNAL_ERROR],
                                    location=_rel(prog["source"], os.getcwd())))
        for lang, lr in prog["langs"].items():
            status = lr["status"]
            sast = lr.get("sast")
            sast_txt = "-" if not sast else (sast["introduced"] if sast.get("decidable") else "未検査")
            memo = lr.get("message", "")
            extra = list(lr.get("notes", [])) + list(prog.get("notes", []))
            rows.append([prog["name"], lang, status, lr.get("compared", 0), lr.get("different", 0),
                         cov_txt, sast_txt, lr.get("seconds", 0),
                         memo + ("".join(f" ／ {n}" for n in extra))])
            if lr.get("migrated_dir") and not os.path.isabs(lr["migrated_dir"]):
                label = "移行後のコード" if status == VERIFIED else f"移行後のコード（{status}）"
                artifacts[f"{label}: {prog['name']} ({lang})"] = lr["migrated_dir"]
            if lr.get("counterexample_dir"):
                artifacts[f"反例: {prog['name']} ({lang})"] = lr["counterexample_dir"] + "/README.txt"
            if status != VERIFIED:
                det = [memo]
                loc = _rel(prog["source"], os.getcwd())
                tr = lr.get("translation") or {}
                if status == UNSUPPORTED and tr.get("line"):
                    loc = f"{loc}:{tr['line']}"
                if status == DIFFERENT and lr.get("first_diff"):
                    det.append("最初の反例（最小化後）:\n" + lr["first_diff"])
                if status == BUILD_FAILED and lr.get("build_error"):
                    det.append(lr["build_error"][-1500:])
                if tr.get("log") and status == TRANSLATE_FAILED:
                    det.append("外部コマンドの出力（末尾）:\n" + tr["log"])
                if lr.get("traceback"):
                    det.append(lr["traceback"])
                det += extra
                findings.append(Finding(
                    id=f"MIGRATE-{prog['name']}-{lang}-{status}", severity=SEVERITY[status],
                    title=f"{prog['name']} ({lang}): {status}", detail="\n".join(d for d in det if d),
                    fix=_FIX[status], location=loc))
            if sast:
                for f in sast.get("findings", []):
                    if not f.get("introduced"):
                        continue        # carried-over items stay in migrate.json and the SAST table
                    findings.append(Finding(
                        id=f"MIGRATE-{prog['name']}-{lang}-{f['id']}", severity=f["severity"],
                        title=f"{prog['name']} ({lang}): {f['title']}", detail=f["detail"],
                        fix="移行後のコードの該当箇所を直す（元の COBOL には無かった分類の検出）。",
                        location=f["location"]))
                if not sast.get("decidable"):
                    findings.append(Finding(
                        id=f"MIGRATE-{prog['name']}-{lang}-SAST-NOT-CHECKED", severity="low",
                        title=f"{prog['name']} ({lang}): SAST 差分を判定できなかった",
                        detail=sast.get("verdict", "")))

    n, ver = totals["programs"], totals["verified"]
    others = [f"{s} {totals[s.replace('-', '_')]}" for s in STATUS_ORDER
              if s != VERIFIED and totals[s.replace("-", "_")]]
    if n == 0:
        summary = "COBOL のプログラム（*.cob / *.cbl / *.cobol）が見つからなかった"
    else:
        summary = (f"{n} 本中 verified {ver} 本" + (f"、{'、'.join(others)}" if others else "")
                   + f"。比べた入力は合計 {totals['cases_compared']} 件。"
                   + f"SAST の持ち込み {totals['sast_introduced']} 件"
                   + (f"（判定できず {totals['sast_not_checked']}）" if totals["sast_not_checked"] else "")
                   + f"。verified は「試した入力で差が見つからなかった」という意味で、{NOT_A_PROOF}。")
        if totals["no_reference"]:
            summary += f" no-reference の翻訳は {UNVERIFIED}。"
    metrics = {"programs": n, "verified": ver, "different": totals["different"],
               "unsupported": totals["unsupported"], "build_failed": totals["build_failed"],
               "translate_failed": totals["translate_failed"], "no_reference": totals["no_reference"],
               "not_compared": totals["not_compared"], "internal_error": totals["internal_error"],
               "cases_compared": totals["cases_compared"],
               "cobol_line_coverage_mean_percent": totals["cobol_line_coverage_mean"],
               "sast_introduced": totals["sast_introduced"], "wall_seconds": totals["wall_seconds"]}
    cfg = detail["config"]
    table = Table(
        title="プログラムごとの結果",
        columns=["プログラム", "言語", "状態", "比べた件数", "違い", "COBOL 行カバレッジ %", "SAST 持ち込み", "秒", "メモ"],
        rows=rows,
        note=(f"翻訳: {detail['translator']}／入力: {', '.join(cfg['strategies'])} 各 {cfg['budget']} 件 + サンプル、"
              f"seed {cfg['seed']}、malformed-rate {cfg['malformed_rate']}。"
              f"比較は stdout・終了コード・書かれたファイルのバイト完全一致。verified は「試した入力で差なし」の意味で、{NOT_A_PROOF}。"
              "カバレッジは元の COBOL の行で、生成した全入力の合計。"))
    tables = [table]
    sast_rows = []
    for prog in detail["programs"]:
        for lang, lr in prog["langs"].items():
            for c in ((lr.get("sast") or {}).get("diff") or {}).get("categories", []):
                sast_rows.append([prog["name"], lang, c.get("status", ""), c.get("cwe", ""),
                                  c.get("title", c.get("category", "")),
                                  c.get("before_count", len(c.get("before", []))),
                                  c.get("after_count", len(c.get("after", [])))])
    if sast_rows:
        tables.append(Table(title="SAST 差分（分類ごと）",
                            columns=["プログラム", "言語", "状態", "CWE", "分類", "前", "後"], rows=sast_rows,
                            note="introduced = 移行で新しく入った分類、carried = 元にもあった分類、removed = 移行で消えた分類。"
                                 "検査ツールの既知パターンの範囲で、脆弱性がないことの証明ではない。"))
    return PluginResult(plugin=plugin, title=title, target=detail.get("target", ""), ok=detail["ok"],
                        summary=summary, metrics=metrics, findings=findings, tables=tables,
                        artifacts=artifacts)
