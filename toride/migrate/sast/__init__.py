"""SAST diff for migrations (metric 3: 脆弱性を持ち込まない).

    from toride.migrate.sast import scan_cobol, scan_python, scan_java, scan_paths, sast_diff
    diff = sast_diff(scan_cobol("orig/"), scan_python("migrated/"))
    print(diff.verdict); diff.introduced; diff.carried_over; diff.removed

See docs/SAST.md. Stdlib only; bandit / semgrep are used when installed.
"""
from .diff import CARRIED, INTRODUCED, REMOVED, CategoryDiff, SastDiff, sast_diff
from .model import (CATEGORIES, FAILED, RAN, SEVERITIES, SKIPPED, Rule, SastFinding, SastReport,
                    ToolStatus, category_for, dedupe, normalize_cwe)
from .runner import (collect_files, find_tool, offline_env, scan_cobol, scan_java, scan_paths,
                     scan_python, semgrep_argv)

__all__ = [
    "CARRIED", "INTRODUCED", "REMOVED", "CategoryDiff", "SastDiff", "sast_diff",
    "CATEGORIES", "FAILED", "RAN", "SEVERITIES", "SKIPPED", "Rule", "SastFinding", "SastReport",
    "ToolStatus", "category_for", "dedupe", "normalize_cwe",
    "collect_files", "find_tool", "offline_env", "scan_cobol", "scan_java", "scan_paths",
    "scan_python", "semgrep_argv",
]
