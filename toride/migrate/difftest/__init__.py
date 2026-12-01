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
from .inputspec import (AcceptSpec, FieldSpec, FileSpec, InputSpec, RecordLayout,
                        extract_input_spec, extract_input_spec_from_text)
from .coverage import CobolCoverageProbe, CoverageRun, LineCoverage, gcov_available
from .generators import STRATEGIES, generate
from .engine import DiffReport, Failure, differential_test, minimize_case, save_failures
from .samples import load_samples

__all__ = [
    "TestCase", "Observation", "Diff", "ChannelDiff", "compare", "diff_bytes",
    "load_cases", "save_cases",
    "Target", "CobolTarget", "PythonTarget", "JavaTarget", "CommandTarget",
    "TargetSetupError", "cobc_available", "javac_available", "compile_cobol",
    "InputSpec", "AcceptSpec", "FileSpec", "RecordLayout", "FieldSpec",
    "extract_input_spec", "extract_input_spec_from_text",
    "CobolCoverageProbe", "CoverageRun", "LineCoverage", "gcov_available",
    "generate", "STRATEGIES",
    "differential_test", "DiffReport", "Failure", "minimize_case", "save_failures",
    "load_samples",
]
