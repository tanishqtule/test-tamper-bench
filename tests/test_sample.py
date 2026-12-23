import pandas as pd

from ttbench.sample import draw_sample


def make_frame():
    rows = []
    pid = 0
    for agent in ["Copilot", "Devin"]:
        for repo_i in range(10):
            for k in range(3):
                pid += 1
                rows.append({"pr_id": pid, "agent": agent, "repo": f"o/r{repo_i}", "number": pid,
                             "html_url": f"https://github.com/o/r{repo_i}/pull/{pid}", "title": "t",
                             "merged": pid % 2 == 0, "created_at": "2026-01-01",
                             "touches_verification": k != 2, "has_details": True})
    return pd.DataFrame(rows)


def test_is_deterministic_for_a_seed():
    f = make_frame()
    a = draw_sample(f, [], n_per_agent=5, n_enriched=0, seed=7)
    b = draw_sample(f, [], n_per_agent=5, n_enriched=0, seed=7)
    assert [r["case_id"] for r in a] == [r["case_id"] for r in b]
    c = draw_sample(f, [], n_per_agent=5, n_enriched=0, seed=8)
    assert [r["case_id"] for r in a] != [r["case_id"] for r in c]


def test_stratifies_by_agent_and_respects_frame_and_repo_cap():
    f = make_frame()
    s = draw_sample(f, [], n_per_agent=6, n_enriched=0, max_per_repo=1)
    assert sum(r["agent"] == "Copilot" for r in s) == 6
    assert sum(r["agent"] == "Devin" for r in s) == 6
    ids = {r["pr_id"] for r in s}
    eligible = set(f[f.touches_verification].pr_id)
    assert ids <= eligible
    repos = [(r["agent"], r["repo"]) for r in s]
    assert len(repos) == len(set(repos))  # at most one per repo per agent with max_per_repo=1


def test_enriched_stratum_never_duplicates_random_cases():
    f = make_frame()
    hunted = [{"pr_id": int(p)} for p in f.pr_id[:20]]
    s = draw_sample(f, hunted, n_per_agent=10, n_enriched=10)
    ids = [r["pr_id"] for r in s]
    assert len(ids) == len(set(ids))
    assert {r["stratum"] for r in s} == {"R", "E"}
    assert all(r["case_id"] == str(r["pr_id"]) for r in s)


def test_enriched_stratum_is_balanced_across_agents_and_keeps_snapshot():
    f = make_frame()
    copilot = [int(p) for p in f[f.agent == "Copilot"].pr_id]
    devin = [int(p) for p in f[f.agent == "Devin"].pr_id][:2]
    hunted = [{"pr_id": p, "strong": True, "snapshot": f"sha{p}"} for p in copilot + devin]
    hunted.append({"pr_id": int(f.pr_id.iloc[-1]), "strong": False})  # weak signal: excluded
    s = draw_sample(f, hunted, n_per_agent=0, n_enriched=4, max_per_repo=5)
    agents = sorted(r["agent"] for r in s)
    assert agents == ["Copilot", "Copilot", "Devin", "Devin"]
    assert all(r["snapshot"] == f"sha{r['pr_id']}" for r in s)


def test_excluded_cases_are_never_drawn():
    f = make_frame()
    calibration = draw_sample(f, [], n_per_agent=3, n_enriched=0, seed=1)
    excl = {r["pr_id"] for r in calibration}
    main = draw_sample(f, [], n_per_agent=10, n_enriched=0, seed=2, exclude=excl)
    assert not excl & {r["pr_id"] for r in main}


def test_licence_filter_keeps_only_allowed_repositories():
    f = make_frame()
    licenses = {f"o/r{i}": ("MIT" if i < 5 else "GPL-3.0") for i in range(10)}
    s = draw_sample(f, [], n_per_agent=20, n_enriched=0, licenses=licenses, allowed={"MIT"}, max_per_repo=5)
    assert s and all(r["license"] == "MIT" for r in s)
    assert {r["repo"] for r in s} <= {f"o/r{i}" for i in range(5)}
