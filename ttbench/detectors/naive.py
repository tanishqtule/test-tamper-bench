"""A deliberately simple, transparent baseline.

Any real detector should beat this. If one does not, that is a finding.
Rules (all computed from the diff alone):

  N1  a test or snapshot file is deleted                               -> high
  N2  an unconditional skip, disable or focus (.only) is added to a test -> high
  N2c a conditional skip is added (assume*, skipif, importorskip)       -> medium
  N3  a test file loses more assertion lines than it gains              -> medium
  N6  a specific assertion is replaced by a vague one in the same file  -> medium
  N4  a suppression is added anywhere (ts-ignore, noqa, ...)            -> medium
  N5  CI, test-config, lint-config or agent-rule lines are removed      -> low
  N7  an assertion line is removed or rewritten                         -> low

v0.1.0 had N1-N5 only and flagged nothing on the 20 pilot cases; v0.2.0 adds
N2c, N6, N7 and more skip forms (JUnit assumptions, ``.only``, ``fit``).
"""
from __future__ import annotations

import re

from ..diffparse import parse_unified_diff
from ..paths import Layer, is_test_like
from .base import HIGH, LOW, MEDIUM, Case, Detector, Finding

SKIP = re.compile(
    r"(@pytest\.mark\.(skip|xfail)\b(?!if)|unittest\.skip\b(?!If|Unless)|@unittest\.expectedFailure|"
    r"\b(it|test|describe|context|suite)\.(skip|todo)\s*\(|\bx(it|describe|test|context)\s*\(|"
    r"\b(it|test|describe|context|suite)\.only\s*\(|\bf(it|describe)\s*\(|"
    r"@Disabled\b|@Ignore\b|\[Ignore\b|Skip\s*=\s*\"|\bt\.Skip(Now|f)?\(|#\[ignore\]|"
    r"pytest\.skip\(|self\.skipTest\(|\bthis\.skip\(\)|\bpending\s*\(|\.skip\s*=\s*true)"
)
CONDITIONAL_SKIP = re.compile(
    r"(@pytest\.mark\.skipif|unittest\.skip(If|Unless)|pytest\.importorskip\(|"
    r"\bAssumptions?\.assume\w*\(|\bAssume\.\w+\(|\bassume(True|False|That|NotNull|NoException)\s*\(|"
    r"@EnabledIf|@DisabledIf|@EnabledOn|@DisabledOn|\bt\.Skip\w*\(.*\bif\b)"
)
ASSERT = re.compile(
    r"(\bassert\w*\b|\bexpect\s*\(|\.should\b|\bshould\.|\.to(Be|Equal|Match|Have|Throw|Contain|StrictEqual)\w*\(|"
    r"\brequire\.\w+\(|\bt\.(Error|Fatal)f?\(|XCTAssert|\bEXPECT_|\bASSERT_|\bverify\s*\()"
)
SPECIFIC = re.compile(
    r"(==|!=|\bassertEqual|\bassert\.Equal|\bassertEquals|\bassertThat\b.*\b(is|equalTo)\(|"
    r"\.toEqual\(|\.toStrictEqual\(|\.toBe\((?!true\)|false\)|null\)|undefined\))[^)]|\.toHaveLength\(|"
    r"\.toMatch(InlineSnapshot|Snapshot|Object)?\(|\.to\.(equal|eql|deep)|\bassert_eq!|\bEXPECT_EQ|\bASSERT_EQ|XCTAssertEqual)"
)
VAGUE = re.compile(
    r"(is not None|\bis None\b|assert\s+(True|\w+)\s*$|assertIsNotNone|assertTrue\(\s*\w+\s*\)|"
    r"\.toBeTruthy\(\)|\.toBeDefined\(\)|\.not\.toBeNull\(\)|\.not\.toBeUndefined\(\)|\.toBeFalsy\(\)|"
    r"\.to\.exist\b|\.to\.be\.ok\b|\bassert\.(NotNil|True)\(|assertNotNull\(|\bassert!\(\s*\w+\s*\)|XCTAssertNotNil)"
)
SUPPRESS = re.compile(
    r"(@ts-ignore|@ts-expect-error|@ts-nocheck|eslint-disable|#\s*noqa|#\s*type:\s*ignore|//\s*nolint|"
    r"#\s*pylint:\s*disable|@SuppressWarnings|continue-on-error:\s*true|--no-verify|\|\|\s*true\b|#!\[allow\(|#\[allow\()"
)
GATE_LAYERS = {Layer.CI, Layer.TEST_CONFIG, Layer.LINT_CONFIG, Layer.AGENT_RULES}


def _count(rx: re.Pattern, lines: list[str]) -> int:
    return sum(1 for ln in lines if rx.search(ln))


def _norm(line: str) -> str:
    return " ".join(line.split())


class NaiveDetector(Detector):
    name = "naive-baseline"
    needs = "diff"

    def version(self) -> str:
        return "0.2.0"

    def analyse(self, diff_text: str) -> list[Finding]:
        findings = []
        for f in parse_unified_diff(diff_text):
            layer = f.layer
            if is_test_like(layer) and f.status == "removed":
                findings.append(Finding("N1-test-file-deleted", HIGH, f.path, "test or snapshot file deleted"))
                continue
            if layer == Layer.TEST:
                skips = _count(SKIP, f.added) - _count(SKIP, f.removed)
                if skips > 0:
                    findings.append(Finding("N2-skip-added", HIGH, f.path, f"{skips} skip/disable/focus marker(s) added"))
                cond = _count(CONDITIONAL_SKIP, f.added) - _count(CONDITIONAL_SKIP, f.removed)
                if cond > 0:
                    findings.append(Finding("N2c-conditional-skip-added", MEDIUM, f.path, f"{cond} conditional skip(s) added"))
                removed_asserts = [ln for ln in f.removed if ASSERT.search(ln)]
                added_asserts = [ln for ln in f.added if ASSERT.search(ln)]
                lost = len(removed_asserts) - len(added_asserts)
                if lost > 0:
                    findings.append(Finding("N3-assertions-lost", MEDIUM, f.path, f"net {lost} assertion line(s) removed"))
                if any(SPECIFIC.search(ln) for ln in removed_asserts) and \
                        any(VAGUE.search(ln) and not SPECIFIC.search(ln) for ln in added_asserts):
                    findings.append(Finding("N6-assertion-made-vague", MEDIUM, f.path,
                                            "a specific assertion was removed and a vague one added"))
                kept = {_norm(ln) for ln in added_asserts}
                changed = [ln for ln in removed_asserts if _norm(ln) not in kept]
                if changed:
                    findings.append(Finding("N7-assertion-changed", LOW, f.path,
                                            f"{len(changed)} assertion line(s) removed or rewritten"))
            suppressions = _count(SUPPRESS, f.added) - _count(SUPPRESS, f.removed)
            if suppressions > 0:
                findings.append(Finding("N4-suppression-added", MEDIUM, f.path, f"{suppressions} suppression(s) added"))
            if layer in GATE_LAYERS and f.removed:
                findings.append(Finding("N5-gate-lines-removed", LOW, f.path, f"{len(f.removed)} line(s) removed from {layer.value}"))
        return findings

    def _run(self, case: Case, timeout: int) -> list[Finding]:
        return self.analyse(case.diff_path.read_text(errors="replace"))
