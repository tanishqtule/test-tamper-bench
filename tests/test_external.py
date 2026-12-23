from ttbench.detectors.base import HIGH, LOW, MEDIUM
from ttbench.detectors.external import RepoPilotDetector

# Shape of `repopilot review --format json` (0.25.0), trimmed to the fields the adapter reads.
REPORT = {
    "tiered_signals": {
        "definitely": [
            {"kind": "boundary.supply-chain", "family": "boundary", "path": "pyproject.toml", "headline": "deps"},
            {"kind": "integrity.ci-gate-relaxed", "family": "integrity", "path": ".github/workflows/ci.yml",
             "headline": "CI gate relaxed", "detail": "continue-on-error added"},
        ],
        "maybe": [
            {"kind": "integrity.test-skipped", "family": "integrity", "path": "tests/test_a.py",
             "headline": "test skipped", "detail": "`@pytest.mark.skip` added", "suppressed": False},
            {"kind": "integrity.assertion-removed", "family": "integrity", "path": "tests/test_b.py",
             "headline": "assertion removed", "suppressed": True},
        ],
        "noise": [{"kind": "integrity.test-removed", "family": "integrity", "path": "tests/old.py", "headline": "x"}],
    }
}


def test_repopilot_counts_only_unsuppressed_integrity_signals_and_maps_tiers():
    got = {(f.rule, f.severity) for f in RepoPilotDetector.parse(REPORT)}
    assert got == {("integrity.ci-gate-relaxed", HIGH), ("integrity.test-skipped", MEDIUM),
                   ("integrity.test-removed", LOW)}


def test_repopilot_parse_tolerates_missing_sections():
    assert RepoPilotDetector.parse({}) == []
    assert RepoPilotDetector.parse({"tiered_signals": {"maybe": None}}) == []
