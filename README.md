# TestTamperBench

**A reproducible benchmark framework for evaluating detectors of test tampering in AI-agent pull requests.**

The project investigates a specific software-quality failure mode: an automated coding agent can make a check pass by weakening or bypassing the check instead of correcting the underlying defect. TestTamperBench builds a pipeline for discovering candidate pull requests, preparing reviewable diffs, collecting independent labels and running detectors under a shared protocol.


> **Research status:** the repository describes an early, in-progress benchmark. The calibration cases are unlabelled, and there are no benchmark accuracy claims in this release. Do not interpret the pilot detector counts as precision, recall or evidence of general detector quality.

## Pipeline

```text
frame → hunt → sample → fetch → label (independently) → agree → adjudicate → detect → score
```

| Stage | Purpose |
|---|---|
| `frame` | Build a frame of agent pull requests that touch tests, snapshots, verification configuration or CI |
| `hunt` | Find candidate cases with review discussion about weakened verification |
| `sample` | Draw reproducible random and enriched samples |
| `fetch` | Retrieve PR metadata and the relevant diff/base snapshot |
| `label` | Present cases for independent, blind human review using the documented rubric |
| `agree` / `adjudicate` | Measure inter-rater agreement and resolve label disagreements |
| `detect` | Run detector adapters against isolated case checkouts |
| `score` | Report recall, false-positive rates and prevalence-sensitive precision estimates with uncertainty |

## Quick start

Requires Python 3.10 or newer and Git.

```bash
git clone https://github.com/tanishqtule/test-tamper-bench.git
cd test-tamper-bench
python -m pip install -e ".[dev]"
pytest
```

Run the pipeline stages with the CLI:

```bash
ttbench --help
ttbench frame
ttbench hunt
ttbench sample --exclude data/calibration/sample.jsonl
ttbench fetch
ttbench label --labeler reviewer-a
```

For detector installation and adapter requirements, see [`docs/DETECTORS.md`](docs/DETECTORS.md). Exact command options are available through each command's `--help` output.

## Research methodology

The benchmark separates candidate discovery from sampling, labelling and evaluation. Labellers receive shuffled cases without the sampling stratum, agent identity or PR link. Gold labels are formed through agreement and adjudication. Detector versions are pinned and executed one case checkout at a time. Evaluation reports uncertainty and makes prevalence assumptions explicit rather than presenting a single accuracy number detached from the sample design.

## Data and reproducibility

- `data/frame/` contains compact frame statistics.
- `data/calibration/` contains pilot calibration records.
- `docs/METHODOLOGY.md` explains the sampling and evaluation protocol.
- `docs/RUBRIC.md` defines the labelling criteria.
- `docs/RELATED_WORK.md` documents the research context.
- `CITATION.cff` provides citation metadata.

The current calibration data is not a labelled evaluation set. The absence of accuracy numbers is intentional; they should only be reported once the labelling protocol and sufficient labelled sample are complete.

## Tests

```bash
pytest
```

Tests cover path handling, diff parsing, fetching, sample generation, labels, detector adapters and scoring. The CI workflow runs the project's automated checks.

## Ethical and methodological limits

A detector flag is not proof of intent or misconduct. Legitimate refactoring can change tests and CI configuration, while subtle tampering may escape heuristic detectors. Results depend on the sampling frame, label quality, detector versions and prevalence assumptions. Use the benchmark to compare methods under a documented protocol, not to accuse individual developers or rank coding agents without adequate evidence.

The project analyses public repository metadata and diffs. Respect upstream repository licences and the data-use conditions described in the documentation. Do not publish private, sensitive or non-consensual data.

## Licence and citation

The code is MIT licensed. Data and labels have separate terms described in the repository documentation; do not assume the code licence automatically covers every dataset artifact. See [`LICENSE`](LICENSE) and [`CITATION.cff`](CITATION.cff).
