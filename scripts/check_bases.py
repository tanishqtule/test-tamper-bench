"""Spot-check base reconstruction against AIDev's per-commit file lists.

For random-stratum cases (final PR head), every file in ``pr.diff`` should be
one that AIDev saw a PR commit touch:

* containment = |diff files ∩ AIDev files| / |diff files|. Below 1.0 means the
  diff contains files no PR commit touched: the reconstructed base is too old
  and the diff includes other people's changes. **This is the red flag.**
* coverage = |diff files ∩ AIDev files| / |AIDev files|. Often below 1.0 for
  innocent reasons: files changed and changed back within the PR, or
  "merge main into the branch" commits that AIDev records file by file.

Enriched cases are skipped: their head is an earlier snapshot by design.
AIDev file lists are cached in <cases_dir>/aidev_files.json.

usage: python scripts/check_bases.py data/sample.jsonl data/cases
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ttbench.aidev import iter_row_groups  # noqa: E402
from ttbench.diffparse import parse_unified_diff  # noqa: E402


def aidev_files(pr_ids: set[int], cache: Path) -> dict[int, set[str]]:
    cached = {int(k): set(v) for k, v in json.loads(cache.read_text()).items()} if cache.exists() else {}
    missing = pr_ids - set(cached)
    if missing:
        found: dict[int, set[str]] = {pid: set() for pid in missing}
        for i, total, tbl in iter_row_groups("pr_commit_details", ["pr_id", "filename"]):
            df = tbl.to_pandas()
            df = df[df["pr_id"].isin(missing)]
            for pid, name in zip(df["pr_id"], df["filename"]):
                if isinstance(name, str):
                    found[int(pid)].add(name)
            print(f"\rscanning AIDev row group {i + 1}/{total}", end="", file=sys.stderr)
        print(file=sys.stderr)
        cached.update(found)
        cache.write_text(json.dumps({str(k): sorted(v) for k, v in cached.items()}))
    return cached


def main(sample_path: str, cases_dir: str) -> None:
    cases = Path(cases_dir)
    sample = [json.loads(ln) for ln in open(sample_path) if ln.strip()]
    wanted = {int(r["pr_id"]): r for r in sample
              if r.get("stratum") != "E" and (cases / r["case_id"] / "pr.diff").exists()}
    theirs_by = aidev_files(set(wanted), cases / "aidev_files.json")
    rows = []
    for pid, rec in wanted.items():
        files = parse_unified_diff((cases / rec["case_id"] / "pr.diff").read_text(errors="replace"))
        ours = {f.path for f in files}
        theirs = theirs_by.get(pid, set())
        both = ours & (theirs | {f.old_path for f in files if f.old_path in theirs})
        containment = len(both) / len(ours) if ours else 0.0
        coverage = len(both) / len(theirs) if theirs else 0.0
        method = json.loads((cases / rec["case_id"] / "meta.json").read_text())["base_method"]
        rows.append((containment, coverage, f"{rec['repo']}#{rec['number']}", len(ours), len(theirs), method))
    rows.sort()
    print("contain  cover   case                                              diff/AIDev files  base_method")
    for c, v, name, n1, n2, method in rows:
        print(f"{c:7.2f}  {v:5.2f}   {name:50s} {n1:>4}/{n2:<5}        {method}")
    ok = sum(c >= 0.999 for c, *_ in rows)
    print(f"\n{ok}/{len(rows)} cases: every diff file was touched by a PR commit (containment = 1.0)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
