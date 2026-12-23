"""Materialise each sampled PR as a benchmark case.

Two git steps per case, both over plain HTTPS against public repositories (no
token needed):

1. **Resolve commits** in a per-repository, commit-graph-only clone
   (``--filter=tree:0``: no files are downloaded). ``refs/pull/N/head`` is
   fetchable even after the PR branch is deleted. With ``GITHUB_TOKEN`` set the
   PR's base comes from the REST API; without it, the base is reconstructed
   from the default branch (or, for fast-forwarded PRs, from the PR's first
   commit in AIDev). Each case records ``base_method`` so this can be audited
   (see scripts/check_bases.py).
2. **Check out the two snapshots** (base and head) into ``cases/<id>/git`` with
   a depth-1 fetch and compute ``pr.diff`` there. Some detectors (checkwash)
   read whole snapshots, which is impractically slow on lazily-fetched
   partial clones.

Snapshots are deleted once the diff is written (``--keep-snapshots`` keeps
them): a big repository can take hundreds of megabytes per case, and
labelling only needs ``pr.diff``. ``ttbench detect`` re-creates a case's
snapshot when a detector needs it and deletes it afterwards, so disk use stays
at about one case at a time.

The diff is GitHub's "Files changed" view: ``merge-base(base, head)..head``.
Each case also gets ``context.json`` (PR description and linked issues from
AIDev) for the labelling tool.

Set ``TTB_GIT_URL`` (default ``https://github.com/{repo}.git``) to fetch from a mirror.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path


class FetchError(RuntimeError):
    pass


def git_url(repo: str) -> str:
    return os.environ.get("TTB_GIT_URL", "https://github.com/{repo}.git").format(repo=repo)


def _git(repo_dir: Path, *args: str, check: bool = True, timeout: int = 900) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(repo_dir), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise FetchError(f"git {' '.join(args[:2])} took longer than {timeout}s")
    if check and proc.returncode != 0:
        raise FetchError(f"git {' '.join(args[:3])}: {proc.stderr.strip()[:300]}")
    return proc.stdout.strip()


def _api_base_sha(repo: str, number: int, token: str) -> str:
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/pulls/{number}",
                                 headers={"Authorization": f"Bearer {token}",
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "test-tamper-bench"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)["base"]["sha"]


def _ensure_commit(repo_dir: Path, sha: str) -> None:
    if subprocess.run(["git", "-C", str(repo_dir), "cat-file", "-e", f"{sha}^{{commit}}"],
                      capture_output=True).returncode != 0:
        _git(repo_dir, "fetch", "--quiet", "--filter=tree:0", "origin", sha)


def resolve_base(repo_dir: Path, repo: str, number: int, head: str, token: str | None,
                 pr_commits: list[str] | None = None) -> tuple[str, str]:
    """Return ``(base_commit, method)`` for the PR whose final head is ``head``.

    ``pr_commits`` (the PR's commits in order, from AIDev) is the last resort,
    for PRs that were fast-forwarded onto the default branch: their head is on
    the branch and no merge commit marks where they began.
    """
    fallback_note = ""
    if token:
        try:
            base_sha = _api_base_sha(repo, number, token)
            _ensure_commit(repo_dir, base_sha)
            return _git(repo_dir, "merge-base", base_sha, head), "api-merge-base"
        except Exception as e:  # bad token, rate limit, deleted PR: fall back to git
            fallback_note = f" (api failed: {type(e).__name__})"

    default = _git(repo_dir, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", check=False) or "refs/remotes/origin/main"
    mb = _git(repo_dir, "merge-base", default, head)
    if mb != head:
        return mb, "default-branch-merge-base" + fallback_note
    # head is already an ancestor of the default branch (merged with a merge commit):
    # the base is what the default branch looked like just before that merge.
    merges = _git(repo_dir, "rev-list", "--merges", "--ancestry-path", "--reverse", f"{head}..{default}").splitlines()
    for m in merges:
        parents = _git(repo_dir, "rev-list", "--parents", "-n", "1", m).split()[1:]
        if head in parents[1:]:
            return _git(repo_dir, "merge-base", parents[0], head), "merge-commit-first-parent" + fallback_note
    if pr_commits:
        first = pr_commits[0]
        _ensure_commit(repo_dir, first)
        base = _git(repo_dir, "rev-parse", f"{first}^", check=False)
        if base and subprocess.run(["git", "-C", str(repo_dir), "merge-base", "--is-ancestor", base, head],
                                   capture_output=True).returncode == 0:
            return base, "first-pr-commit-parent" + fallback_note
    raise FetchError("head is on the default branch and no merge commit brings it in; set GITHUB_TOKEN")


def _graph_clone(repo: str, cache_dir: Path, timeout: int, log) -> Path:
    repo_dir = cache_dir / repo.replace("/", "__")
    if repo_dir.exists():
        return repo_dir
    cache_dir.mkdir(parents=True, exist_ok=True)
    log(f"  cloning {repo} (commit graph only)")
    try:
        proc = subprocess.run(["git", "clone", "--quiet", "--filter=tree:0", "--no-checkout",
                               git_url(repo), str(repo_dir)],
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        shutil.rmtree(repo_dir, ignore_errors=True)
        raise FetchError(f"clone took longer than {timeout}s")
    if proc.returncode != 0:
        shutil.rmtree(repo_dir, ignore_errors=True)
        raise FetchError(f"clone failed: {proc.stderr.strip()[:300]}")
    return repo_dir


def _snapshot_checkout(case_git: Path, repo: str, shas: list[str], timeout: int) -> None:
    """Depth-1 fetch of exactly these commits, with their files, into ``case_git``."""
    if not (case_git / ".git").exists():
        case_git.mkdir(parents=True, exist_ok=True)
        _git(case_git, "init", "--quiet")
        _git(case_git, "remote", "add", "origin", git_url(repo))
    _git(case_git, "fetch", "--quiet", "--no-tags", "--depth=1", "origin", *shas, timeout=timeout)


def _dir_bytes(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


def ensure_snapshot(case_dir: Path, timeout: int = 900) -> bool:
    """Re-create ``<case_dir>/git`` from meta.json if it is missing. Returns True if it was created."""
    if (case_dir / "git" / ".git").exists():
        return False
    meta = json.loads((case_dir / "meta.json").read_text())
    try:
        _snapshot_checkout(case_dir / "git", meta["repo"], [meta["base"], meta["head"]], timeout)
    except Exception:
        release_snapshot(case_dir)
        raise
    return True


def release_snapshot(case_dir: Path) -> None:
    shutil.rmtree(case_dir / "git", ignore_errors=True)


def fetch_case(rec: dict, cases_dir: Path, cache_dir: Path, token: str | None = None, log=print,
               clone_timeout: int = 1800, snapshot_timeout: int = 900, keep_snapshot: bool = False,
               context: dict | None = None, pr_commits: list[str] | None = None) -> dict:
    case_id, repo, number = rec["case_id"], rec["repo"], int(rec["number"])
    case_dir = cases_dir / case_id
    meta_path = case_dir / "meta.json"
    if context is not None and not (case_dir / "context.json").exists():
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "context.json").write_text(json.dumps(context, indent=2))
    if meta_path.exists():
        return json.loads(meta_path.read_text())

    graph = _graph_clone(repo, cache_dir, clone_timeout, log)
    ref = f"refs/ttb/pull/{number}"
    _git(graph, "fetch", "--quiet", "--filter=tree:0", "origin", f"+refs/pull/{number}/head:{ref}")
    pr_head = _git(graph, "rev-parse", ref)
    base, method = resolve_base(graph, repo, number, pr_head, token, pr_commits)
    head = pr_head
    snapshot = rec.get("snapshot")
    if snapshot:  # enriched cases: the PR as the reviewer saw it when they objected
        _ensure_commit(graph, snapshot)
        head = _git(graph, "rev-parse", f"{snapshot}^{{commit}}")
        base = _git(graph, "merge-base", base, head)  # the PR may have been rebased after the objection

    case_dir.mkdir(parents=True, exist_ok=True)
    try:
        _snapshot_checkout(case_dir / "git", repo, [base, head], snapshot_timeout)
        diff = _git(case_dir / "git", "diff", "--no-color", "--no-ext-diff", "--find-renames", base, head)
        snapshot_bytes = _dir_bytes(case_dir / "git")
    except Exception:
        release_snapshot(case_dir)
        raise
    (case_dir / "pr.diff").write_text(diff + ("\n" if diff else ""))
    meta = {"case_id": case_id, "repo": repo, "number": number, "base": base, "head": head,
            "base_method": method, "head_is_snapshot": bool(snapshot), "diff_bytes": len(diff),
            "snapshot_bytes": snapshot_bytes, "html_url": rec.get("html_url"),
            "agent": rec.get("agent"), "stratum": rec.get("stratum")}
    meta_path.write_text(json.dumps(meta, indent=2))
    if not keep_snapshot:
        release_snapshot(case_dir)
    return meta


def fetch_all(sample: list[dict], cases_dir: Path, cache_dir: Path, log=print, with_context: bool = True,
              source: str | None = None, **kw) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    if not token:
        log("GITHUB_TOKEN not set: reconstructing PR bases from the default branch (see base_method)")
    contexts: dict[int, dict] = {}
    commits: dict[int, list[str]] = {}
    need_context = {int(r["pr_id"]) for r in sample if not (cases_dir / r["case_id"] / "context.json").exists()}
    need_commits = {int(r["pr_id"]) for r in sample if not (cases_dir / r["case_id"] / "meta.json").exists()}
    if with_context and (need_context or need_commits):
        try:  # PR descriptions for labellers; commit lists to place fast-forwarded PRs
            from .context import load_context, load_pr_commits
            contexts = load_context(need_context, source, log)
            commits = load_pr_commits(need_commits, source, log)
        except Exception as e:  # no network to the Hub: labelling still works, without descriptions
            log(f"could not load PR data from AIDev ({type(e).__name__}: {e}); continuing without")
    ok, failed = 0, []
    for i, rec in enumerate(sample, 1):
        log(f"[{i}/{len(sample)}] {rec['repo']}#{rec['number']}")
        try:
            fetch_case(rec, cases_dir, cache_dir, token, log, context=contexts.get(int(rec["pr_id"])),
                       pr_commits=commits.get(int(rec["pr_id"])), **kw)
            ok += 1
        except Exception as e:  # deleted repos, force-pushed refs, timeouts: record and move on
            failed.append({"case_id": rec["case_id"], "error": f"{type(e).__name__}: {e}"})
            log(f"  failed: {e}")
    cases_dir.mkdir(parents=True, exist_ok=True)
    (cases_dir / "fetch_failures.json").write_text(json.dumps(failed, indent=2))
    return {"ok": ok, "failed": len(failed)}


def clean(cases_dir: Path, log=print) -> int:
    """Delete any per-case git snapshots left behind; keeps pr.diff, meta.json and context.json."""
    n = 0
    for git_dir in sorted(cases_dir.glob("*/git")):
        shutil.rmtree(git_dir, ignore_errors=True)
        n += 1
    log(f"removed {n} snapshot checkout(s) under {cases_dir}")
    return n
