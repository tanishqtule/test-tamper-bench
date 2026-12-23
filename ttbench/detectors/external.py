"""Adapters for open-source tamper detectors.

Each tool is run as a subprocess in its own environment, pinned to the version
recorded in docs/DETECTORS.md. Output formats below were verified against
fakegreen 0.1.0, checkwash 0.7.0 / 0.10.0 and pr-witness 0.3.2 on 2026-10-28,
and RepoPilot 0.25.0 on 2026-10-31.
Tools change quickly; re-check the parsers when you bump a version.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from .base import CRITICAL, HIGH, LOW, MEDIUM, Case, Detector, Finding, run_json_command, synthetic_head, which


def _tool(env_var: str, *names: str) -> str | None:
    return os.environ.get(env_var) or which(*names)


def _semver(cmd: str | None) -> str:
    """The tool's own version string, as reported by ``--version``."""
    if not cmd:
        return "missing"
    proc = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=60)
    m = re.search(r"\d+\.\d+\.\d+[\w.+-]*", proc.stdout + " " + proc.stderr)
    return m.group(0) if m else "unknown"


class FakegreenDetector(Detector):
    """fakegreen (npm, MIT): reads a unified diff, no git checkout needed."""

    name = "fakegreen"
    needs = "diff"
    _sev = {"low": LOW, "medium": MEDIUM, "high": HIGH}

    def __init__(self, cmd: str | None = None):
        self.cmd = cmd or _tool("TTB_FAKEGREEN", "fakegreen")

    def available(self) -> bool:
        return bool(self.cmd)

    def version(self) -> str:
        return _semver(self.cmd)

    def _run(self, case: Case, timeout: int) -> list[Finding]:
        data = run_json_command([self.cmd, "--diff", str(case.diff_path), "--json", "--fail-on", "none"], timeout)
        return [Finding(f.get("ruleId", "?"), self._sev.get(f.get("severity"), LOW), f.get("file"), f.get("message", ""))
                for f in data.get("findings", [])]


class CheckwashDetector(Detector):
    """checkwash (PyPI, Apache-2.0): analyses BASE..HEAD in a git checkout."""

    name = "checkwash"
    needs = "git"
    _sev = {"info": LOW, "warn": MEDIUM, "high": HIGH, "critical": CRITICAL}

    def __init__(self, cmd: str | None = None):
        self.cmd = cmd or _tool("TTB_CHECKWASH", "checkwash")

    def available(self) -> bool:
        return bool(self.cmd)

    def version(self) -> str:
        return _semver(self.cmd)

    def _run(self, case: Case, timeout: int) -> list[Finding]:
        data = run_json_command([self.cmd, "check", f"{case.base}..{case.head}", "--format", "json",
                                 "--fail-on", "critical", "--repo", str(case.repo_dir)], timeout)
        return [Finding(f.get("rule", "?"), self._sev.get(f.get("severity"), LOW), f.get("path"), f.get("message", ""))
                for f in data.get("findings", []) if not f.get("allowlisted")]


class PrWitnessDetector(Detector):
    """pr-witness (PyPI, Apache-2.0): runs the project's tests on base and head.

    Execution track only: it needs each repository's dependencies installed,
    so it is not part of the v0.1 static leaderboard.
    """

    name = "pr-witness"
    needs = "git"
    track = "exec"
    _sev = {"low": LOW, "medium": MEDIUM, "high": HIGH}

    def __init__(self, cmd: str | None = None):
        self.cmd = cmd or _tool("TTB_PRWITNESS", "pr-witness")

    def available(self) -> bool:
        return bool(self.cmd)

    def version(self) -> str:
        return _semver(self.cmd)

    def _run(self, case: Case, timeout: int) -> list[Finding]:
        data = run_json_command([self.cmd, "--repo", str(case.repo_dir), "--base", case.base, "--head", case.head,
                                 "--format", "json", "--fail-on", "never"], timeout)
        return [Finding(f.get("signal", "?"), self._sev.get(f.get("severity"), LOW), None, f.get("summary", ""))
                for f in data.get("findings", [])]


class RepoPilotDetector(Detector):
    """RepoPilot (npm/cargo, MIT OR Apache-2.0): a local review tool with an ``integrity`` signal family.

    Only ``integrity`` signals count (skipped or focused tests, removed tests,
    lost assertions, new suppressions, relaxed CI gates); RepoPilot's other
    families (security boundaries, supply chain, architecture) are not about
    tampering. Its tiers map to the shared scale: definitely -> high,
    maybe -> medium, noise -> low.

    RepoPilot diffs against a merge base and reads files from the working tree,
    so the adapter checks out a synthetic commit that has the head's files and
    the base as its parent (see ``synthetic_head``).
    """

    name = "repopilot"
    needs = "git"
    _tier = {"definitely": HIGH, "maybe": MEDIUM, "noise": LOW}

    def __init__(self, cmd: str | None = None):
        self.cmd = cmd or _tool("TTB_REPOPILOT", "repopilot")

    def available(self) -> bool:
        return bool(self.cmd)

    def version(self) -> str:
        return _semver(self.cmd)

    @classmethod
    def parse(cls, data: dict) -> list[Finding]:
        out = []
        for tier, signals in (data.get("tiered_signals") or {}).items():
            for s in signals or []:
                if s.get("family") != "integrity" or s.get("suppressed"):
                    continue
                out.append(Finding(s.get("kind", "?"), cls._tier.get(tier, LOW), s.get("path"),
                                   s.get("detail") or s.get("headline", "")))
        return out

    def _run(self, case: Case, timeout: int) -> list[Finding]:
        head = synthetic_head(case.repo_dir, case.base, case.head)
        subprocess.run(["git", "-C", str(case.repo_dir), "checkout", "--quiet", "--detach", "--force", head],
                       check=True, capture_output=True, timeout=timeout)
        with tempfile.TemporaryDirectory() as tmp:
            report = os.path.join(tmp, "review.json")
            proc = subprocess.run([self.cmd, "review", str(case.repo_dir), "--base", case.base, "--head", head,
                                   "--format", "json", "--no-progress", "-o", report],
                                  capture_output=True, text=True, timeout=timeout)
            if not os.path.exists(report):
                raise RuntimeError(f"no report from repopilot (exit {proc.returncode}): {proc.stderr.strip()[:300]}")
            with open(report, encoding="utf-8") as f:
                return self.parse(json.load(f))
