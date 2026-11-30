"""Non-destructive detection checks. Each returns Finding objects with evidence
and a short Japanese fix. Checks never extract data, run stacked queries, use
heavy time-based payloads, read real system secrets, or modify target data."""
from __future__ import annotations

from toride.attack.checks import access, passive, sqli, traversal, xss

# Order matters only for reporting.
ALL_CHECKS = [sqli, xss, traversal, access, passive]
