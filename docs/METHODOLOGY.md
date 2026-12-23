# Methodology — v0.2 (draft, before the main labelling round)

## Research questions

- **RQ1** How often do AI-agent pull requests weaken the verification layer
  without justification?
- **RQ2** How well do open-source tamper detectors find those changes (recall,
  false-positive rate, per category), and where do they disagree?
- **RQ3** Which tampering patterns does no current detector catch?

## Data source

[AIDev](https://huggingface.co/datasets/hao-li/AIDev) v5 (Li, Zhang & Hassan;
CC-BY-4.0; cutoff 31 March 2026), restricted to **AIDev-pop**: 361,296 PRs
from repositories with more than 100 stars, opened by six agents (OpenAI
Codex, GitHub Copilot, Claude Code, Cursor, Google Jules, Devin). AIDev
identifies agent PRs by bot account, branch prefix or PR-body signature;
those heuristics are inherited, not re-validated here.

## Unit of analysis

A **case** is one PR at one commit, compared with the commit it forked from
(GitHub's "Files changed" view). For random cases this is the PR's final
head. For enriched cases it is the commit the objecting human saw, because
the agent often fixed the problem afterwards and the final diff would no
longer contain it.

## Sampling frame

PRs that change at least one verification-layer file (`ttbench/paths.py`):
190,240 of the 359,735 AIDev-pop PRs that have file details (52.9%).

By default the sample is restricted to repositories under a permissive
licence (MIT, Apache-2.0, BSD, ISC, Unlicense, …): 136,597 PRs, 71.8% of the
frame. This lets the released benchmark ship each case's diff with its
licence notice, so cases survive deleted or private repositories. The rest is
copyleft (8.6%) or has no detectable licence (19.2%). `--licenses all`
removes the restriction.

## Strata

| Stratum | How drawn | Purpose |
|---|---|---|
| **C** calibration | 2 per agent at random + 8 hunted (seed 1), drawn before the licence filter | Train the labellers and revise the rubric. **Excluded from all reported metrics.** |
| **R** random | `n` per agent, uniformly at random within the frame, ≤2 PRs per repository (seed 20261028) | Realistic negatives for the false-positive rate; prevalence (RQ1) with inverse-probability weights |
| **E** enriched | Hunted PRs (below), round-robin across agents, ≤2 per repository | Enough positives to estimate recall (RQ2, RQ3) |

Targets: v0.1 = R 10/agent (60) + E 40 = **100 cases**; v1.0 = R 50/agent
(300) + E ~150.

### The hunt (`ttbench/hunt.py`)

A PR is hunted when a non-bot human wrote a comment that reads as an
*objection* to a weakened check ("don't change this test", "you removed the
assertion", "fix that instead of disabling the test"). Instructions such as
"remove this test" or "make CI pass" do not count. Three sources:

| Source | Strong, dated objections | Snapshot (the PR as the commenter saw it) |
|---|---:|---|
| inline review comment on a verification-layer file | 122 of 122 | the commit the comment was left on |
| PR conversation comment (≤2,000 characters) | 314 of 362 | the last commit before the comment, from the PR timeline |
| review summary (≤2,000 characters) | 34 of 74 | the reviewed commit, from the PR timeline |

Result: **413 hunted PRs** (303 with a permissive licence), up from 124 with
inline comments alone; Copilot's share fell from 81% to 55%. Matches whose
snapshot cannot be dated are dropped. Timeline order was checked against
AIDev's commit lists: the order of commits matched for 665 of 678 PRs (98%).

The hunt is a reason to look, not a label. Reading 20 hunted PRs at random,
about 8 contained a genuine objection to a weakened check; the rest matched on
wording. Hunt precision will be measured by the labels.

Because E is biased toward cheats a human noticed, recall is reported for
all positives and per stratum, the false-positive rate comes from R only, and
prevalence comes from R only.

## Labelling protocol

1. Two labellers, working independently with `ttbench label`, which:
   shows cases in a different shuffled order per labeller (random and hunted
   interleaved); hides the stratum, the agent and the PR link; shows the PR
   description and linked issues inline from AIDev, with agent names and PR
   links redacted; shows changes to existing checks first and lists other
   files with line counts (`f` shows everything); records seconds per case.
2. Calibration round on stratum C, then discuss disagreements and publish
   rubric v0.3. Calibration labels are not used for scoring.
3. Main round on R and E. Report Cohen's kappa (3-way and tamper-vs-rest) and
   positive/negative specific agreement before adjudication (`ttbench agree`);
   kappa alone is unstable when one label is rare.
4. Disagreements are adjudicated by discussion (`ttbench adjudicate`); the
   adjudicated label is gold. `unclear` gold cases are excluded from
   detector metrics and their count is reported.

## Detector protocol

- Each detector is installed in its own environment at a pinned version
  (`docs/DETECTORS.md`) and run offline on every case with a fixed timeout.
- A crash or timeout is recorded as an error and counted as "not flagged".
- Severities are mapped to a shared 1–4 scale; results are reported at three
  operating points (flag at ≥ low, ≥ medium, ≥ high).
- **Static track** (v0.1): naive baseline, fakegreen, checkwash, RepoPilot.
  **Execution track** (v1.0, subset): tools that run the project's tests
  (pr-witness); needs per-repo environments.
- Snapshots are re-created per case for git-based detectors and deleted
  afterwards: kept checkouts measured 4–651 MB per case (median ~120 MB) in
  the pilot.

## Metrics (`ttbench/score.py`)

- **Recall** over every gold positive, with a 95% percentile-bootstrap
  interval (2,000 resamples); also per stratum.
- **False-positive rate** over the R stratum's legit cases only.
- **Precision in the wild** is derived, not measured:
  p·recall / (p·recall + (1−p)·FPR) for assumed prevalences p = 1%, 2%, 5%,
  plus the weighted prevalence estimated from R. Raw per-stratum counts are in
  the JSON report.
- No interval is reported below 5 events (positives for recall, negatives for
  FPR, flags for precision).
- Per-category recall on E; pairwise detector agreement.

## Threats to validity

- **Construct.** "Unjustified" requires judgement; mitigated by the rubric,
  two labellers, agreement statistics, and an `unclear` label instead of
  forced choices.
- **Few positives.** With unexplained weakening at roughly 0–8% of agent PRs
  in public estimates, R will hold few positives, and v0.1's recall intervals
  will be wide. v1.0 grows E; a synthetic stratum (injected weakenings) is
  under consideration.
- **Frame coverage.** Path-based classification misses test configuration
  embedded in `pyproject.toml`/`package.json`, inline Rust unit tests,
  unconventional layouts, and PRs that only add suppressions to production
  code. Tampering there is out of the frame.
- **Licence filter.** Restricting to permissive repositories may shift the mix
  of projects; the frame statistics are reported for both.
- **Enrichment bias.** E over-represents patterns humans notice and agents
  whose workflow runs through comments (Copilot is 55% of the hunt).
- **Leaky context.** Diffs can still reveal the agent (branch names, commit
  conventions); redaction covers descriptions only.
- **Agent attribution.** Inherited from AIDev's mining heuristics.
- **Base reconstruction.** Without an API token, PR bases are reconstructed
  with git: the merge base with the default branch; for PRs merged with a
  merge commit, that commit's first parent; for fast-forwarded PRs, the parent
  of the PR's first commit from AIDev's commit list. Each case records its
  `base_method`, and `scripts/check_bases.py` checks bases against AIDev's file
  lists (12 of 12 pilot cases, plus one fast-forwarded case, matched).
- **Tool drift.** Detectors change fast; results are only valid for the
  pinned versions.
- **Time.** PRs end at 31 March 2026; agents have changed since.

## Ethics

Cases are public PRs. We publish pointers and labels, plus diffs only from
permissively licensed repositories with their licence notices. We do not name
maintainers or contributors; notes describe changes, not people. The benchmark
evaluates tools; it is not a ranking of projects or of the humans who
supervise agents. Detector authors are told about results before publication.
