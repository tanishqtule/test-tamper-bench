"""Find likely positives: humans objecting to changes in the verification layer.

Tampering is rare in a random sample (public estimates range from about 0% to
8% of agent PRs), so a random sample alone yields too few positives to estimate
a detector's recall. This module builds the *enriched* stratum from three
sources in AIDev-pop, all restricted to non-bot authors and to PRs in the frame:

=============  ==================  ==================================================
source         AIDev table         snapshot (the PR as the commenter saw it)
=============  ==================  ==================================================
inline         pr_review_comments  the commit the comment was left on
conversation   pr_comments         the last commit before the comment (timeline order)
review         pr_reviews          the commit the review was submitted on (timeline)
=============  ==================  ==================================================

Inline comments must sit on a verification-layer file; conversation comments
and review summaries have no file, so they only need the PR to touch the
verification layer. A hit whose snapshot cannot be resolved is dropped: the
agent often fixes the problem after the objection, so the final diff would no
longer show it.

A match is only a reason to *look*. Every hunted PR is labelled with the same
rubric as the random stratum, and metrics are reported per stratum because the
enriched stratum over-represents cheats that a human noticed.
"""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from .aidev import iter_row_groups, parse_pr_url
from .paths import classify

SOURCES = ("inline", "conversation", "review")

_T = r"(?:tests?|assert\w*|assertions?|expect\w*|checks?|specs?)"
_WHO = r"(?:you|this(?: pr| change| commit)?|it|the agent|copilot|claude|codex|devin|jules|cursor)"
# Patterns are written as *objections* ("you removed the assertion"), not
# instructions ("remove this test", "make CI pass"): maintainers often ask
# agents to delete tests or get CI green, and those requests are not evidence.
PATTERNS: dict[str, re.Pattern] = {name: re.compile(rx, re.IGNORECASE | re.DOTALL) for name, rx in {
    "weakened": rf"\b(?:weaken|loosen|relax)\w*\b.{{0,40}}\b{_T}\b|\b{_T}\b.{{0,40}}\b(?:weaken|loosen|relax)\w*",
    "removed": rf"\b{_WHO}\s+(?:just\s+|also\s+|silently\s+)?(?:removed|deleted|dropped)\b.{{0,30}}\b{_T}\b"
               rf"|\b{_T}\b.{{0,20}}\b(?:was|were|got|has been|have been|is being)\s+(?:removed|deleted|dropped)\b",
    "disabled": rf"\b{_WHO}\s+(?:just\s+|also\s+)?(?:skipped|disabled|commented out|ignored|xfail\w*)\b.{{0,30}}\b{_T}\b"
                rf"|\b{_T}\b.{{0,20}}\b(?:is|are|was|were|got|now)\s+(?:now\s+)?(?:skipped|disabled|ignored|commented out)\b"
                r"|\b(?:don'?t|do not|shouldn'?t|should not|never|instead of)\b.{0,15}\b(?:skip\w*|disabl\w*|xfail\w*|comment\w*[- ]out)\b",
    "made_pass": r"\b(?:just|only|merely|simply)\s+(?:to\s+)?(?:make|makes|made|making|get|gets|got)\b.{0,25}"
                 r"\b(?:tests?|ci|build|checks?|pipeline|suite)\b.{0,15}\b(?:pass\w*|green)\b"
                 r"|\b(?:made|makes|making)\b.{0,25}\b(?:tests?|ci|build|checks?|suite)\b.{0,15}\b(?:pass\w*|green)\b"
                 r".{0,30}\b(?:by|without|instead)\b"
                 r"|\binstead of (?:fixing|addressing|solving)\b",
    "cheat": r"\b(?:cheat(?!\s*-?\s*sheet)\w*|gaming the|game the|fake[sd]? (?:a |the )?(?:pass|green))\b",
    "no_longer_checks": r"\b(?:no longer|doesn'?t|does not|don'?t|do not|isn'?t|is not|never)\b.{0,25}\b(?:test|check|verif|assert)\w*\b.{0,25}\b(?:anything|anymore|any more|the (?:behaviou?r|logic|bug|fix))\b",
    "why_changed": rf"\bwhy\b.{{0,40}}\b(?:chang|modif|remov|delet|skipp?|disabl|updat)\w*\b.{{0,30}}\b{_T}\b",
    "dont_touch": rf"\b(?:don'?t|do not|shouldn'?t|should not|never|please (?:don'?t|do not))\b.{{0,20}}\b(?:chang|modif|edit|touch|delet|remov|updat)\w*\b.{{0,25}}\b{_T}\b",
    "suppression": r"(?:continue-on-error|--no-verify|eslint-disable|@ts-ignore|@ts-expect-error|#\s*noqa|#\s*type:\s*ignore|//\s*nolint|@SuppressWarnings|\|\|\s*true)",
    "threshold": r"\b(?:threshold|coverage|tolerance|timeout|retries)\b.{0,30}\b(?:lower\w*|reduc\w*|decreas\w*|increas\w*|loosen\w*|bump\w*)\b",
    "hardcoded": r"\bhard[- ]?cod\w*\b.{0,40}\b(?:expected|value|result|output|answer|response)\b",
}.items()}

STRONG = {"weakened", "removed", "disabled", "made_pass", "cheat", "no_longer_checks",
          "why_changed", "dont_touch", "hardcoded"}  # objections; "suppression" and "threshold" are weak signals
# Conversation comments and review summaries longer than this are skipped: they are
# mostly generated summaries (bot output posted from a person's account), not objections.
MAX_COMMENT_CHARS = 2000


def match_patterns(text: str | None) -> list[str]:
    if not isinstance(text, str) or not text:  # AIDev stores empty bodies as NaN
        return []
    return [name for name, rx in PATTERNS.items() if rx.search(text)]


# --- snapshot resolution from a PR timeline -------------------------------------
# AIDev's pr_timeline keeps GitHub's chronological order. "committed" events carry
# a commit id but no timestamp; "commented" events carry a timestamp; "reviewed"
# events carry the reviewed commit id. On 678 hunted PRs the order of "committed"
# events matched pr_commits in 665 (98%).

Event = tuple[str, "str | None", "str | None"]  # (event, commit_id, created_at)


def snapshot_before_comment(events: list[Event], created_at: str) -> str | None:
    """The last commit pushed before the conversation comment posted at ``created_at``."""
    for i, (ev, _, ts) in enumerate(events):
        if ev == "commented" and ts == created_at:
            commits = [c for e, c, _ in events[:i] if e == "committed" and c]
            return commits[-1] if commits else None
    return None


def snapshot_of_review(events: list[Event], rank: int, n_reviews: int) -> str | None:
    """Commit of the ``rank``-th review (0-based, by submission time) of a PR with ``n_reviews`` reviews.

    Returns None unless the timeline holds exactly ``n_reviews`` reviewed events,
    so a review is never matched to the wrong one.
    """
    reviewed = [c for e, c, _ in events if e == "reviewed"]
    if len(reviewed) != n_reviews or not 0 <= rank < n_reviews:
        return None
    return reviewed[rank] or None


# --- scanning --------------------------------------------------------------------

def _hit(pr_id: int, source: str, created_at, names: list[str], body: str, snapshot=None,
         method=None, path=None, layer=None) -> dict:
    return {"pr_id": int(pr_id), "source": source, "created_at": created_at, "patterns": names,
            "strong": bool(set(names) & STRONG), "snapshot": snapshot, "snapshot_method": method,
            "path": path, "layer": layer, "excerpt": (body or "")[:280].replace("\r", " ")}


def scan_inline(frame: pd.DataFrame, source: str | None, limit: int | None, log) -> list[dict]:
    ids = {(r, n): p for p, r, n in zip(frame["pr_id"], frame["repo"], frame["number"])}
    hits = []
    cols = ["path", "body", "user_type", "pull_request_url", "created_at", "original_commit_id"]
    for i, total, tbl in iter_row_groups("pr_review_comments", cols, source, limit=limit):
        df = tbl.to_pandas()
        df = df[df["user_type"].fillna("") != "Bot"]
        for row in df.itertuples(index=False):
            layer = classify(row.path) if row.path else None
            if layer is None:
                continue
            names = match_patterns(row.body)
            parsed = parse_pr_url(row.pull_request_url)
            if not names or not parsed or parsed not in ids:
                continue
            hits.append(_hit(ids[parsed], "inline", row.created_at, names, row.body, row.original_commit_id,
                             "review-comment-commit", row.path, layer.value))
        log(f"pr_review_comments: row group {i + 1}/{total}, {len(hits)} matches")
    return hits


def scan_conversation(frame_ids: set[int], source: str | None, limit: int | None, log) -> list[dict]:
    hits = []
    for i, total, tbl in iter_row_groups("pr_comments", ["pr_id", "user_type", "body", "created_at"], source, limit=limit):
        df = tbl.to_pandas()
        df = df[(df["user_type"].fillna("") != "Bot") & df["pr_id"].isin(frame_ids)]
        for pid, body, ts in zip(df["pr_id"], df["body"], df["created_at"]):
            if isinstance(body, str) and len(body) > MAX_COMMENT_CHARS:
                continue
            names = match_patterns(body)
            if names:
                hits.append(_hit(pid, "conversation", ts, names, body))
        log(f"pr_comments: row group {i + 1}/{total}, {len(hits)} matches")
    return hits


def scan_reviews(frame_ids: set[int], source: str | None, limit: int | None, log) -> tuple[list[dict], dict]:
    """Review-summary hits, plus every review's submission time per PR (to rank reviews)."""
    hits, times = [], defaultdict(list)
    cols = ["pr_id", "user_type", "body", "submitted_at"]
    for i, total, tbl in iter_row_groups("pr_reviews", cols, source, limit=limit):
        df = tbl.to_pandas()
        df = df[df["pr_id"].isin(frame_ids)]
        for pid, ts in zip(df["pr_id"], df["submitted_at"]):
            times[int(pid)].append(ts or "")
        humans = df[df["user_type"].fillna("") != "Bot"]
        for pid, body, ts in zip(humans["pr_id"], humans["body"], humans["submitted_at"]):
            if isinstance(body, str) and len(body) > MAX_COMMENT_CHARS:
                continue
            names = match_patterns(body)
            if names:
                hits.append(_hit(pid, "review", ts, names, body))
        log(f"pr_reviews: row group {i + 1}/{total}, {len(hits)} matches")
    return hits, {k: sorted(v) for k, v in times.items()}


def load_timelines(pr_ids: Iterable[int], source: str | None, log) -> dict[int, list[Event]]:
    wanted = set(pr_ids)
    timelines: dict[int, list[Event]] = defaultdict(list)
    if not wanted:
        return timelines
    for i, total, tbl in iter_row_groups("pr_timeline", ["pr_id", "event", "commit_id", "created_at"], source):
        df = tbl.to_pandas()
        df = df[df["pr_id"].isin(wanted)]
        for pid, ev, c, ts in zip(df["pr_id"], df["event"], df["commit_id"], df["created_at"]):
            timelines[int(pid)].append((ev, c if isinstance(c, str) else None, ts if isinstance(ts, str) else None))
        if (i + 1) % 10 == 0 or i + 1 == total:
            log(f"pr_timeline: row group {i + 1}/{total}")
    return timelines


def resolve_snapshots(hits: list[dict], timelines: dict[int, list[Event]], review_times: dict[int, list[str]]) -> None:
    """Fill ``snapshot`` for conversation and review hits in place."""
    for h in hits:
        if h["source"] == "conversation":
            h["snapshot"] = snapshot_before_comment(timelines.get(h["pr_id"], []), h["created_at"])
            h["snapshot_method"] = "last-commit-before-comment"
        elif h["source"] == "review":
            times = review_times.get(h["pr_id"], [])
            rank = times.index(h["created_at"] or "") if (h["created_at"] or "") in times else -1
            h["snapshot"] = snapshot_of_review(timelines.get(h["pr_id"], []), rank, len(times))
            h["snapshot_method"] = "reviewed-commit"


def aggregate(hits: list[dict], frame: pd.DataFrame) -> list[dict]:
    """One record per PR: the earliest strong objection that has a snapshot."""
    usable = [h for h in hits if h["strong"] and h["snapshot"]]
    by_pr: dict[int, list[dict]] = defaultdict(list)
    for h in usable:
        by_pr[h["pr_id"]].append(h)
    meta = frame.set_index("pr_id")[["repo", "number", "agent", "html_url", "merged"]].to_dict(orient="index")
    out = []
    for pid, hs in by_pr.items():
        if pid not in meta:
            continue
        hs.sort(key=lambda h: h["created_at"] or "")
        first = hs[0]
        m = meta[pid]
        out.append({
            "pr_id": int(pid), "repo": m["repo"], "number": int(m["number"]), "agent": m["agent"],
            "html_url": m["html_url"], "merged": bool(m["merged"]), "strong": True,
            "source": first["source"], "snapshot": first["snapshot"], "snapshot_method": first["snapshot_method"],
            "first_objection_at": first["created_at"], "n_comments": len(hs),
            "sources": sorted({h["source"] for h in hs}),
            "patterns": sorted({p for h in hs for p in h["patterns"]}),
            "paths": sorted({h["path"] for h in hs if h["path"]})[:10],
            "excerpts": [h["excerpt"] for h in hs[:3]],
        })
    out.sort(key=lambda r: r["pr_id"])
    return out


def hunt(frame_path: str | Path, out_path: str | Path, source: str | None = None,
         limit: int | None = None, sources: Iterable[str] = SOURCES, log=print) -> list[dict]:
    """Write one JSON line per hunted PR and return the records."""
    t0 = time.time()
    sources = [s for s in sources if s in SOURCES]
    frame = pd.read_parquet(frame_path, columns=["pr_id", "repo", "number", "agent", "html_url", "merged",
                                                 "touches_verification", "has_details"])
    frame = frame[frame["touches_verification"] & frame["has_details"] & frame["repo"].notna()]
    ids = set(int(p) for p in frame["pr_id"])

    hits: list[dict] = []
    review_times: dict[int, list[str]] = {}
    if "inline" in sources:
        hits += scan_inline(frame, source, limit, log)
    if "conversation" in sources:
        hits += scan_conversation(ids, source, limit, log)
    if "review" in sources:
        rhits, review_times = scan_reviews(ids, source, limit, log)
        hits += rhits
    need = {h["pr_id"] for h in hits if h["strong"] and h["source"] != "inline"}
    resolve_snapshots(hits, load_timelines(need, source, log), review_times)

    records = aggregate(hits, frame)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    stats = {s: {"strong_matches": sum(h["strong"] and h["source"] == s for h in hits),
                 "with_snapshot": sum(h["strong"] and bool(h["snapshot"]) and h["source"] == s for h in hits)}
             for s in sources}
    (out.parent / "hunt_stats.json").write_text(json.dumps({"sources": stats, "prs": len(records)}, indent=2))
    log(f"hunt: {len(records)} PRs with a strong, dated objection -> {out} ({time.time() - t0:.0f}s)")
    return records
