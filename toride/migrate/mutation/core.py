"""Mutant enumeration, application, selection and materialisation."""
from __future__ import annotations

import dataclasses
import os
import random

from toride.migrate.cobol import ir, parse_source

from . import operators, rtmutants

DEFAULT_SEED = 20261201


@dataclasses.dataclass(frozen=True)
class Mutant:
    id: str            # e.g. "ROUND-DROP@L123#0"
    operator: str      # operator id (operators.OPERATORS / rtmutants.RT_OPERATORS)
    line: int          # COBOL source line of the mutated site (0 for RT- mutants)
    description: str
    target: str = "ir"  # "ir" | "python-rt"

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)


def enumerate_mutants(program: ir.Program, include_rt: bool = False) -> list[Mutant]:
    """All IR mutants of ``program`` in a deterministic order (operators in the
    registered order, sites in program order).  ``include_rt=True`` appends the
    whole-program RT- mutants (Python target only; not part of the protocol's
    operator list unless the caller asks for them)."""
    out = [Mutant(mid, site.operator, site.line, site.description, "ir")
           for mid, site in operators.sites(program)]
    if include_rt:
        out += enumerate_rt_mutants(program)
    return out


def enumerate_rt_mutants(program: ir.Program) -> list[Mutant]:
    return [Mutant(mid, op, 0, desc, "python-rt") for mid, op, desc in rtmutants.applicable(program)]


def find_mutant(program: ir.Program, mutant_id: str) -> Mutant:
    for m in enumerate_mutants(program, include_rt=True):
        if m.id == mutant_id:
            return m
    raise KeyError("no such mutant: %s" % mutant_id)


def copy_program(program: ir.Program) -> ir.Program:
    """Deep copy through the dict form: shared Ref nodes become separate objects."""
    return ir.from_dict(program.to_dict())


def apply_mutant(program: ir.Program, mutant) -> ir.Program:
    """A new Program with the one difference of ``mutant`` (a Mutant or its id).
    ``program`` itself is not modified."""
    mid = mutant if isinstance(mutant, str) else mutant.id
    if mid.startswith("RT-"):
        raise ValueError("%s is a run-time mutant: use materialize()" % mid)
    copy = copy_program(program)
    for sid, site in operators.sites(copy):
        if sid == mid:
            site.apply()
            return copy
    raise KeyError("no such mutant: %s" % mid)


def select_mutants(mutants, k: int = 30, seed: int = DEFAULT_SEED) -> list[Mutant]:
    """At most ``k`` mutants, stratified by operator (eval/PROTOCOL.md, metric 2).

    The candidates of each operator are shuffled with a generator seeded by
    (seed, operator); the operators are put in an order shuffled with ``seed``;
    then one mutant is taken from each operator in turn (round-robin) until k
    are chosen or none is left.  The result does not depend on the order of
    ``mutants``."""
    groups: dict[str, list] = {}
    for m in sorted(mutants, key=lambda m: m.id):
        groups.setdefault(m.operator, []).append(m)
    ops = sorted(groups)
    random.Random("%d" % seed).shuffle(ops)
    for op in ops:
        random.Random("%d:%s" % (seed, op)).shuffle(groups[op])
    out: list[Mutant] = []
    rnd = 0
    while len(out) < k:
        took = False
        for op in ops:
            if rnd < len(groups[op]) and len(out) < k:
                out.append(groups[op][rnd])
                took = True
        if not took:
            break
        rnd += 1
    return out


def _load(program_or_path):
    if isinstance(program_or_path, ir.Program):
        return program_or_path, None
    path = os.fspath(program_or_path)
    with open(path, "r", encoding="latin-1", newline="") as fh:
        text = fh.read()
    name = os.path.splitext(os.path.basename(path))[0]
    return parse_source(text, name=name), text.replace("\r\n", "\n").split("\n")


def materialize(program_or_path, mutant, out_dir, lang: str = "python") -> str:
    """Generate the mutated target program into ``out_dir`` with the normal back end.

    Returns what the matching difftest target takes: the path of the generated
    module for ``lang="python"`` (``PythonTarget(path)``), the source directory
    for ``lang="java"`` (``JavaTarget(path)``, class ``Main``).  ``mutant`` may be
    a Mutant or a mutant id; ``mutant=None`` generates the unmutated program.
    Any exception (``UnsupportedFeature``, ``SyntaxError``...) means the mutant
    is stillborn."""
    program, lines = _load(program_or_path)
    if isinstance(mutant, str):
        mutant = find_mutant(program, mutant)
    out_dir = os.fspath(out_dir)
    is_rt = mutant is not None and mutant.target == "python-rt"
    if is_rt and lang != "python":
        raise ValueError("%s exists for the Python target only" % mutant.id)
    mutated = program if (mutant is None or is_rt) else apply_mutant(program, mutant)
    if lang == "python":
        from toride.migrate.backends.python import gen as pygen
        path = pygen.generate(mutated, out_dir, source_lines=lines)
        if is_rt:
            rtmutants.patch_runtime(out_dir, mutant.operator)
        return path
    if lang == "java":
        from toride.migrate.backends.java import gen as jgen
        jgen.generate(mutated, out_dir, "Main", lines)
        return out_dir
    raise ValueError("lang must be 'python' or 'java'")
