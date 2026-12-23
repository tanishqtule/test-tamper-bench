# Plan

All dates and times are IST (UTC+05:30).

## Target venues

| Venue | Deadline | Format | Fit |
|---|---|---|---|
| **AAAI-27 Workshop on Agentic Software Engineering** (Montréal, 22 or 23 Feb 2027) | **Fri 20 Nov 2026** — the site gives no time zone; plan for 23:59 IST and confirm on the CFP | The AIDev dataset card lists long (8 p), short (4 p) and position (4 p) papers, non-archival; confirm on the CFP | Primary. The AIDev maintainers invite empirical studies that use AIDev. |
| **AGENT 2027** workshop at ICSE 2027 (Dublin) | 13 Nov 2026 AoE = **Sat 14 Nov, 17:29 IST** | Short papers up to 5 pages including references; benchmark papers are a listed type; notification 11 Dec | Stretch. Only if v0.1 results exist by Wed 11 Nov. |

A workshop acceptance is not guaranteed. The repo, data and write-up are
worth publishing either way.

## v0.1 — 100 labelled cases, short paper

| When | What | Done when |
|---|---|---|
| Wed 28 Oct | Repo, frame over 361,296 PRs, hunt, calibration set, pilot detector run | ✅ |
| Sat 31 Oct | Review fixes: blind labelling with inline descriptions, three-source hunt (413 PRs), RepoPilot adapter, disk-safe snapshots, recall/FPR metrics, CI | ✅ |
| Tue 3 Nov | Push to GitHub (CI must pass). Reproduce `ttbench frame` and `ttbench hunt`. Confirm the second labeller. Tag `v0.1-prereg` to fix the protocol before any labels exist. | `frame_stats.json` and `hunt_stats.json` match the committed copies |
| Wed 4 – Thu 5 Nov | Calibration: both label the 20 cases in `data/calibration/`, meet, write rubric v0.3 | agreement on calibration recorded; v0.3 committed |
| Fri 6 Nov | Draw v0.1 (`ttbench sample --exclude data/calibration/sample.jsonl`), fetch, run `scripts/check_bases.py` | 100 cases with `pr.diff`; every R case with containment 1.0 |
| Sat 7 – Thu 12 Nov | Independent labelling, about 17 cases a day each (~70 min) | 100 labels per person |
| Mon 9 Nov | Checkpoint: fewer than 40 labelled each → cut v0.1 to 80 cases | — |
| Fri 13 Nov | `agree`, `adjudicate`, `detect`, `score` | `labels/gold.jsonl`, `results/report.json` |
| Sat 14 – Wed 18 Nov | Write the 4-page paper: problem, method, agreement, recall and false-positive rate with intervals, misses by category | full draft |
| Thu 19 Nov | Mentor review and fixes | — |
| Fri 20 Nov | Submit | confirmation email |

## v1.0 — public benchmark and launch (21 Nov – 20 Dec)

- Scale to 300 random + ~150 enriched cases.
- Synthetic stratum: inject known weakenings into legit cases for controlled recall (could move into v0.1 if labelling slips).
- Ship diffs for permissively licensed cases, with licence notices.
- Execution track on a Python subset (pr-witness).
- Optional LLM-judge baseline (a local model keeps it free).
- Leaderboard page; invite detector authors to submit adapters.
- Launch: Show HN, r/programming, dev.to write-up, and a note to each detector's author.

## Risks

| Risk | Mitigation |
|---|---|
| Second labeller drops out | Recruit before 3 Nov. Fallback: a mentor double-labels a 30% subset for agreement. |
| Labelling slower than 4 min/case | Checkpoint on 9 Nov; cut to 80 cases rather than rush. |
| Few positives | Public estimates put unexplained weakening at ~0–8% of agent PRs, so R may hold almost none. E carries recall; report wide intervals as they are; add the synthetic stratum. |
| A detector changes mid-study | Versions are pinned and recorded with every verdict. |
| Base reconstruction errors | `check_bases.py` spot-check; set `GITHUB_TOKEN` for exact bases. |
