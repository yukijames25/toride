#!/usr/bin/env python3
"""指標 2: 仕込んだ違いの検出率 (eval/PROTOCOL.md).

    python eval/scripts/metric2_mutation.py --set dev \
        --in eval/results/m1-dev-toride-rule-python.json --out eval/results/m2-dev.json

Only programs that the given metric-1 result (toride-rule, Python) lists as
verified are used.  Per program: enumerate the mutants, select at most K
stratified by operator with the seed, materialize each (Python).  A mutant that
cannot be generated, compiled or imported is *stillborn* and leaves the
denominator (the only pre-registered exclusion).  A mutant is *detected* by a
suite iff at least one case of the suite differs from the reference (the
original COBOL).  Mutants no strategy detects stay in the denominator.

Suites, per budget b:  samples (the shipped samples; no budget), random,
boundary, coverage (the first b cases of the cached stream of that strategy, so
budgets nest), combined (the first b/3 cases of each of the three).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evallib as E  # noqa: E402

STRATEGIES = ("samples", "random", "boundary", "coverage", "combined")
CHUNK = 4       # cases per engine round: a looping mutant costs at most CHUNK timeouts per stream


# --------------------------------------------------------------------------
# pure parts
# --------------------------------------------------------------------------
def combined_shares(budget: int) -> dict[str, int]:
    """Split a budget in three equal parts (the remainder goes to the first strategies)."""
    q, r = divmod(budget, 3)
    return {s: q + (1 if i < r else 0) for i, s in enumerate(E.GENERATED)}


def detected(first_diff: dict, strategy: str, budget: int) -> bool:
    """Was the mutant detected by ``strategy`` with ``budget`` cases?

    ``first_diff[stream]`` is the 0-based position, in the cached stream, of the
    first case on which the mutant differed from the reference (None: never).
    A budget-b suite is the first b cases of the stream."""
    def hit(stream: str, n: int | None) -> bool:
        i = first_diff.get(stream)
        return i is not None and (n is None or i < n)
    if strategy == "samples":
        return hit("samples", None)
    if strategy in E.GENERATED:
        return hit(strategy, budget)
    if strategy == "combined":
        return any(hit(s, n) for s, n in combined_shares(budget).items())
    raise ValueError(strategy)


def detection_row(first_diff: dict, budgets: list[int]) -> dict:
    return {s: {str(b): detected(first_diff, s, b) for b in budgets} for s in STRATEGIES}


def rates(mutants: list[dict], budgets: list[int], seed_key: str) -> dict:
    """numerator/denominator per strategy and budget over live (non-stillborn) mutants."""
    live = [m for m in mutants if not m["stillborn"]]
    out = {}
    for s in STRATEGIES:
        out[s] = {}
        for b in budgets:
            n = sum(1 for m in live if detected(m["first_diff"][seed_key], s, b))
            out[s][str(b)] = E.ratio(n, len(live))
    return out


def any_detection(mutant: dict, seed_key: str) -> bool:
    return any(v is not None for v in mutant["first_diff"][seed_key].values())


def summarize(programs: list[dict], budgets: list[int], seeds: list[int]) -> dict:
    primary = str(seeds[0])
    mutants = [m for p in programs for m in p["mutants"]]
    live = [m for m in mutants if not m["stillborn"]]
    by_op: dict[str, list[dict]] = {}
    for m in mutants:
        by_op.setdefault(m["operator"], []).append(m)
    out = {
        "programs": len(programs),
        "mutants_enumerated": sum(p["enumerated"] for p in programs),
        "mutants_selected": len(mutants),
        "stillborn": len(mutants) - len(live),
        "mutants_in_denominator": len(live),
        "primary_seed": seeds[0],
        "per_strategy": rates(mutants, budgets, primary),
        "detected_by_any_strategy": E.ratio(sum(1 for m in live if any_detection(m, primary)), len(live)),
        "per_operator": {
            op: {"selected": len(ms), "stillborn": sum(1 for m in ms if m["stillborn"]),
                 "detected_by_any_strategy": E.ratio(
                     sum(1 for m in ms if not m["stillborn"] and any_detection(m, primary)),
                     sum(1 for m in ms if not m["stillborn"])),
                 "per_strategy": rates(ms, budgets, primary)}
            for op, ms in sorted(by_op.items())},
        "undetected_by_everything": [
            {"program": p["program"], "id": m["id"], "operator": m["operator"], "line": m["line"],
             "description": m["description"],
             "generated_code_identical_to_original": m.get("identical_to_original")}
            for p in programs for m in p["mutants"]
            if not m["stillborn"] and not any_detection(m, primary)],
        "note_undetected": "undetected mutants stay in the denominator; some may be equivalent "
                           "mutants (to be analysed by hand, never subtracted from the numbers)",
    }
    if len(seeds) > 1:
        per_seed = {str(s): rates(mutants, budgets, str(s)) for s in seeds}
        spread = {}
        for st in STRATEGIES:
            spread[st] = {}
            for b in budgets:
                vals = [per_seed[str(s)][st][str(b)]["n"] for s in seeds]
                d = len(live)
                spread[st][str(b)] = {
                    "detected_per_seed": vals, "d": d, "min": min(vals), "max": max(vals),
                    "mean_rate": None if not d else round(sum(vals) / len(vals) / d, 4),
                    "min_rate": None if not d else round(min(vals) / d, 4),
                    "max_rate": None if not d else round(max(vals) / d, 4)}
        out["seeds"] = list(seeds)
        out["per_seed"] = per_seed
        out["spread_over_seeds"] = spread
        out["note_seeds"] = ("the mutants are the same for every seed (selected with the primary "
                             "seed); only the input-generation seed changes; samples do not depend on it")
    return out


# --------------------------------------------------------------------------
# running
# --------------------------------------------------------------------------
def mutation():
    m = E.need("toride.migrate.mutation", "the mutation package")
    for name in ("enumerate_mutants", "select_mutants", "materialize"):
        if not hasattr(m, name):
            raise E.EvalSetupError(f"toride.migrate.mutation has no {name}() yet")
    return m


def parse_like_materialize(cobol: str):
    """The IR of the program, parsed the way ``materialize(path, ...)`` parses it."""
    front = E.cobol_frontend()
    with open(cobol, "r", encoding="latin-1", newline="") as fh:
        text = fh.read()
    return front.parse_source(text, name=os.path.splitext(os.path.basename(cobol))[0])


def importable(path: str) -> str | None:
    """None when the generated module compiles and imports; else why not."""
    try:
        with open(path, "rb") as fh:
            compile(fh.read(), path, "exec")
    except (SyntaxError, ValueError, OSError) as e:
        return f"does not compile: {e}"
    code = ("import runpy, sys; sys.path.insert(0, sys.argv[2]); "
            "ns = runpy.run_path(sys.argv[1], run_name='toride_mutant_check'); "
            "sys.exit(0 if callable(ns.get('run')) else 3)")
    try:
        r = subprocess.run([sys.executable, "-c", code, path, os.path.dirname(path)],
                           capture_output=True, text=True, timeout=120,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return "import timed out"
    if r.returncode != 0:
        return f"does not import (exit {r.returncode}): {r.stderr.strip()[-400:]}"
    return None


def first_difference(dt, reference, target, stream, skip: set[int]) -> tuple[int | None, str | None]:
    """Position in the stream of the first case on which the target differs."""
    index = {c.id: i for i, c in enumerate(stream.cases)}
    cases = [c for i, c in enumerate(stream.cases) if i not in skip]
    report = dt.differential_test(reference, target, cases, minimize=False, max_failures=1,
                                  stop_after=1, chunk_size=CHUNK)
    if not report.failures:
        return None, None
    f = report.failures[0]
    return index[f.case.id], f.case.id


def all_differences(dt, reference, target, stream) -> set[int]:
    index = {c.id: i for i, c in enumerate(stream.cases)}
    report = dt.differential_test(reference, target, stream.cases, minimize=False,
                                  max_failures=len(stream.cases) + 1)
    return {index[f.case.id] for f in report.failures}


def one_program(job: dict) -> dict:
    mut = mutation()
    dt = E.difftest()
    prog = E.Program(**job["program"])
    seeds, budgets, timeout = job["seeds"], job["budgets"], job["timeout"]
    top = max(budgets)
    say = E.log if job["verbose"] else (lambda *a: None)
    t_start = time.perf_counter()

    program_ir = parse_like_materialize(prog.cobol)
    every = mut.enumerate_mutants(program_ir, include_rt=True) if job["include_rt"] \
        else mut.enumerate_mutants(program_ir)
    chosen = mut.select_mutants(every, k=job["k"], seed=job["select_seed"])
    entry: dict = {"program": prog.name, "enumerated": len(every), "selected": len(chosen),
                   "enumerated_per_operator": {}, "suites": {}, "control": {}}
    for m in every:
        entry["enumerated_per_operator"][m.operator] = entry["enumerated_per_operator"].get(m.operator, 0) + 1

    # the case streams of every seed (cached; shared with metric 1 when budget and seed agree)
    streams: dict[int, dict[str, object]] = {}
    for seed in seeds:
        keys = [("samples", 0, 0)] + [(s, top, seed) for s in E.GENERATED]
        got = E.build_streams(prog, keys, cache_root=job["cache_root"], timeout=timeout, say=say)
        streams[seed] = {k[0]: got[k] for k in keys}
        entry["suites"][str(seed)] = {name: s.summary() for name, s in streams[seed].items()}
    kw = {} if timeout is None else {"timeout": timeout}
    refs = {seed: E.CachedReference(prog.cobol, list(streams[seed].values()), timeout) for seed in seeds}

    work = os.path.join(job["workdir"], prog.name)
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)

    # control: the unmutated translation.  A case on which it already differs from the
    # reference cannot attribute a difference to the mutation, so it is taken out of
    # the mutant suites (count recorded; 0 when metric 1 verified the same cases).
    skip: dict[int, dict[str, set[int]]] = {}
    original = mut.materialize(prog.cobol, None, os.path.join(work, "_original"), "python")
    with open(original, "rb") as fh:
        original_text = fh.read()
    with dt.PythonTarget(original, **kw) as target:
        for seed in seeds:
            skip[seed] = {name: all_differences(dt, refs[seed], target, s)
                          for name, s in streams[seed].items()}
            entry["control"][str(seed)] = {
                "cases_excluded_because_the_unmutated_translation_differs":
                    {name: len(v) for name, v in skip[seed].items()}}

    def run_mutant(m) -> dict:
        row = {"id": m.id, "operator": m.operator, "line": m.line, "description": m.description,
               "target": getattr(m, "target", "ir"), "stillborn": False, "stillborn_reason": None,
               "identical_to_original": None, "first_diff": {}, "first_diff_case": {}}
        t0 = time.perf_counter()
        out_dir = os.path.join(work, "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in m.id))
        target = None
        try:
            path = mut.materialize(prog.cobol, m, out_dir, "python")
        except Exception as e:  # noqa: BLE001 - documented: any exception means stillborn
            row["stillborn"], row["stillborn_reason"] = True, f"materialize: {type(e).__name__}: {e}"[:500]
        else:
            why = importable(path)
            if why is None:
                try:
                    target = dt.PythonTarget(path, **kw).prepare()
                except dt.TargetSetupError as e:
                    why = f"worker: {e}"[:500]
            if why is not None:
                row["stillborn"], row["stillborn_reason"] = True, why
        if target is not None:
            with open(path, "rb") as fh:
                row["identical_to_original"] = fh.read() == original_text and row["target"] == "ir"
            try:
                for seed in seeds:
                    fd, fc = {}, {}
                    for name, s in streams[seed].items():
                        fd[name], fc[name] = first_difference(dt, refs[seed], target, s, skip[seed][name])
                    row["first_diff"][str(seed)] = fd
                    row["first_diff_case"][str(seed)] = fc
            finally:
                target.close()
            row["detected"] = detection_row(row["first_diff"][str(seeds[0])], budgets)
        row["seconds"] = round(time.perf_counter() - t0, 3)
        if not job["keep_mutants"]:
            shutil.rmtree(out_dir, ignore_errors=True)
        return row

    # one thread per mutant in flight: each mutant runs in its own worker process, the
    # reference is a read-only cache, so the threads only wait on pipes and compare bytes
    if job["jobs"] > 1 and len(chosen) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=job["jobs"]) as pool:
            rows = list(pool.map(run_mutant, chosen))
    else:
        rows = [run_mutant(m) for m in chosen]
    for r in refs.values():
        r.close()
    entry["mutants"] = rows
    entry["stillborn"] = sum(1 for r in rows if r["stillborn"])
    entry["per_strategy"] = rates(rows, budgets, str(seeds[0]))
    entry["seconds"] = round(time.perf_counter() - t_start, 3)
    live = len(rows) - entry["stillborn"]
    say(f"{prog.name}: {len(every)} mutants, {len(rows)} selected, {entry['stillborn']} stillborn, "
        f"{sum(1 for r in rows if not r['stillborn'] and any_detection(r, str(seeds[0])))}/{live} "
        f"detected by some strategy ({entry['seconds']}s)")
    return entry


def verified_programs(m1: dict, set_name: str) -> list[str]:
    """Names of the programs a metric-1 result lists as verified; the result must be
    the toride-rule Python run of the same set."""
    if m1.get("kind") != "metric1_equivalence":
        raise E.EvalSetupError("--in is not a metric1_equivalence result")
    for key, want in (("arm", "toride-rule"), ("lang", "python"), ("set", set_name)):
        if m1.get(key) != want:
            raise E.EvalSetupError(f"--in: {key} is {m1.get(key)!r}, need {want!r} "
                                   "(metric 2 uses the verified toride-rule Python programs)")
    return [p["program"] for p in m1["programs"] if p["status"] == "verified"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, choices=E.SETS)
    ap.add_argument("--in", dest="m1", required=True, help="metric-1 result (toride-rule, python) of the set")
    ap.add_argument("--k", type=int, default=E.PROTOCOL_MUTANTS_PER_PROGRAM)
    ap.add_argument("--budgets", default=",".join(map(str, E.PROTOCOL_MUTATION_BUDGETS)))
    ap.add_argument("--seed", type=int, default=E.PROTOCOL_SEED,
                    help="seed of the mutant selection, and of the inputs unless --seeds is given")
    ap.add_argument("--seeds", help="input-generation seeds, comma-separated; the first is the "
                                    "primary one (e.g. 20261201,1,2 for the spread)")
    ap.add_argument("--programs", help="comma-separated subset (smoke runs only)")
    ap.add_argument("--jobs", type=int, default=1, help="mutants tested in parallel")
    ap.add_argument("--include-rt", action="store_true",
                    help="also use the RT- (runtime library) mutants; not the protocol's setting")
    ap.add_argument("--keep-mutants", action="store_true", help="keep the generated mutants on disk")
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--workdir")
    ap.add_argument("--cache-root", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        E.difftest()
        E.backend("python")
        mutation()
        budgets = sorted({int(b) for b in args.budgets.split(",") if b.strip()})
        if not budgets or budgets[0] < 1:
            raise E.EvalSetupError("--budgets: positive integers, comma-separated")
        seeds = [int(s) for s in args.seeds.split(",")] if args.seeds else [args.seed]
        if len(set(seeds)) != len(seeds):
            raise E.EvalSetupError("--seeds: repeated seed")
        m1 = E.read_json(args.m1)
        verified = verified_programs(m1, args.set)
        only = E.parse_name_list(args.programs)
        names = [n for n in verified if not only or n in only]
        if only and set(only) - set(verified):
            E.log("not verified in the metric-1 result, skipped: "
                  + ", ".join(sorted(set(only) - set(verified))))
        programs = E.list_programs(args.set, names) if names else []
        workdir = os.path.abspath(args.workdir) if args.workdir else os.path.join(
            E.CACHE, "work", args.set, "mutants")
        dev = []
        if args.k != E.PROTOCOL_MUTANTS_PER_PROGRAM:
            dev.append(f"k {args.k} != {E.PROTOCOL_MUTANTS_PER_PROGRAM}")
        if tuple(budgets) != E.PROTOCOL_MUTATION_BUDGETS:
            dev.append(f"budgets {budgets} != {list(E.PROTOCOL_MUTATION_BUDGETS)}")
        if seeds[0] != args.seed:
            dev.append("primary input seed differs from the selection seed")
        if args.include_rt:
            dev.append("RT- mutants included (PROTOCOL: operators applied to the IR)")
        if not m1.get("protocol_conformant"):
            dev.append("the metric-1 input is itself not a protocol-conformant run")
        elif m1.get("budget", 0) < max(budgets) or m1.get("seed") != seeds[0]:
            dev.append("the metric-1 input verified with a different budget/seed than the mutant suites")
        result = E.run_header("metric2_mutation", sys.argv if argv is None else argv)
        result.update({
            "set": args.set, "arm": "toride-rule", "lang": "python", "k": args.k, "budgets": budgets,
            "seed": args.seed, "input_seeds": seeds,
            "metric1_input": {"file": E.rel(args.m1), "commit": m1.get("git", {}).get("commit"),
                              "date": m1.get("date"), "budget": m1.get("budget"), "seed": m1.get("seed"),
                              "verified": verified, "programs_total": len(m1["programs"])},
            "operators": sorted(getattr(E.need("toride.migrate.mutation", "mutation"), "OPERATOR_IDS", [])),
            "budget_semantics": "a budget-b suite is the first b cases of the cached budget-"
                                f"{max(budgets)} stream of the strategy (budgets nest); combined = "
                                "first b/3 of each of random, boundary, coverage; boundary may have "
                                "fewer cases than b when its space is exhausted",
            "detection": "at least one case differs from the reference COBOL (stdout bytes, exit "
                         "code, files written; candidate crash/timeout counts as a difference)",
            "workdir": E.rel(workdir)})
        result.update(E.conformance(seed=args.seed, programs_filter=bool(only), extra=dev))
        jobs = [{"program": vars(p), "k": args.k, "select_seed": args.seed, "seeds": seeds,
                 "budgets": budgets, "timeout": args.timeout, "workdir": workdir,
                 "include_rt": args.include_rt, "keep_mutants": args.keep_mutants,
                 "cache_root": args.cache_root, "verbose": not args.quiet, "jobs": args.jobs}
                for p in programs]
        t0 = time.perf_counter()
        entries = [one_program(j) for j in jobs]     # --jobs parallelizes over the mutants
        result["wall_seconds"] = round(time.perf_counter() - t0, 3)
        result["summary"] = summarize(entries, budgets, seeds)
        result["programs"] = entries
    except E.EvalSetupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    E.write_json(args.out, result)
    s = result["summary"]
    top = str(max(budgets))
    print(f"{args.set}: {s['programs']} programs, {s['mutants_in_denominator']} mutants "
          f"({s['stillborn']} stillborn excluded); detected at budget {top}: "
          + ", ".join(f"{st} {s['per_strategy'][st][top]['n']}/{s['per_strategy'][st][top]['d']}"
                      for st in STRATEGIES)
          + f"  -> {args.out}"
          + ("" if result["protocol_conformant"] else "   [NOT protocol settings: smoke/exploratory]"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
