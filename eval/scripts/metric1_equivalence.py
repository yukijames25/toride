#!/usr/bin/env python3
"""指標 1: 動作が同じと確かめられた割合 (eval/PROTOCOL.md).

    python eval/scripts/metric1_equivalence.py --set dev --arm toride-rule --lang python \
        --out eval/results/m1-dev-toride-rule-python.json

A program is *verified* iff translation and build succeeded, suite V has at
least one comparable case, and no case differs.  Programs that could not be
translated or built stay in the denominator.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evallib as E  # noqa: E402

MAX_COUNTEREXAMPLES = 3


def _clip(text: str, n: int = 700) -> str:
    return text if len(text) <= n else text[:n] + f" ... [{len(text) - n} more chars]"


def counterexamples(report) -> list[dict]:
    """First failures: ids and a short diff text (minimized when the minimizer shrank it)."""
    out = []
    for f in report.failures[:MAX_COUNTEREXAMPLES]:
        e = {"id": f.case.id, "origin": f.case.origin, "kind": f.kind,
             "channels": f.diff.channel_names, "input_bytes": f.case.size(),
             "diff": _clip(f.diff.render()), "minimized": None}
        if f.minimized is not None and f.minimized_diff is not None:
            m = f.minimized
            e["minimized"] = {"id": m.id, "input_bytes": m.size(),
                              "case": m.to_dict() if m.size() <= 2048 else None,
                              "diff": _clip(f.minimized_diff.render())}
        out.append(e)
    return out


def run_suite(dt, cobol: str, streams: list, target, timeout, *, minimize: int) -> dict:
    cases = [c for s in streams for c in s.cases]
    with E.CachedReference(cobol, streams, timeout) as ref:
        t0 = time.perf_counter()
        report = dt.differential_test(ref, target, cases, minimize=minimize > 0,
                                      max_minimize=minimize, max_failures=MAX_COUNTEREXAMPLES)
        out = E.report_counts(report)
        out["counterexamples"] = counterexamples(report)
        out["candidate_seconds"] = round(report.candidate_seconds, 3)
        out["seconds"] = round(time.perf_counter() - t0, 3)
        out["minimizer_reference_runs"] = ref.live_runs
    return out


def unrun_suite(streams: list) -> dict:
    """Counts for a program without a runnable candidate: nothing was compared."""
    return {"total": sum(len(s.cases) for s in streams), "compared": 0, "equal": 0, "different": 0,
            "reference_error": sum(s.summary()["reference_error"] for s in streams),
            "reference_timeout": sum(s.summary()["reference_timeout"] for s in streams),
            "candidate_error": 0, "candidate_timeout": 0, "by_origin": {}, "channels": {},
            "counterexamples": [], "seconds": 0.0, "not_run": True}


def one_program(job: dict) -> dict:
    prog = E.Program(**job["program"])
    arm, lang, budget, seed, timeout = job["arm"], job["lang"], job["budget"], job["seed"], job["timeout"]
    dt = E.difftest()
    t_start = time.perf_counter()
    entry: dict = {"program": prog.name, "cobol": E.rel(prog.cobol),
                   "cobol_sha256": E.sha256_file(prog.cobol)}
    say = E.log if job["verbose"] else (lambda *a: None)

    keys = E.v_keys(budget, seed) + [E.h_key(budget, seed)]
    t0 = time.perf_counter()
    streams = E.build_streams(prog, keys, cache_root=job["cache_root"], timeout=timeout, say=say)
    suite_seconds = time.perf_counter() - t0
    v = [streams[k] for k in E.v_keys(budget, seed)]
    h = [streams[E.h_key(budget, seed)]]
    entry["suite"] = {
        "v_sha256": E.suite_digest(v), "h_sha256": E.suite_digest(h),
        "streams": {s.strategy: s.summary() for s in v + h},
        "v_reference_comparable": sum(s.comparable() for s in v),
        "h_reference_comparable": sum(s.comparable() for s in h),
        "v_cobol_line_coverage": E.union_coverage([s.meta.get("coverage") for s in v]),
    }

    cand = E.obtain_candidate(arm, prog, lang, job["workdir"])
    target = None
    if cand.problem is None:
        t0 = time.perf_counter()
        target, err = E.make_target(cand, timeout)
        build_seconds = time.perf_counter() - t0
        if target is None:
            cand.problem, cand.stage, cand.error = "build-failed", "build", err
    else:
        build_seconds = 0.0
    entry["candidate"] = cand.info()

    if target is None:
        entry["v"], entry["h"] = unrun_suite(v), unrun_suite(h)
    else:
        try:
            entry["v"] = run_suite(dt, prog.cobol, v, target, timeout, minimize=MAX_COUNTEREXAMPLES)
            entry["h"] = run_suite(dt, prog.cobol, h, target, timeout, minimize=1)
        finally:
            target.close()
    entry["status"] = E.classify(cand.problem, entry["v"]["compared"], entry["v"]["different"])
    entry["h_status"] = E.classify(cand.problem, entry["h"]["compared"], entry["h"]["different"])
    entry["timings"] = {"suite_seconds": round(suite_seconds, 3),
                        "translate_seconds": round(cand.seconds, 3),
                        "build_seconds": round(build_seconds, 3),
                        "v_seconds": entry["v"]["seconds"], "h_seconds": entry["h"]["seconds"],
                        "total_seconds": round(time.perf_counter() - t_start, 3)}
    say(f"{prog.name}: {entry['status']} (V {entry['v']['equal']}/{entry['v']['compared']} equal, "
        f"H {entry['h']['equal']}/{entry['h']['compared']}; {entry['timings']['total_seconds']}s)")
    return entry


def summarize(programs: list[dict]) -> dict:
    """Primary number and the secondary numbers of PROTOCOL 指標 1 (pure)."""
    total = len(programs)
    by_status = {s: 0 for s in E.STATUSES}
    for p in programs:
        by_status[p["status"]] += 1
    verified = by_status["verified"]
    v_equal = sum(p["v"]["equal"] for p in programs)
    v_compared = sum(p["v"]["compared"] for p in programs)
    v_all = sum(p["suite"]["v_reference_comparable"] for p in programs)
    h_equal = sum(p["h"]["equal"] for p in programs)
    h_compared = sum(p["h"]["compared"] for p in programs)
    h_all = sum(p["suite"]["h_reference_comparable"] for p in programs)
    return {
        "programs": total,
        "verified": verified,
        "verified_rate": E.ratio(verified, total),
        "by_status": by_status,
        "unsupported_features": sorted({p["candidate"]["unsupported_feature"] for p in programs
                                        if p["status"] == "unsupported"}),
        # secondary
        "h_no_difference": sum(1 for p in programs if p["h_status"] == "verified"),
        "verified_and_h_no_difference": sum(1 for p in programs if p["status"] == "verified"
                                            and p["h_status"] == "verified"),
        "v_case_agreement_compared": E.ratio(v_equal, v_compared),
        "v_case_agreement_all_programs": E.ratio(v_equal, v_all),
        "h_case_agreement_compared": E.ratio(h_equal, h_compared),
        "h_case_agreement_all_programs": E.ratio(h_equal, h_all),
        "definitions": {
            "verified": "translated + built, >= 1 comparable case in V, 0 differing cases",
            "h_no_difference": "translated + built, >= 1 comparable case in H, 0 differing cases",
            "case_agreement_compared": "equal cases / compared cases, over programs that could be run",
            "case_agreement_all_programs": "equal cases / cases the reference completed, over ALL "
                                           "programs (cases of programs without a runnable candidate "
                                           "count as not equal)",
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, choices=E.SETS)
    ap.add_argument("--arm", required=True,
                    help="baseline | toride-rule | a directory of provided translations "
                         "(<dir>/<NAME>/<lang>/...)")
    ap.add_argument("--lang", required=True, choices=("python", "java"))
    ap.add_argument("--budget", type=int, default=E.PROTOCOL_BUDGET,
                    help="cases per generated strategy in V, and size of H")
    ap.add_argument("--seed", type=int, default=E.PROTOCOL_SEED)
    ap.add_argument("--jobs", type=int, default=1, help="programs processed in parallel")
    ap.add_argument("--programs", help="comma-separated subset (smoke runs only)")
    ap.add_argument("--workdir", help="where toride-rule translations are written "
                                      "(default eval/.cache/work/<set>/toride-rule/<lang>)")
    ap.add_argument("--timeout", type=float, default=None, help="seconds per case (default: difftest's)")
    ap.add_argument("--cache-root", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        if args.budget < 1:
            raise E.EvalSetupError("--budget must be >= 1")
        if args.arm not in E.ARMS and not os.path.isdir(args.arm):
            raise E.EvalSetupError(f"--arm: not baseline, toride-rule or a directory: {args.arm}")
        E.difftest()
        if args.arm == "toride-rule":
            E.backend(args.lang)
        only = E.parse_name_list(args.programs)
        programs = E.list_programs(args.set, only)
        workdir = os.path.abspath(args.workdir) if args.workdir else (
            E.default_workdir(args.set, args.arm, args.lang) if args.arm == "toride-rule" else None)
        result = E.run_header("metric1_equivalence", sys.argv if argv is None else argv,
                              ("java",) if args.lang == "java" else ())
        result.update({"set": args.set, "arm": E.arm_label(args.arm), "lang": args.lang,
                       "budget": args.budget, "seed": args.seed,
                       "suite_v": "samples + random + boundary + coverage (malformed_rate=0, literal_rate=0)",
                       "suite_h": f"random, malformed_rate={E.H_MALFORMED_RATE}",
                       "workdir": E.rel(workdir), "note": E.NOTE_NOT_PROOF})
        result.update(E.conformance(seed=args.seed, budget=args.budget, programs_filter=bool(only)))
        jobs = [{"program": vars(p), "arm": args.arm, "lang": args.lang, "budget": args.budget,
                 "seed": args.seed, "timeout": args.timeout, "workdir": workdir,
                 "cache_root": args.cache_root, "verbose": not args.quiet} for p in programs]
        t0 = time.perf_counter()
        entries = E.parallel_map(one_program, jobs, args.jobs)
        result["wall_seconds"] = round(time.perf_counter() - t0, 3)
        result["jobs"] = args.jobs
        result["summary"] = summarize(entries)
        result["programs"] = entries
    except E.EvalSetupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    E.write_json(args.out, result)
    s = result["summary"]
    print(f"{args.set} {result['arm']} {args.lang}: verified {s['verified']}/{s['programs']} "
          f"{s['by_status']}  -> {args.out}"
          + ("" if result["protocol_conformant"] else "   [NOT protocol settings: smoke/exploratory]"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
