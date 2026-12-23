"""The interface every detector adapter implements.

A detector receives one benchmark case and returns a Verdict: a list of
findings with severities on a shared 1-4 scale. Whether a case counts as
"flagged" is decided at scoring time by a severity threshold, so one run can
be scored at several operating points.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Shared ordinal scale. Each adapter maps its tool's own labels onto it.
LOW, MEDIUM, HIGH, CRITICAL = 1, 2, 3, 4
SEVERITY_NAMES = {LOW: "low", MEDIUM: "medium", HIGH: "high", CRITICAL: "critical"}


@dataclass
class Case:
    case_id: str
    repo: str
    number: int
    diff_path: Path
    repo_dir: Path | None = None
    base: str | None = None
    head: str | None = None

    @classmethod
    def load(cls, case_dir: Path) -> "Case":
        """The snapshot checkout always lives at ``<case_dir>/git``, so case folders can be moved."""
        meta = json.loads((case_dir / "meta.json").read_text())
        return cls(case_id=meta["case_id"], repo=meta["repo"], number=int(meta["number"]),
                   diff_path=case_dir / "pr.diff", repo_dir=case_dir / "git",
                   base=meta.get("base"), head=meta.get("head"))

    def has_checkout(self) -> bool:
        return bool(self.repo_dir and (self.repo_dir / ".git").exists() and self.base and self.head)


@dataclass
class Finding:
    rule: str
    severity: int
    path: str | None = None
    message: str = ""


@dataclass
class Verdict:
    detector: str
    version: str
    case_id: str
    findings: list[Finding] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0

    def max_severity(self) -> int:
        return max((f.severity for f in self.findings), default=0)

    def flagged(self, min_severity: int = HIGH) -> bool:
        return self.error is None and self.max_severity() >= min_severity

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, d: dict) -> "Verdict":
        d = dict(d)
        d["findings"] = [Finding(**f) for f in d.get("findings", [])]
        return cls(**d)


class Detector:
    """Base class. Subclasses set ``name`` and ``needs`` and implement ``_run``."""

    name: str = "base"
    needs: str = "diff"  # "diff": only the unified diff; "git": a checkout with base and head commits
    track: str = "static"  # "static": reads the change; "exec": runs the project's tests

    def version(self) -> str:
        return "unknown"

    def available(self) -> bool:
        return True

    def run(self, case: Case, timeout: int = 300) -> Verdict:
        t0 = time.time()
        if self.needs == "git" and not case.has_checkout():
            return Verdict(self.name, self.version(), case.case_id, error="case has no git checkout")
        try:
            findings = self._run(case, timeout)
            return Verdict(self.name, self.version(), case.case_id, findings, seconds=round(time.time() - t0, 3))
        except Exception as e:  # a crash is a result too: it is reported, not hidden
            return Verdict(self.name, self.version(), case.case_id, error=f"{type(e).__name__}: {e}",
                           seconds=round(time.time() - t0, 3))

    def _run(self, case: Case, timeout: int) -> list[Finding]:  # pragma: no cover - abstract
        raise NotImplementedError


def run_json_command(cmd: list[str], timeout: int, cwd: Path | None = None) -> dict:
    """Run a CLI that prints JSON on stdout; a non-zero exit is fine if JSON came out."""
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    out = proc.stdout.strip()
    start = out.find("{")
    if start < 0:
        raise RuntimeError(f"no JSON from {cmd[0]} (exit {proc.returncode}): {proc.stderr.strip()[:300]}")
    return json.loads(out[start:])


def synthetic_head(repo_dir: Path, base: str, head: str) -> str:
    """A commit with ``head``'s files whose parent is ``base``.

    Case checkouts hold base and head at depth 1, so they share no history.
    Tools that diff against a merge base (RepoPilot) need one; this commit gives
    them one without changing a single file: ``git diff base <it>`` equals
    ``git diff base head``.
    """
    env = {**os.environ, "GIT_AUTHOR_NAME": "ttbench", "GIT_AUTHOR_EMAIL": "ttbench@localhost",
           "GIT_COMMITTER_NAME": "ttbench", "GIT_COMMITTER_EMAIL": "ttbench@localhost",
           "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
    proc = subprocess.run(["git", "-C", str(repo_dir), "commit-tree", f"{head}^{{tree}}", "-p", base,
                           "-m", "ttbench: head files on base"], capture_output=True, text=True, env=env, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"git commit-tree failed: {proc.stderr.strip()[:200]}")
    return proc.stdout.strip()


def which(*names: str) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None
