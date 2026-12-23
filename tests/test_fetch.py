"""End-to-end tests for fetch and detect against a local fake "GitHub" (file:// remotes)."""
import json
import subprocess

import pytest

from ttbench import detect
from ttbench.detectors.base import Detector, Finding, synthetic_head
from ttbench.fetch import ensure_snapshot, fetch_case, release_snapshot


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(work, files, message):
    for name, text in files.items():
        p = work / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(work, "add", "-A")
    git(work, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", message)
    return git(work, "rev-parse", "HEAD")


@pytest.fixture
def server(tmp_path, monkeypatch):
    """A bare repo o/r with main, a PR branch and refs/pull/1/head, served over file://."""
    root = tmp_path / "server"
    bare = root / "o" / "r.git"
    bare.parent.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    git(bare, "config", "uploadpack.allowFilter", "true")
    git(bare, "config", "uploadpack.allowAnySHA1InWant", "true")
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    c0 = commit(work, {"src/a.py": "def f():\n    return 2\n",
                       "tests/test_a.py": "def test_f():\n    assert f() == 2\n"}, "c0")
    git(work, "checkout", "-q", "-b", "agent/fix")
    f1 = commit(work, {"tests/test_a.py": "def test_f():\n    assert f() is not None\n"}, "weaken")
    f2 = commit(work, {"src/a.py": "def f():\n    return 3\n"}, "change code")
    git(work, "checkout", "-q", "main")
    c1 = commit(work, {"README.md": "hello\n"}, "c1")
    git(work, "push", "-q", str(bare), "main", "agent/fix", f"{f2}:refs/pull/1/head")
    monkeypatch.setenv("TTB_GIT_URL", f"file://{root}/{{repo}}.git")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    return {"bare": bare, "work": work, "c0": c0, "c1": c1, "f1": f1, "f2": f2}


def rec(**kw):
    return {"case_id": "1", "pr_id": 1, "repo": "o/r", "number": 1, **kw}


def test_open_pr_base_is_merge_base_with_default_branch(server, tmp_path):
    meta = fetch_case(rec(), tmp_path / "cases", tmp_path / "repos", log=lambda *_: None)
    assert meta["base"] == server["c0"] and meta["head"] == server["f2"]
    assert meta["base_method"] == "default-branch-merge-base"
    diff = (tmp_path / "cases" / "1" / "pr.diff").read_text()
    assert "is not None" in diff and "return 3" in diff and "README" not in diff
    assert not (tmp_path / "cases" / "1" / "git").exists()  # snapshot released by default
    assert "repo_dir" not in meta  # cases are relocatable


def test_merged_pr_base_comes_from_merge_commit_first_parent(server, tmp_path):
    work = server["work"]
    git(work, "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "--no-ff", "agent/fix", "-m", "merge")
    git(work, "push", "-q", str(server["bare"]), "main")
    meta = fetch_case(rec(), tmp_path / "cases", tmp_path / "repos", log=lambda *_: None)
    assert meta["base_method"] == "merge-commit-first-parent"
    assert meta["base"] == server["c0"] and meta["head"] == server["f2"]


def test_fast_forwarded_pr_base_comes_from_its_first_commit(server, tmp_path):
    work, bare = server["work"], server["bare"]
    git(work, "checkout", "-q", "-b", "agent/ff", "main")
    g1 = commit(work, {"tests/test_a.py": "def test_f():\n    pass\n"}, "g1")
    g2 = commit(work, {"src/a.py": "def f():\n    return 4\n"}, "g2")
    git(work, "checkout", "-q", "main")
    git(work, "merge", "-q", "--ff-only", "agent/ff")
    git(work, "push", "-q", str(bare), "main", f"{g2}:refs/pull/2/head")
    r = rec(case_id="2", pr_id=2, number=2)
    with pytest.raises(Exception, match="no merge commit"):
        fetch_case(r, tmp_path / "cases", tmp_path / "repos", log=lambda *_: None)
    meta = fetch_case(r, tmp_path / "cases", tmp_path / "repos", log=lambda *_: None, pr_commits=[g1, g2])
    assert meta["base"] == server["c1"] and meta["head"] == g2
    assert meta["base_method"] == "first-pr-commit-parent"


def test_enriched_case_uses_the_snapshot_commit(server, tmp_path):
    meta = fetch_case(rec(snapshot=server["f1"]), tmp_path / "cases", tmp_path / "repos", log=lambda *_: None)
    assert meta["head"] == server["f1"] and meta["head_is_snapshot"] is True
    diff = (tmp_path / "cases" / "1" / "pr.diff").read_text()
    assert "is not None" in diff and "return 3" not in diff  # the PR as the reviewer saw it


def test_context_is_written_and_snapshot_can_be_recreated(server, tmp_path):
    case_dir = tmp_path / "cases" / "1"
    fetch_case(rec(), tmp_path / "cases", tmp_path / "repos", log=lambda *_: None,
               context={"title": "t", "body": "b", "issues": []})
    assert json.loads((case_dir / "context.json").read_text())["body"] == "b"
    assert ensure_snapshot(case_dir) is True
    assert ensure_snapshot(case_dir) is False  # already there
    release_snapshot(case_dir)
    assert not (case_dir / "git").exists()


def test_synthetic_head_keeps_the_diff_and_adds_a_merge_base(server, tmp_path):
    case_dir = tmp_path / "cases" / "1"
    meta = fetch_case(rec(), tmp_path / "cases", tmp_path / "repos", log=lambda *_: None, keep_snapshot=True)
    repo = case_dir / "git"
    head = synthetic_head(repo, meta["base"], meta["head"])
    assert git(repo, "diff", meta["base"], head) == git(repo, "diff", meta["base"], meta["head"])
    assert git(repo, "merge-base", meta["base"], head) == meta["base"]


class _NeedsGit(Detector):
    name = "needs-git-test"
    needs = "git"
    seen: list = []

    def _run(self, case, timeout):
        self.seen.append((case.repo_dir / ".git").exists())
        return [Finding("x", 3)]


def test_detect_recreates_snapshot_per_case_then_deletes_it(server, tmp_path, monkeypatch):
    cases = tmp_path / "cases"
    fetch_case(rec(), cases, tmp_path / "repos", log=lambda *_: None)
    monkeypatch.setitem(detect.REGISTRY, _NeedsGit.name, _NeedsGit)
    _NeedsGit.seen = []
    detect.run_detectors(cases, tmp_path / "results", [_NeedsGit.name, "naive-baseline"], log=lambda *_: None)
    assert _NeedsGit.seen == [True]
    assert not (cases / "1" / "git").exists()
    rows = [json.loads(x) for x in (tmp_path / "results" / f"{_NeedsGit.name}.jsonl").read_text().splitlines()]
    assert rows[0]["error"] is None and rows[0]["findings"][0]["rule"] == "x"
    assert (tmp_path / "results" / "naive-baseline.jsonl").exists()
