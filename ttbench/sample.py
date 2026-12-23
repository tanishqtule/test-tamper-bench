"""Draw the benchmark sample from the frame.

Two strata (see docs/METHODOLOGY.md):

* R (random): PRs that touch the verification layer, sampled uniformly at
  random within each agent, ``n_per_agent`` per agent. Gives realistic
  negatives and an estimate of how common tampering is.
* E (enriched): PRs found by ``hunt`` (a reviewer objected to a change in the
  verification layer). Gives enough positives to estimate recall.

At most ``max_per_repo`` PRs come from any one repository per stratum, so a
single busy project cannot dominate. Everything is seeded and reproducible.

By default only repositories under a permissive licence are sampled
(``PERMISSIVE``; about 72% of the frame's PRs), so a released benchmark can ship
each case's diff with its licence notice instead of only pointers that break
when a repository is deleted. Pass ``--licenses all`` to sample everything.
"""
from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

import pandas as pd

DEFAULT_SEED = 20261028
# SPDX ids as AIDev's repository table reports them
PERMISSIVE = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "Unlicense", "Zlib",
              "BSL-1.0", "CC0-1.0", "MIT-0"}


def repo_licenses(source: str | None = None) -> dict[str, str]:
    """``{"owner/name": spdx_id}`` from AIDev's repository table."""
    from .aidev import iter_row_groups

    out: dict[str, str] = {}
    for _, _, tbl in iter_row_groups("repository", ["full_name", "license"], source):
        df = tbl.to_pandas()
        out.update({n: (lic or "NONE") for n, lic in zip(df["full_name"], df["license"]) if isinstance(n, str)})
    return out


def _pick(records: list[dict], n: int, rng: random.Random, max_per_repo: int, taken: set[int]) -> list[dict]:
    pool = sorted(records, key=lambda r: r["pr_id"])  # fixed order before shuffling
    rng.shuffle(pool)
    out: list[dict] = []
    per_repo: Counter = Counter()
    for r in pool:
        if len(out) >= n:
            break
        if r["pr_id"] in taken or per_repo[r["repo"]] >= max_per_repo:
            continue
        out.append(r)
        per_repo[r["repo"]] += 1
        taken.add(r["pr_id"])
    return out


def _pick_balanced(records: list[dict], n: int, rng: random.Random, max_per_repo: int,
                   taken: set[int]) -> list[dict]:
    """Round-robin across agents so the agent with the most review traffic cannot fill the stratum."""
    by_agent: dict[str, list[dict]] = {}
    for r in records:
        by_agent.setdefault(r["agent"], []).append(r)
    queues = {a: _pick(rs, len(rs), random.Random(rng.random()), max_per_repo, set(taken))
              for a, rs in sorted(by_agent.items())}
    out: list[dict] = []
    per_repo: Counter = Counter()
    while len(out) < n and any(queues.values()):
        for a in sorted(queues):
            while queues[a]:
                r = queues[a].pop(0)
                if r["pr_id"] in taken or per_repo[r["repo"]] >= max_per_repo:
                    continue
                out.append(r)
                taken.add(r["pr_id"])
                per_repo[r["repo"]] += 1
                break
            if len(out) >= n:
                break
    return out


def draw_sample(frame: pd.DataFrame, hunted: list[dict], n_per_agent: int, n_enriched: int,
                seed: int = DEFAULT_SEED, max_per_repo: int = 2, exclude: set[int] | None = None,
                licenses: dict[str, str] | None = None, allowed: set[str] | None = None) -> list[dict]:
    """``exclude``: PR ids that must not be drawn (e.g. the calibration set used to tune the rubric).
    ``licenses`` maps repositories to SPDX ids; with ``allowed``, only those licences are sampled.
    """
    rng = random.Random(seed)
    cols = ["pr_id", "agent", "repo", "number", "html_url", "title", "merged", "created_at"]
    lic = licenses or {}
    frame = frame.assign(license=[lic.get(r, "UNKNOWN") for r in frame["repo"]])
    cols.append("license")
    if allowed is not None:
        frame = frame[frame["license"].isin(allowed)]
    eligible = frame[frame["touches_verification"] & frame["has_details"] & frame["repo"].notna()]
    taken: set[int] = set(exclude or ())
    sample: list[dict] = []

    for agent in sorted(eligible["agent"].unique()):
        pool = eligible[eligible["agent"] == agent][cols].to_dict(orient="records")
        picked = _pick(pool, n_per_agent, rng, max_per_repo, taken)
        for r in picked:
            # inverse inclusion probability, for prevalence estimates (ignores the repo cap)
            r.update(stratum="R", frame_size=len(pool), weight=round(len(pool) / max(1, len(picked)), 3))
        sample.extend(picked)

    strong = {int(h["pr_id"]): h for h in hunted if h.get("strong", True)}
    pool = frame[frame["pr_id"].isin(strong)][cols].to_dict(orient="records")
    picked = _pick_balanced(pool, n_enriched, rng, max_per_repo, taken)
    for r in picked:
        h = strong[int(r["pr_id"])]
        r.update(stratum="E", frame_size=len(pool), weight=None, snapshot=h.get("snapshot"),
                 snapshot_method=h.get("snapshot_method"), hunt_source=h.get("source"),
                 hunt_patterns=h.get("patterns"))
    sample.extend(picked)

    for r in sample:
        r["case_id"] = str(r["pr_id"])
        r["merged"] = bool(r["merged"])
        r["pr_id"] = int(r["pr_id"])
        r["number"] = int(r["number"])
    return sample


def write_sample(sample: list[dict], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w") as f:
        for r in sample:
            f.write(json.dumps(r, default=str) + "\n")
