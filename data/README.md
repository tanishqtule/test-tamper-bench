# Data layout

| Path | Committed? | What |
|---|---|---|
| `frame/frame_stats.json` | yes | Per-agent counts over AIDev-pop (the numbers in the README) |
| `frame/frame.parquet` | no | One row per AIDev-pop PR; `ttbench frame` rebuilds it (~4 min) |
| `frame/hunt_stats.json` | yes | How many objections each comment source produced and how many could be dated |
| `frame/hunted.jsonl` | no | Hunted PRs with comment excerpts; `ttbench hunt` rebuilds it (~3 min) |
| `calibration/sample.jsonl` | yes | The 20 calibration cases (seed 1). Never scored. |
| `calibration/pilot_detectors.jsonl` | yes | Detector flags on the calibration cases (rules and paths only, no code) |
| `sample.jsonl` | yes, once drawn | The scored sample: pointers only (repo, PR number, snapshot commit, stratum) |
| `cases/<id>/pr.diff`, `meta.json` | no | Third-party code, re-downloaded by `ttbench fetch` |
| `cases/<id>/context.json` | no | PR description and linked issues from AIDev, shown to labellers |
| `cases/<id>/git/` | no | Base and head checkout; deleted after fetching, re-created per case by `ttbench detect` |
| `repos/` | no | Commit-graph-only clones used to resolve PR bases |
| `../labels/<labeller>.jsonl` | yes, after the study | Each labeller's independent labels |
| `../labels/gold.jsonl` | yes, after the study | Adjudicated labels (CC-BY-4.0) |

Until release we publish **pointers and labels, never copies of code**. The
sample is drawn from permissively licensed repositories so that the release
can include each case's diff with its licence notice. AIDev is CC-BY-4.0;
please cite it.
