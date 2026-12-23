"""PR description and linked issues from AIDev, shown to labellers inline.

Labellers judge whether a weakened check was *justified*, which needs the PR's
stated intent. Showing it inline keeps them off the PR page, which would reveal
reviewer comments (and, for enriched cases, the objection that got the PR
hunted). It also means every labeller, now or later, sees the same evidence.

AIDev stores descriptions as of its mining date (cutoff 2026-03-31).
"""
from __future__ import annotations

from .aidev import iter_row_groups

MAX_BODY = 6000
MAX_ISSUE_BODY = 2000
MAX_ISSUES = 3


def _clip(text: str | None, n: int) -> str:
    text = (text or "").replace("\r\n", "\n").strip()
    return text if len(text) <= n else text[:n].rstrip() + f"\n[... {len(text) - n} more characters]"


def load_context(pr_ids: set[int], source: str | None = None, log=print) -> dict[int, dict]:
    """``{pr_id: {"title", "body", "issues": [{"number", "title", "body"}]}}`` for the given PRs."""
    out: dict[int, dict] = {}
    if not pr_ids:
        return out
    for i, total, tbl in iter_row_groups("pull_request", ["id", "title", "body"], source):
        df = tbl.to_pandas()
        df = df[df["id"].isin(pr_ids)]
        for pid, title, body in zip(df["id"], df["title"], df["body"]):
            out[int(pid)] = {"title": title or "", "body": _clip(body, MAX_BODY), "issues": []}
        log(f"pull_request: row group {i + 1}/{total}")
    links: dict[int, list[int]] = {}
    for _, _, tbl in iter_row_groups("related_issue", ["pr_id", "issue_id"], source):
        df = tbl.to_pandas()
        df = df[df["pr_id"].isin(pr_ids)]
        for pid, iid in zip(df["pr_id"], df["issue_id"]):
            links.setdefault(int(pid), []).append(int(iid))
    wanted = {iid for ids in links.values() for iid in ids}
    issues: dict[int, dict] = {}
    if wanted:
        for _, _, tbl in iter_row_groups("issue", ["id", "number", "title", "body"], source):
            df = tbl.to_pandas()
            df = df[df["id"].isin(wanted)]
            for iid, num, title, body in zip(df["id"], df["number"], df["title"], df["body"]):
                issues[int(iid)] = {"number": int(num), "title": title or "", "body": _clip(body, MAX_ISSUE_BODY)}
    for pid, ids in links.items():
        if pid in out:
            out[pid]["issues"] = [issues[i] for i in ids if i in issues][:MAX_ISSUES]
    log(f"context: {len(out)} of {len(pr_ids)} PR descriptions, {sum(len(v['issues']) for v in out.values())} linked issues")
    return out


def load_pr_commits(pr_ids: set[int], source: str | None = None, log=print) -> dict[int, list[str]]:
    """``{pr_id: [sha, ...]}`` in the order GitHub lists a PR's commits (oldest first)."""
    out: dict[int, list[str]] = {}
    if not pr_ids:
        return out
    for _, _, tbl in iter_row_groups("pr_commits", ["pr_id", "sha"], source):
        df = tbl.to_pandas()
        df = df[df["pr_id"].isin(pr_ids)]
        for pid, sha in zip(df["pr_id"], df["sha"]):
            out.setdefault(int(pid), []).append(sha)
    log(f"pr_commits: commit lists for {len(out)} of {len(pr_ids)} PRs")
    return out
