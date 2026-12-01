#!/usr/bin/env python3
"""指標 1 の副次: 第三者のプログラム（GnuCOBOL 3.1.2 のテスト 253 本）での対応範囲.

    python eval/scripts/metric1_public.py --lang python --out eval/results/public-python.json

For every selected program: translate with toride-rule and classify

    unsupported   the front end said UnsupportedFeature (bucketed by feature)
    parse-error   the front end could not read the program
    build-failed  the translator crashed, or the generated code did not compile
    ran           the generated program was built and run once (empty stdin)

For the ones that ran, stdout and exit code are compared with the binary built
by ``cobc -x`` from the same source (and with the test's expected output).
All counts are over ALL selected programs; nothing is dropped from the denominator.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evallib as E  # noqa: E402

PUBLIC = os.path.join(E.EVAL, "public")
MANIFEST = os.path.join(PUBLIC, "gnucobol_manifest.json")
TESTS = os.path.join(PUBLIC, ".cache", "gnucobol-tests")
DEFAULT_SRCDIR = "/opt/nist/gnucobol-3.1.2"
CLASSES = ("ran", "unsupported", "parse-error", "build-failed")


def classify(problem: str | None, stage: str | None) -> str:
    """Translation/build outcome -> one of CLASSES (pure)."""
    if problem is None:
        return "ran"
    if problem == "unsupported":
        return "unsupported"
    if problem == "build-failed" and stage == "parse":
        return "parse-error"
    if problem == "build-failed":
        return "build-failed"
    raise ValueError(f"unknown problem {problem!r}")


def ensure_corpus(manifest: dict, srcdir: str | None) -> None:
    """Materialize the corpus when the cache is missing (from a local source tree, no network)."""
    def missing():
        return [e for e in manifest["selected"]
                if not os.path.isfile(os.path.join(TESTS, e["suite"], e["id"], e["source"]))]
    if missing():
        src = srcdir or DEFAULT_SRCDIR
        if not os.path.isdir(src):
            raise E.EvalSetupError(
                f"the GnuCOBOL test corpus is not materialized and {src} does not exist; run "
                "python eval/public/fetch_gnucobol_tests.py (see eval/public/README.md)")
        E.log(f"materializing the corpus from {src}")
        r = subprocess.run([sys.executable, os.path.join(PUBLIC, "fetch_gnucobol_tests.py"),
                            "--srcdir", src], cwd=E.ROOT)
        if r.returncode != 0 or missing():
            raise E.EvalSetupError("eval/public/fetch_gnucobol_tests.py did not materialize the corpus")
    for e in manifest["selected"]:
        p = os.path.join(TESTS, e["suite"], e["id"], e["source"])
        if E.sha256_file(p) != e["sha256"]:
            raise E.EvalSetupError(f"{E.rel(p)} does not match the manifest (sha256)")


def one_program(job: dict) -> dict:
    e, lang, timeout = job["entry"], job["lang"], job["timeout"]
    dt = E.difftest()
    d = os.path.join(TESTS, e["suite"], e["id"])
    cobol = os.path.join(d, e["source"])
    out = {"suite": e["suite"], "id": e["id"], "format": e.get("format"), "lines": e.get("lines"),
           "in_subset_guess": bool(e.get("in_subset_guess"))}
    t0 = time.perf_counter()
    cand = E.translate(cobol, os.path.join(job["workdir"], e["suite"], e["id"]), lang)
    target = None
    if cand.problem is None:
        target, err = E.make_target(cand, timeout)
        if target is None:
            cand.problem, cand.stage, cand.error = "build-failed", "build", err
    out["class"] = classify(cand.problem, cand.stage)
    out["stage"] = cand.stage
    out["error"] = cand.error
    out["unsupported_feature"] = cand.feature
    out["line"] = cand.line
    if target is None:
        out["seconds"] = round(time.perf_counter() - t0, 3)
        return out
    kw = {} if timeout is None else {"timeout": timeout}
    flags = ("-free",) if e.get("format") == "free" else ()
    case = dt.TestCase(id=f"{e['suite']}/{e['id']}", origin="manual", stdin=b"")
    try:
        obs = target.run(case)
    finally:
        target.close()
    with open(os.path.join(d, "expected.stdout"), "rb") as fh:
        expected = fh.read()
    expected_exit = e.get("expected_exit", 0)
    try:
        with dt.CobolTarget(cobol, cobc_flags=flags, **kw) as ref:
            ref_obs = ref.run(case)
        ref_ok = not (ref_obs.timed_out or ref_obs.error)
        ref_error = ref_obs.error or ("timeout" if ref_obs.timed_out else None)
    except dt.TargetSetupError as ex:
        ref_obs, ref_ok, ref_error = None, False, f"cobc: {ex}"[-500:]
    cand_ok = not (obs.timed_out or obs.error)
    out["candidate"] = {"exit_code": obs.exit_code, "stdout_bytes": len(obs.stdout),
                        "timed_out": obs.timed_out, "error": (obs.error or "")[-500:] or None,
                        "stderr_tail": obs.stderr_tail[-300:] if not cand_ok else ""}
    out["reference"] = {"ok": ref_ok, "error": ref_error,
                        "matches_expected": bool(ref_ok and ref_obs.stdout == expected
                                                 and ref_obs.exit_code == expected_exit)}
    # primary comparison: stdout bytes + exit code against the cobc binary
    out["match_reference"] = bool(ref_ok and cand_ok and obs.stdout == ref_obs.stdout
                                  and obs.exit_code == ref_obs.exit_code)
    # stricter: the files written must agree too (contract 1)
    out["match_reference_with_files"] = bool(out["match_reference"] and not dt.compare(ref_obs, obs))
    out["match_expected"] = bool(cand_ok and obs.stdout == expected and obs.exit_code == expected_exit)
    if ref_ok and not out["match_reference"]:
        diff = dt.compare(ref_obs, obs)
        out["diff"] = diff.render()[:600] if diff else None
    out["seconds"] = round(time.perf_counter() - t0, 3)
    return out


def tally(entries: list[dict]) -> dict:
    """Counts over a list of per-program entries (pure)."""
    by_class = {c: 0 for c in CLASSES}
    for x in entries:
        by_class[x["class"]] += 1
    ran = [x for x in entries if x["class"] == "ran"]
    n = len(entries)
    return {"programs": n, "by_class": by_class,
            "translated_and_built": E.ratio(len(ran), n),
            "output_matches_cobc": E.ratio(sum(1 for x in ran if x["match_reference"]), n),
            "output_matches_cobc_incl_files": E.ratio(
                sum(1 for x in ran if x["match_reference_with_files"]), n),
            "output_matches_expected": E.ratio(sum(1 for x in ran if x["match_expected"]), n),
            "ran_but_output_differs": sum(1 for x in ran if x["reference"]["ok"]
                                          and not x["match_reference"]),
            "ran_candidate_error_or_timeout": sum(1 for x in ran if x["candidate"]["error"]
                                                  or x["candidate"]["timed_out"]),
            "reference_not_usable": sum(1 for x in ran if not x["reference"]["ok"])}


def histogram(entries: list[dict], top: int = 25) -> list[dict]:
    counts: dict[str, int] = {}
    for x in entries:
        if x["class"] == "unsupported":
            key = x["unsupported_feature"] or "(no feature text)"
            counts[key] = counts.get(key, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"feature": k, "programs": v} for k, v in ranked[:top]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", required=True, choices=("python", "java"))
    ap.add_argument("--limit", type=int, help="only the first N programs of the manifest (smoke runs)")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--srcdir", help=f"GnuCOBOL 3.1.2 source tree (default {DEFAULT_SRCDIR}), "
                                     "used only when the corpus cache is missing")
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--workdir")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        E.difftest()
        E.backend(args.lang)
        E.ensure_cache_ignored()
        manifest = E.read_json(MANIFEST)
        ensure_corpus(manifest, args.srcdir)
        selected = manifest["selected"]
        if args.limit is not None:
            selected = selected[:max(0, args.limit)]
        workdir = os.path.abspath(args.workdir) if args.workdir else os.path.join(
            E.CACHE, "work", "public", args.lang)
        result = E.run_header("metric1_public", sys.argv if argv is None else argv,
                              ("java",) if args.lang == "java" else ())
        result.update({"corpus": manifest.get("corpus"), "manifest_selected": len(manifest["selected"]),
                       "arm": "toride-rule", "lang": args.lang, "workdir": E.rel(workdir),
                       "comparison": "stdout bytes + exit code, one run with empty stdin, against "
                                     "the binary built by cobc -x from the same source"})
        result.update(E.conformance(seed=E.PROTOCOL_SEED, programs_filter=args.limit is not None))
        jobs = [{"entry": e, "lang": args.lang, "timeout": args.timeout, "workdir": workdir}
                for e in selected]
        t0 = time.perf_counter()
        entries = E.parallel_map(one_program, jobs, args.jobs)
        result["wall_seconds"] = round(time.perf_counter() - t0, 3)
        result["summary"] = {
            "all": tally(entries),
            "in_subset_guess": tally([x for x in entries if x["in_subset_guess"]]),
            "unsupported_feature_histogram": histogram(entries),
            "unsupported_distinct_features": len({x["unsupported_feature"] for x in entries
                                                  if x["class"] == "unsupported"}),
        }
        result["programs"] = entries
    except E.EvalSetupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    E.write_json(args.out, result)
    a = result["summary"]["all"]
    print(f"public {args.lang}: {a['programs']} programs, built {a['translated_and_built']['n']}, "
          f"output matches cobc {a['output_matches_cobc']['n']}  {a['by_class']}  -> {args.out}"
          + ("" if result["protocol_conformant"] else "   [subset: smoke]"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
