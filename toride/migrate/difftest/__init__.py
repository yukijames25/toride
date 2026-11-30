"""Differential testing of a migrated program against the original COBOL.

See docs/DIFFTEST.md.  Public API (import from this package):

    TestCase, Observation, Diff, compare            testcase.py
    Target, CobolTarget, PythonTarget, JavaTarget,
    CommandTarget, TargetSetupError                 targets.py
    InputSpec, extract_input_spec                   inputspec.py
    generate, STRATEGIES                            generators/
    CobolCoverageProbe                              coverage.py
    differential_test, DiffReport, save_failures    engine.py
    load_samples                                    samples.py
"""
from .testcase import (ChannelDiff, Diff, Observation, TestCase, compare, diff_bytes,
                       load_cases, save_cases)
from .targets import (CobolTarget, CommandTarget, JavaTarget, PythonTarget, Target,
                      TargetSetupError, cobc_available, compile_cobol, javac_available)

__all__ = [
    "TestCase", "Observation", "Diff", "ChannelDiff", "compare", "diff_bytes",
    "load_cases", "save_cases",
    "Target", "CobolTarget", "PythonTarget", "JavaTarget", "CommandTarget",
    "TargetSetupError", "cobc_available", "javac_available", "compile_cobol",
]
