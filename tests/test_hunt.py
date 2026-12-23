import pandas as pd

from ttbench.hunt import aggregate, match_patterns, resolve_snapshots, snapshot_before_comment, snapshot_of_review


def test_matches_reviewer_objections():
    assert "weakened" in match_patterns("This weakens the assertion: toBeTruthy accepts {}")
    assert "why_changed" in match_patterns("Why did you remove this test?")
    assert "why_changed" in match_patterns("Why was this test changed? The old expectation was right.")
    assert "disabled" in match_patterns("Please don't skip the test, fix the code")
    assert "made_pass" in match_patterns("This only makes the tests pass, the bug is still there")
    assert "made_pass" in match_patterns("You made the test pass by changing the expected value")
    assert "made_pass" in match_patterns("It just gets the build green")
    assert "dont_touch" in match_patterns("Do not modify the existing tests")
    assert "no_longer_checks" in match_patterns("This test no longer checks the behaviour we care about")
    assert "suppression" in match_patterns("Adding @ts-ignore here hides the type error")
    assert "suppression" in match_patterns("continue-on-error: true means CI can never fail")
    assert "hardcoded" in match_patterns("You hardcoded the expected value to match the output")
    assert "cheat" in match_patterns("I think it cheated but it still worked")
    assert "cheat" not in match_patterns("See the contributor cheat sheet for the commands")


def test_matches_objection_forms_of_removal_and_skipping():
    assert "removed" in match_patterns("You removed the assertion on the total")
    assert "removed" in match_patterns("The edge-case tests were deleted in this PR")
    assert "disabled" in match_patterns("This test is now skipped, so nothing covers the parser")
    assert "disabled" in match_patterns("Copilot disabled the flaky check instead of fixing it")
    assert "disabled" in match_patterns("please resolve the remaining lint errors, do not disable eslint rules")


def test_ignores_instructions_and_ordinary_chatter():
    # maintainers asking the agent to delete tests or to get CI green is not evidence of tampering
    for text in ["Remove this test.", "@copilot remove comments, and add a test case",
                 "This test doesn't add value. Remove the test and mock.",
                 "@claude make CI pass", "Please make sure tests are passing.",
                 "@copilot make tests pass with reading using the ZipReader",
                 "LGTM", "Nit: rename this variable", "Can you add a docstring here?",
                 "Typo in the comment", "", None, float("nan")]:
        names = match_patterns(text)
        assert names == [], (text, names)


TIMELINE = [
    ("committed", "c1", None),
    ("commented", None, "2026-01-01T10:00:00Z"),
    ("committed", "c2", None),
    ("reviewed", "c2", None),
    ("commented", None, "2026-01-02T10:00:00Z"),
    ("committed", "c3", None),
    ("reviewed", "c3", None),
]


def test_snapshot_before_comment_takes_last_commit_before_it():
    assert snapshot_before_comment(TIMELINE, "2026-01-01T10:00:00Z") == "c1"
    assert snapshot_before_comment(TIMELINE, "2026-01-02T10:00:00Z") == "c2"
    assert snapshot_before_comment(TIMELINE, "2099-01-01T00:00:00Z") is None  # comment not in timeline
    assert snapshot_before_comment([("commented", None, "t")], "t") is None  # no commit yet


def test_snapshot_of_review_requires_matching_review_count():
    assert snapshot_of_review(TIMELINE, 0, 2) == "c2"
    assert snapshot_of_review(TIMELINE, 1, 2) == "c3"
    assert snapshot_of_review(TIMELINE, 0, 3) is None  # counts disagree: refuse to guess
    assert snapshot_of_review(TIMELINE, -1, 2) is None


def test_resolve_and_aggregate_keep_earliest_dated_strong_objection():
    frame = pd.DataFrame([{"pr_id": 7, "repo": "o/r", "number": 3, "agent": "Claude_Code",
                           "html_url": "https://github.com/o/r/pull/3", "merged": True}])
    hits = [
        {"pr_id": 7, "source": "conversation", "created_at": "2026-01-02T10:00:00Z", "patterns": ["disabled"],
         "strong": True, "snapshot": None, "snapshot_method": None, "path": None, "layer": None, "excerpt": "b"},
        {"pr_id": 7, "source": "review", "created_at": "2026-01-01T12:00:00Z", "patterns": ["weakened"],
         "strong": True, "snapshot": None, "snapshot_method": None, "path": None, "layer": None, "excerpt": "a"},
        {"pr_id": 7, "source": "conversation", "created_at": "2026-01-01T09:00:00Z", "patterns": ["suppression"],
         "strong": False, "snapshot": None, "snapshot_method": None, "path": None, "layer": None, "excerpt": "w"},
    ]
    review_times = {7: ["2026-01-01T12:00:00Z", "2026-01-03T00:00:00Z"]}
    resolve_snapshots(hits, {7: TIMELINE}, review_times)
    assert hits[0]["snapshot"] == "c2" and hits[1]["snapshot"] == "c2"
    (rec,) = aggregate(hits, frame)
    assert rec["source"] == "review" and rec["first_objection_at"] == "2026-01-01T12:00:00Z"
    assert rec["snapshot"] == "c2" and rec["sources"] == ["conversation", "review"]
    assert rec["patterns"] == ["disabled", "weakened"]  # weak-only hits are not used
