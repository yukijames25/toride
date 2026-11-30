"""Input generation strategies behind one interface.

    generate(strategy, spec, budget, seed, **options) -> Iterable[TestCase]

``strategy`` is ``random``, ``boundary`` or ``coverage``.  All three are
deterministic for a given seed (``coverage`` also needs a deterministic
``feedback`` callable, e.g. ``CobolCoverageProbe.signature``).

Each strategy module also exposes its own ``generate(spec, budget, seed, ...)``:

    random_gen.generate(spec, budget, seed=0, *, malformed_rate=0.0, literal_rate=0.0,
                        sjis_rate=0.15, max_lines=200, samples=())
    boundary_gen.generate(spec, budget, seed=0, *, samples=())
    coverage_gen.generate(spec, budget, seed=0, *, feedback, samples=())
"""
from __future__ import annotations

from typing import Iterable

from ..inputspec import InputSpec
from ..testcase import TestCase
from . import base, boundary_gen, coverage_gen, random_gen
from .coverage_gen import CoverageGuidedGenerator

STRATEGIES = ("random", "boundary", "coverage")
_MODULES = {"random": random_gen, "boundary": boundary_gen, "coverage": coverage_gen}
_OPTIONS = {
    "random": {"malformed_rate", "literal_rate", "sjis_rate", "max_lines", "terminate_rate",
               "samples", "id_prefix"},
    "boundary": {"samples", "id_prefix"},
    "coverage": {"feedback", "samples", "id_prefix", "seed_fraction"},
}


def generate(strategy: str, spec: InputSpec, budget: int, seed: int = 0, **options) -> Iterable[TestCase]:
    """Cases from one strategy.  Options a strategy does not know are ignored,
    so one call site can serve all three."""
    if strategy not in _MODULES:
        raise ValueError(f"unknown strategy {strategy!r}; choose from {', '.join(STRATEGIES)}")
    opts = {k: v for k, v in options.items() if k in _OPTIONS[strategy]}
    return _MODULES[strategy].generate(spec, budget, seed, **opts)


__all__ = ["generate", "STRATEGIES", "CoverageGuidedGenerator", "base", "random_gen",
           "boundary_gen", "coverage_gen"]
