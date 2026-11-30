"""Command line:  python -m toride.migrate.difftest --cobol orig.cob --python m.py ...

Exit status: 0 no difference observed, 1 differences found, 2 setup error.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from .coverage import CobolCoverageProbe
from .engine import DiffReport, differential_test, save_failures
from .generators import STRATEGIES, generate
from .inputspec import extract_input_spec
from .samples import load_samples
from .targets import (CobolTarget, CommandTarget, JavaTarget, PythonTarget, Target,
                      TargetSetupError)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m toride.migrate.difftest",
        description="Differential test of a migrated program against the original COBOL "
                    "(compiled with cobc). Reports differences in stdout bytes, exit code and "
                    "files written. No difference on the tested inputs is not a proof of equivalence.")
    p.add_argument("--cobol", required=True, metavar="ORIG.cob", help="original COBOL source")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--python", metavar="M.py", help="migrated Python module (contract 3)")
    g.add_argument("--java", metavar="DIR", help="directory with the migrated Java sources")
    g.add_argument("--cmd", nargs=argparse.REMAINDER, metavar="ARG",
                   help="any command (stdin/stdout/cwd convention); must be the last option")
    p.add_argument("--main-class", default="Main", help="Java class with run(...) (default Main)")
    p.add_argument("--strategy", choices=(*STRATEGIES, "all"), default="all")
    p.add_argument("--budget", type=int, default=1000, help="cases per strategy (default 1000)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--samples", metavar="DIR", help="program directory with sample/ and samples_extra/")
    p.add_argument("--malformed-rate", type=float, default=0.0,
                   help="share of ill-formed inputs in the random strategy (default 0)")
    p.add_argument("--literal-rate", type=float, default=0.0,
                   help="share of fields the random strategy fills with harvested literals (default 0)")
    p.add_argument("--timeout", type=float, default=5.0, help="seconds per case (default 5)")
    p.add_argument("--jobs", type=int, default=1, help="parallel runs of the COBOL binary (default 1)")
    p.add_argument("--json", metavar="OUT.json", help="write the full report as JSON")
    p.add_argument("--save-failures", metavar="DIR", help="save failing cases as contract-2 JSON")
    p.add_argument("--no-minimize", action="store_true", help="do not shrink failing cases")
    p.add_argument("--no-coverage-report", action="store_true",
                   help="skip measuring the COBOL line coverage of the random/boundary suites")
    p.add_argument("--probe", choices=("auto", "gcov", "trace"), default="auto",
                   help="COBOL coverage probe (default auto: gcov, else trace)")
    p.add_argument("--cache-dir", help="compile cache (default ~/.cache/toride/difftest)")
    p.add_argument("--cobc-flag", action="append", default=[], metavar="FLAG",
                   help="extra cobc flag, repeatable (e.g. --cobc-flag=-free)")
    p.add_argument("--print-spec", action="store_true", help="print the extracted input spec and exit")
    p.add_argument("-q", "--quiet", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    say = (lambda *a: None) if args.quiet else (lambda *a: print(*a, file=sys.stderr, flush=True))
    reference: Target | None = None
    candidate: Target | None = None
    probe: CobolCoverageProbe | None = None
    try:
        if not os.path.isfile(args.cobol):
            raise TargetSetupError(f"COBOL source not found: {args.cobol}")
        if args.budget < 0:
            raise TargetSetupError("--budget must be >= 0")
        spec = extract_input_spec(args.cobol)
        if args.print_spec:
            print(json.dumps(spec.to_dict(), indent=2))
            return 0
        for w in spec.warnings:
            say(f"inputspec: {w}")
        common = {"timeout": args.timeout}
        reference = CobolTarget(args.cobol, cache_dir=args.cache_dir, cobc_flags=args.cobc_flag,
                                jobs=args.jobs, **common)
        if args.python:
            candidate = PythonTarget(args.python, **common)
        elif args.java:
            candidate = JavaTarget(args.java, args.main_class, cache_dir=args.cache_dir, **common)
        else:
            if not args.cmd:
                raise TargetSetupError("--cmd needs a command")
            candidate = CommandTarget(args.cmd, jobs=args.jobs, **common)
        reference.prepare()
        candidate.prepare()
        samples = load_samples(args.samples) if args.samples else []
        if args.samples and not samples:
            say(f"no samples found under {args.samples}")
        strategies = list(STRATEGIES) if args.strategy == "all" else [args.strategy]
        need_probe = "coverage" in strategies or not args.no_coverage_report
        if need_probe:
            try:
                probe = CobolCoverageProbe(args.cobol, mode=args.probe, cache_dir=args.cache_dir,
                                           timeout=args.timeout, cobc_flags=args.cobc_flag).prepare()
            except TargetSetupError as e:
                if "coverage" in strategies:
                    raise
                say(f"coverage probe unavailable: {e}")
                probe = None
    except TargetSetupError as e:
        print(f"setup error: {e}", file=sys.stderr)
        for t in (reference, candidate, probe):
            if t is not None:
                t.close()
        return 2

    total = DiffReport(reference_name="cobol", candidate_name=candidate.name)
    result: dict = {
        "cobol": os.path.abspath(args.cobol), "candidate": candidate.name, "seed": args.seed,
        "budget": args.budget, "program_id": spec.program_id, "strategies": {},
        "probe": probe.mode if probe else None,
    }
    try:
        groups: list[tuple[str, object]] = []
        if samples:
            groups.append(("sample", samples))
        groups += [(s, None) for s in strategies]
        for name, cases in groups:
            t0 = time.perf_counter()
            coverage = None
            if name == "sample":
                pass
            elif name == "coverage":
                probe.reset()
                cases = generate("coverage", spec, args.budget, args.seed, feedback=probe.signature,
                                 samples=samples)
            else:
                cases = list(generate(name, spec, args.budget, args.seed, samples=samples,
                                      malformed_rate=args.malformed_rate,
                                      literal_rate=args.literal_rate))
            report = differential_test(reference, candidate, cases, minimize=not args.no_minimize)
            if probe is not None and not (args.no_coverage_report and name != "coverage"):
                if name != "coverage":
                    coverage = probe.measure(cases).to_dict()
                else:
                    coverage = probe.line_coverage().to_dict()
            wall = time.perf_counter() - t0
            entry = report.to_dict()
            entry["wall_seconds"] = round(wall, 3)
            entry["cobol_coverage"] = coverage
            result["strategies"][name] = entry
            total.merge(report)
            cov = ""
            if coverage and coverage.get("line_percent") is not None:
                cov = f"; COBOL line coverage {coverage['line_percent']}%"
            elif coverage:
                cov = f"; COBOL lines covered {coverage['lines_covered']}"
            say(f"[{name}] {report.summary()}{cov} ({wall:.1f}s)")
    finally:
        reference.close()
        candidate.close()
        if probe is not None:
            probe.close()

    result["summary"] = {k: v for k, v in total.to_dict().items() if k != "failures"}
    if args.json:
        with open(args.json, "w", encoding="ascii") as fh:
            json.dump(result, fh, indent=2)
    if args.save_failures and total.failures:
        paths = save_failures(total, args.save_failures)
        say(f"saved {len(paths)} failing case file(s) to {args.save_failures}")
    if total.ok:
        print(f"NO DIFFERENCE OBSERVED on {total.compared} compared cases "
              f"({total.reference_timeout} reference timeouts, {total.reference_error} reference errors). "
              "This is not a proof of equivalence.")
        return 0
    print(f"DIFFERENCES FOUND: {total.different} of {total.compared} compared cases differ.")
    print(total.render(max_failures=3))
    return 1


if __name__ == "__main__":
    sys.exit(main())
