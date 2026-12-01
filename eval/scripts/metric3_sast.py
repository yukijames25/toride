#!/usr/bin/env python3
"""指標 3: 脆弱性を持ち込まない (eval/PROTOCOL.md).

    python eval/scripts/metric3_sast.py --set dev --arm toride-rule --lang python \
        --out eval/results/m3-dev-toride-rule-python.json

Per program: static scan of the original COBOL and of the migrated program,
compared by weakness category (``toride.migrate.sast``), severity low and up.
For toride-rule the runtime library that ships with every migration
(toride_rt.py / TorideRt.java) is scanned too, but its findings are reported in
a separate bucket from the per-program generated code.

What a zero means: no newly introduced finding *within the known patterns of
the scanners that ran*.  It is not a proof that there is no vulnerability.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evallib as E  # noqa: E402

RUNTIME_FILES = ("toride_rt.py", "TorideRt.java")
MIN_SEVERITY = "low"


def sast():
    return E.need("toride.migrate.sast", "the SAST diff")


def is_runtime(path: str) -> bool:
    return os.path.basename(path) in RUNTIME_FILES


def split_report(report, keep):
    """The part of a scan report whose files satisfy ``keep`` (same tool statuses)."""
    S = sast()
    return S.SastReport(language=report.language, targets=list(report.targets),
                        files=[f for f in report.files if keep(f)], tools=list(report.tools),
                        findings=[f for f in report.findings if keep(f.file)])


def bucket(diff) -> dict:
    """The numbers of one before/after comparison."""
    def cats(items):
        return [{"category": c.category, "cwe": c.cwe, "before": c.before_count, "after": c.after_count,
                 "max_severity_after": c.max_severity_after,
                 "findings": [{"file": os.path.basename(f.file), "line": f.line, "rule": f.rule_id,
                               "tool": f.tool, "severity": f.severity, "cwe": f.cwe,
                               "message": f.message} for f in c.after]}
                for c in items]
    return {"decidable": diff.decidable,
            "introduced_count": diff.introduced_count,
            "introduced_cwes": sorted({c.cwe or c.category for c in diff.introduced}),
            "introduced": cats(diff.introduced),
            "carried_over_count": sum(c.after_count for c in diff.carried_over),
            "carried_over": cats(diff.carried_over),
            "removed_count": sum(c.before_count for c in diff.removed),
            "removed": [{"category": c.category, "cwe": c.cwe, "before": c.before_count}
                        for c in diff.removed],
            "increased_same_category": [{"category": c.category, "extra": c.increased}
                                        for c in diff.increased],
            "informational_after": sum(c.after_count for c in diff.informational),
            "files_after": diff.after_files,
            "verdict": diff.verdict}


def tool_statuses(tools) -> list[dict]:
    return [{"tool": t.tool, "status": t.status, "reason": t.reason, "version": t.version,
             "language": t.language, "warnings": list(t.warnings), "raw_findings": t.findings}
            for t in tools]


def one_program(job: dict) -> dict:
    S = sast()
    prog = E.Program(**job["program"])
    arm, lang = job["arm"], job["lang"]
    t0 = time.perf_counter()
    entry: dict = {"program": prog.name}
    cand = E.obtain_candidate(arm, prog, lang, job["workdir"])
    entry["candidate"] = cand.info()
    before = S.scan_cobol(prog.cobol)
    entry["before"] = {"files": len(before.files), "findings": len(before.findings),
                       "categories": sorted(before.by_category(MIN_SEVERITY)),
                       "tools": tool_statuses(before.tools)}
    if cand.problem is not None:
        entry["status"] = "no-migration"
        entry["seconds"] = round(time.perf_counter() - t0, 3)
        return entry
    scan = S.scan_python if lang == "python" else S.scan_java
    after = scan(cand.directory)
    generated = split_report(after, lambda f: not is_runtime(f))
    runtime = split_report(after, is_runtime)
    entry["status"] = "scanned"
    entry["after_files"] = sorted(os.path.basename(f) for f in after.files)
    entry["after_tools"] = tool_statuses(after.tools)
    entry["tools_not_run"] = [t.tool for t in after.tools if t.status != S.RAN]
    entry["generated"] = bucket(S.sast_diff(before, generated, min_severity=MIN_SEVERITY))
    entry["runtime_library"] = (bucket(S.sast_diff(before, runtime, min_severity=MIN_SEVERITY))
                                if runtime.files else None)
    entry["seconds"] = round(time.perf_counter() - t0, 3)
    if job["verbose"]:
        rt = entry["runtime_library"]
        E.log(f"{prog.name}: introduced {entry['generated']['introduced_count']} (generated)"
              + (f", {rt['introduced_count']} (runtime library)" if rt else "")
              + f"; carried over {entry['generated']['carried_over_count']}")
    return entry


def summarize(programs: list[dict]) -> dict:
    """Totals over the programs (pure)."""
    scanned = [p for p in programs if p["status"] == "scanned"]
    with_rt = [p for p in scanned if p.get("runtime_library")]
    rt_findings = {(f["file"], f["line"], f["rule"], c["category"])
                   for p in with_rt for c in p["runtime_library"]["introduced"] for f in c["findings"]}
    tools: dict[str, dict[str, int]] = {}
    for p in scanned:
        for t in p["after_tools"]:
            d = tools.setdefault(t["tool"], {})
            d[t["status"]] = d.get(t["status"], 0) + 1
    return {
        "programs": len(programs),
        "scanned": len(scanned),
        "no_migration": len(programs) - len(scanned),
        "generated_introduced_findings": sum(p["generated"]["introduced_count"] for p in scanned),
        "generated_programs_with_introduced": sum(1 for p in scanned
                                                  if p["generated"]["introduced_count"] > 0),
        "generated_introduced_cwes": sorted({c for p in scanned for c in p["generated"]["introduced_cwes"]}),
        "generated_carried_over_findings": sum(p["generated"]["carried_over_count"] for p in scanned),
        "generated_removed_findings": sum(p["generated"]["removed_count"] for p in scanned),
        "generated_undecidable": sum(1 for p in scanned if not p["generated"]["decidable"]),
        "runtime_library_scanned_with": len(with_rt),
        "runtime_library_introduced_findings_per_program_sum":
            sum(p["runtime_library"]["introduced_count"] for p in with_rt),
        "runtime_library_introduced_distinct_findings": len(rt_findings),
        "runtime_library_introduced_cwes": sorted({c for p in with_rt
                                                   for c in p["runtime_library"]["introduced_cwes"]}),
        "after_tool_statuses": tools,
        "programs_with_a_tool_not_run": sum(1 for p in scanned if p["tools_not_run"]),
        "min_severity": MIN_SEVERITY,
        "scope_note": "0 introduced means: none within the known patterns of the scanners that "
                      "ran; not a proof of absence. Programs without a migration are not counted as clean.",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, choices=E.SETS)
    ap.add_argument("--arm", required=True, help="baseline | toride-rule | a directory of translations")
    ap.add_argument("--lang", required=True, choices=("python", "java"))
    ap.add_argument("--workdir", help="where toride-rule translations are (re)written; give the "
                                      "metric-1 work dir to scan the very files it tested "
                                      "(translation is deterministic, so the default regenerates)")
    ap.add_argument("--programs", help="comma-separated subset (smoke runs only)")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        sast()
        if args.arm not in E.ARMS and not os.path.isdir(args.arm):
            raise E.EvalSetupError(f"--arm: not baseline, toride-rule or a directory: {args.arm}")
        if args.arm == "toride-rule":
            E.backend(args.lang)
        E.ensure_cache_ignored()
        only = E.parse_name_list(args.programs)
        programs = E.list_programs(args.set, only)
        workdir = os.path.abspath(args.workdir) if args.workdir else (
            E.default_workdir(args.set, args.arm, args.lang) if args.arm == "toride-rule" else None)
        result = E.run_header("metric3_sast", sys.argv if argv is None else argv, ("sast",))
        result.update({"set": args.set, "arm": E.arm_label(args.arm), "lang": args.lang,
                       "workdir": E.rel(workdir)})
        result.update(E.conformance(seed=E.PROTOCOL_SEED, programs_filter=bool(only)))
        jobs = [{"program": vars(p), "arm": args.arm, "lang": args.lang, "workdir": workdir,
                 "verbose": not args.quiet} for p in programs]
        t0 = time.perf_counter()
        entries = E.parallel_map(one_program, jobs, args.jobs)
        result["wall_seconds"] = round(time.perf_counter() - t0, 3)
        result["summary"] = summarize(entries)
        result["programs"] = entries
    except E.EvalSetupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    E.write_json(args.out, result)
    s = result["summary"]
    print(f"{args.set} {result['arm']} {args.lang}: scanned {s['scanned']}/{s['programs']}, introduced "
          f"{s['generated_introduced_findings']} (generated code), "
          f"{s['runtime_library_introduced_distinct_findings']} (runtime library), "
          f"tools {s['after_tool_statuses']}  -> {args.out}"
          + ("" if result["protocol_conformant"] else "   [subset: smoke]"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
