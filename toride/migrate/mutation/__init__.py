"""Mutation of a correct migration: inject ONE semantic difference into the IR
and regenerate the target program (metric 2, eval/PROTOCOL.md). See docs/MUTATION.md.

    enumerate_mutants(program) -> [Mutant]         deterministic
    apply_mutant(program, mutant) -> ir.Program    never modifies ``program``
    materialize(program_or_path, mutant, out_dir, lang="python"|"java") -> path
    select_mutants(mutants, k=30, seed=20261201) -> [Mutant]   stratified by operator
"""
from .core import (DEFAULT_SEED, Mutant, apply_mutant, copy_program, enumerate_mutants,
                   enumerate_rt_mutants, find_mutant, materialize, select_mutants)
from .operators import OPERATOR_IDS, OPERATORS
from .rtmutants import RT_IDS, RT_OPERATORS

__all__ = ["Mutant", "enumerate_mutants", "enumerate_rt_mutants", "apply_mutant", "materialize",
           "select_mutants", "find_mutant", "copy_program", "OPERATORS", "OPERATOR_IDS",
           "RT_OPERATORS", "RT_IDS", "DEFAULT_SEED"]
