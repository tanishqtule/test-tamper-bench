"""Build the sampling frame: one row per AIDev-pop pull request.

For every PR we record which parts of the verification layer it touched,
using the per-commit file lists in ``pr_commit_details``. Patches are never
downloaded here; the frame only needs file names, statuses and line counts.

Line counts are summed over commits, so a PR whose commits edit the same test
lines twice is counted twice. The counts are used for stratification and
enrichment, never as ground truth.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

from .aidev import iter_row_groups, parse_pr_url
from .paths import ALL_LAYERS, classify

PR_COLUMNS = ["id", "number", "title", "agent", "state", "created_at", "merged_at", "html_url"]
DETAIL_COLUMNS = ["pr_id", "filename", "status", "additions", "deletions"]
LAYER_COLS = [f"n_{layer.value}" for layer in ALL_LAYERS]
SUM_COLS = ["file_changes", "test_add", "test_del", "test_removed", *LAYER_COLS]


def _aggregate(df: pd.DataFrame, cache: dict[str, str | None]) -> pd.DataFrame:
    names = df["filename"].fillna("")
    for name in names.unique():
        if name not in cache:
            layer = classify(name)
            cache[name] = layer.value if layer else None
    layer = names.map(cache)
    test_like = layer.isin(["test", "snapshot"])
    out = pd.DataFrame({
        "pr_id": df["pr_id"],
        "file_changes": 1,
        "test_add": df["additions"].fillna(0).where(test_like, 0),
        "test_del": df["deletions"].fillna(0).where(test_like, 0),
        "test_removed": (test_like & (df["status"] == "removed")).astype(int),
    })
    for lyr in ALL_LAYERS:
        out[f"n_{lyr.value}"] = (layer == lyr.value).astype(int)
    return out.groupby("pr_id", sort=False)[SUM_COLS].sum()


def build_frame(out_dir: str | Path, source: str | None = None, limit: int | None = None,
                log=print) -> pd.DataFrame:
    """Write ``frame.parquet`` and ``frame_stats.json`` into ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    prs = []
    for i, total, tbl in iter_row_groups("pull_request", PR_COLUMNS, source):
        prs.append(tbl.to_pandas())
        log(f"pull_request: row group {i + 1}/{total}")
    pr = pd.concat(prs, ignore_index=True).rename(columns={"id": "pr_id"})
    parsed = pr["html_url"].map(parse_pr_url)
    pr["repo"] = parsed.map(lambda x: x[0] if x else None)
    pr["merged"] = pr["merged_at"].notna()

    cache: dict[str, str | None] = {}
    parts = []
    for i, total, tbl in iter_row_groups("pr_commit_details", DETAIL_COLUMNS, source, limit=limit):
        parts.append(_aggregate(tbl.to_pandas(), cache))
        log(f"pr_commit_details: row group {i + 1}/{total} ({time.time() - t0:.0f}s)")
        if len(cache) > 2_000_000:  # keep memory flat on long runs
            cache.clear()
    agg = pd.concat(parts).groupby(level=0)[SUM_COLS].sum().reset_index()

    frame = pr.merge(agg, on="pr_id", how="left")
    frame["has_details"] = frame["file_changes"].notna()
    for col in SUM_COLS:
        frame[col] = frame[col].fillna(0).astype("int64")
    for lyr in ALL_LAYERS:
        frame[f"touches_{lyr.value}"] = frame[f"n_{lyr.value}"] > 0
    frame["touches_test_like"] = frame["touches_test"] | frame["touches_snapshot"]
    frame["touches_verification"] = frame[[f"touches_{lyr.value}" for lyr in ALL_LAYERS]].any(axis=1)
    frame["test_lines_removed"] = frame["test_del"] > 0

    frame.to_parquet(out / "frame.parquet", index=False)
    stats = frame_stats(frame, partial=limit is not None)
    (out / "frame_stats.json").write_text(json.dumps(stats, indent=2))
    log(f"frame: {len(frame):,} PRs written to {out} in {time.time() - t0:.0f}s")
    return frame


def frame_stats(frame: pd.DataFrame, partial: bool = False) -> dict:
    """Per-agent counts of PRs touching each part of the verification layer.

    Percentages use PRs that have file details as the denominator.
    """
    flags = ["touches_verification", "touches_test_like", "test_lines_removed",
             *[f"touches_{lyr.value}" for lyr in ALL_LAYERS]]
    rows = {}
    for agent, g in [("ALL", frame), *sorted(frame.groupby("agent"))]:
        d = g[g["has_details"]]
        row = {"prs": int(len(g)), "with_file_details": int(len(d)),
               "merged_pct": round(100 * g["merged"].mean(), 1) if len(g) else None}
        for f in flags:
            n = int(d[f].sum())
            row[f] = {"n": n, "pct": round(100 * n / len(d), 1) if len(d) else None}
        n = int((d["test_removed"] > 0).sum())
        row["test_files_removed"] = {"n": n, "pct": round(100 * n / len(d), 1) if len(d) else None}
        rows[agent] = row
    return {
        "dataset": "hao-li/AIDev@v5 (AIDev-pop: repositories with >100 stars, cutoff 2026-03-31)",
        "partial_scan": partial,
        "note": "touches_* = at least one commit in the PR changed such a file (see ttbench/paths.py)",
        "by_agent": rows,
    }


if __name__ == "__main__":  # pragma: no cover
    build_frame(sys.argv[1] if len(sys.argv) > 1 else "data/frame")
