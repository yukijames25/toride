"""Shared result schema. Every plugin returns a PluginResult; the lab report renders them.

Stdlib only. Results are plain JSON so they can be diffed, archived and re-rendered offline.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import json
import os
from dataclasses import dataclass, field
from typing import Any

SEVERITIES = ("info", "low", "medium", "high")


@dataclass
class Finding:
    id: str                      # stable id, e.g. "ATTACK-SQLI-001"
    severity: str                # one of SEVERITIES
    title: str
    detail: str = ""
    fix: str = ""                # how to fix / harden (plain text)
    location: str = ""           # file:line, URL path, question id ...

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"bad severity: {self.severity}")


@dataclass
class Table:
    title: str
    columns: list[str]
    rows: list[list[Any]]
    note: str = ""


@dataclass
class PluginResult:
    plugin: str                  # "migrate" | "attack" | "shield" | ...
    title: str
    target: str = ""             # what was examined (path / URL / "questionnaire")
    ok: bool = True              # False = something needs the user's attention
    summary: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    artifacts: dict[str, str] = field(default_factory=dict)   # name -> relative path
    created: str = field(default_factory=lambda: _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"))

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "PluginResult":
        d = dict(d)
        d["findings"] = [Finding(**f) for f in d.get("findings", [])]
        d["tables"] = [Table(**t) for t in d.get("tables", [])]
        return PluginResult(**d)

    def save(self, run_dir: str, name: str | None = None) -> str:
        os.makedirs(run_dir, exist_ok=True)
        path = os.path.join(run_dir, f"{name or self.plugin}.result.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
        return path


def load_results(run_dir: str) -> list[PluginResult]:
    out = []
    for fn in sorted(os.listdir(run_dir)):
        if fn.endswith(".result.json"):
            with open(os.path.join(run_dir, fn), encoding="utf-8") as fh:
                out.append(PluginResult.from_dict(json.load(fh)))
    return out
