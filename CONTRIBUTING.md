# Contributing

Thanks for helping. Four kinds of contribution are especially useful.

## Detector adapters

Detector authors are welcome to add their tool. Subclass
`ttbench.detectors.base.Detector`, register it in
`ttbench/detectors/__init__.py`, and add a test with a recorded output
fixture (see `tests/test_external.py`). Name the exact version you tested in
`docs/DETECTORS.md`. Every detector runs under the same protocol, and results
are published whatever they are; authors hear about them before publication.

## Labelling disagreements

If you think a gold label is wrong, open an issue with the case id, the
rubric rule you think applies, and the evidence (file and line). Please do
not name the PR's authors or reviewers.

## Rubric changes

Open a pull request against `docs/RUBRIC.md` and explain which cases the
change would flip. Rubric changes after the main labelling round need a
version bump and a re-label of affected cases.

## Code

```bash
pip install -e ".[dev]"
pytest
```

Tests must pass on Python 3.10–3.13 (CI runs them). The tools target Linux
and macOS; on Windows, use WSL.

## Labelling in this repository

Each labeller's file (`labels/<name>.jsonl`) stays out of git until both
labellers have finished, so neither can see the other's answers.
