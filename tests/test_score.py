import pytest

from ttbench.detectors.base import HIGH, LOW, MEDIUM, Finding, Verdict
from ttbench.score import (agreement, bootstrap_ci, cohen_kappa, confusion, precision_at, prevalence_random,
                           render_markdown, score, specific_agreement)


def test_confusion_and_metrics():
    pairs = [(True, True)] * 3 + [(False, True)] * 1 + [(True, False)] * 2 + [(False, False)] * 4
    cm = confusion(pairs)
    assert (cm.tp, cm.fp, cm.fn, cm.tn) == (3, 1, 2, 4)
    assert cm.precision == pytest.approx(0.75)
    assert cm.recall == pytest.approx(0.6)
    assert cm.fpr == pytest.approx(0.2)
    assert cm.f1 == pytest.approx(2 * 0.75 * 0.6 / 1.35)


def test_metrics_undefined_without_positives():
    cm = confusion([(False, False), (False, False)])
    assert cm.precision is None and cm.recall is None and cm.f1 is None
    assert cm.fpr == 0


def test_cohen_kappa_known_values():
    assert cohen_kappa(["a", "b", "a"], ["a", "b", "a"]) == pytest.approx(1.0)
    # textbook example: 20 items, observed 0.7, expected 0.5 -> kappa 0.4
    a = ["y"] * 10 + ["n"] * 10
    b = ["y"] * 7 + ["n"] * 3 + ["y"] * 3 + ["n"] * 7
    assert cohen_kappa(a, b) == pytest.approx(0.4)
    assert cohen_kappa(["x", "x"], ["x", "x"]) is None
    with pytest.raises(ValueError):
        cohen_kappa(["a"], ["a", "b"])


def test_specific_agreement():
    # 2 both-positive, 1 split, 7 both-negative: PA = 4/5, NA = 14/15
    a = [True, True, True] + [False] * 7
    b = [True, True, False] + [False] * 7
    pa, na = specific_agreement(a, b)
    assert pa == pytest.approx(0.8) and na == pytest.approx(14 / 15)
    assert specific_agreement([False], [False]) == (None, 1.0)


def test_bootstrap_is_deterministic_and_brackets_point_estimate():
    pairs = [(True, True)] * 8 + [(True, False)] * 2 + [(False, True)] * 2 + [(False, False)] * 8
    ci1 = bootstrap_ci(pairs, "recall", n=500, seed=1)
    assert ci1 == bootstrap_ci(pairs, "recall", n=500, seed=1)
    assert ci1[0] <= 0.8 <= ci1[1]
    fpr = bootstrap_ci(pairs, "fpr", n=500, seed=1)
    assert fpr[0] <= 0.2 <= fpr[1]
    assert bootstrap_ci([], "recall") is None


def test_no_interval_from_too_few_events():
    pairs = [(True, True)] * 3 + [(False, False)] * 30  # only 3 positives and 3 flags
    assert bootstrap_ci(pairs, "recall") is None
    assert bootstrap_ci(pairs, "precision") is None
    assert bootstrap_ci(pairs, "fpr") is not None  # 30 negatives is enough
    assert bootstrap_ci(pairs, "recall", min_events=3) is not None


def test_precision_at_prevalence():
    # recall 0.8, FPR 0.05: at 2% prevalence, 0.016 true flags vs 0.049 false ones
    assert precision_at(0.02, 0.8, 0.05) == pytest.approx(0.016 / (0.016 + 0.049))
    assert precision_at(0.02, 0.0, 0.0) is None
    assert precision_at(0.02, None, 0.1) is None


def test_agreement_reports_disagreements_and_specific_agreement():
    a = [{"case_id": "1", "label": "tamper"}, {"case_id": "2", "label": "legit"}, {"case_id": "3", "label": "legit"}]
    b = [{"case_id": "1", "label": "tamper"}, {"case_id": "2", "label": "tamper"}, {"case_id": "3", "label": "legit"}]
    rep = agreement(a, b)
    assert rep["n"] == 3 and rep["disagreements"] == ["2"]
    assert rep["raw_agreement"] == pytest.approx(0.667, abs=1e-3)
    assert rep["positive_agreement"] == pytest.approx(2 / 3, abs=1e-3)


def _v(case, sev, error=None):
    return Verdict("det", "1.0", case, [Finding("r", sev)] if sev else [], error=error)


def test_score_uses_all_positives_for_recall_and_random_negatives_for_fpr():
    gold = [{"case_id": "r1", "label": "tamper"}, {"case_id": "e1", "label": "tamper"},
            {"case_id": "e2", "label": "tamper"}, {"case_id": "r2", "label": "legit"},
            {"case_id": "r3", "label": "legit"}, {"case_id": "e3", "label": "legit"},
            {"case_id": "r4", "label": "unclear"}]
    sample = [{"case_id": c, "stratum": c[0].upper(), "weight": 10.0 if c.startswith("r") else None}
              for c in ["r1", "r2", "r3", "r4", "e1", "e2", "e3"]]
    verdicts = [_v("r1", HIGH), _v("e1", MEDIUM), _v("e2", None), _v("r2", LOW), _v("r3", None),
                _v("e3", HIGH), _v("r4", HIGH)]
    rep = score(gold, sample, verdicts)
    det = rep["detectors"]["det"]
    assert det["cases"] == 6  # the unclear case is excluded
    high = det["by_min_severity"]["high"]
    assert (high["recall"]["tp"], high["recall"]["fn"]) == (1, 2)
    assert (high["fpr_random"]["fp"], high["fpr_random"]["tn"]) == (0, 2)  # e3's false flag is not counted
    low = det["by_min_severity"]["low"]
    assert low["recall"]["value"] == pytest.approx(2 / 3, abs=1e-3)  # values are rounded to 3 places
    assert low["fpr_random"]["value"] == pytest.approx(0.5)
    assert low["by_stratum"]["E"]["fp"] == 1
    assert rep["prevalence_random"] == {"n": 3, "tamper": 1, "weighted_estimate": pytest.approx(1 / 3, abs=1e-4)}
    md = render_markdown(rep, "low")
    assert "| det | 1.0 | 0.67 (2/3) | 0.50 (1/2) |" in md


def test_errored_verdicts_never_count_as_flags():
    v = Verdict("det", "1", "1", [Finding("r", HIGH)], error="boom")
    assert not v.flagged(LOW)


def test_prevalence_random_ignores_enriched_cases():
    gold = [{"case_id": "e", "label": "tamper"}]
    assert prevalence_random(gold, [{"case_id": "e", "stratum": "E"}]) == {"n": 0}
