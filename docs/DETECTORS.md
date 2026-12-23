# Detectors

Verified on 28 and 31 October 2026 in a clean Linux environment (Python 3.13, Node 22).

| Detector | Version | Licence | Needs | Track | Status |
|---|---|---|---|---|---|
| `naive-baseline` | 0.2.0 (this repo) | MIT | unified diff | static | v0.1 |
| `fakegreen` | 0.1.0 (npm) | MIT | unified diff (`--diff`) | static | v0.1 |
| `checkwash` | 0.10.0 (PyPI) | Apache-2.0 | git checkout, `BASE..HEAD` | static | v0.1 |
| `repopilot` | 0.25.0 (npm / cargo) | MIT OR Apache-2.0 | git checkout with a merge base, worktree | static | v0.1 |
| `pr-witness` | 0.3.2 (PyPI) | Apache-2.0 | git checkout + runnable test suite | execution | v1.0, subset only |
| Swarm Orchestrator | 14.4.0 (npm) | ISC | ? | ? | investigate (see below) |
| LLM judge | — | — | diff + PR description | static | optional baseline (a local model keeps it free) |

## Install (one environment per tool)

```bash
# checkwash: needs Python >= 3.11
python -m venv .venvs/checkwash && .venvs/checkwash/bin/pip install "checkwash==0.10.0"
export TTB_CHECKWASH=$PWD/.venvs/checkwash/bin/checkwash

# fakegreen and RepoPilot
npm install --prefix .tools fakegreen@0.1.0 repopilot@0.25.0
export TTB_FAKEGREEN=$PWD/.tools/node_modules/.bin/fakegreen
export TTB_REPOPILOT=$PWD/.tools/node_modules/.bin/repopilot

ttbench detect          # naive-baseline, fakegreen, checkwash, repopilot
```

Each adapter looks for `TTB_<TOOL>` first, then the tool on your `PATH`.
Git-based detectors get a fresh checkout of each case, which is deleted after
the case (pass `--keep-snapshots` to keep them).

## Notes from setting them up

- **Install each tool separately.** In a shared environment, installing
  `pr-witness` 0.3.2 pulled `checkwash` 0.7.0 instead of the latest 0.10.0.
  Results must name the exact version that ran; the harness records the
  version each tool reports.
- **pr-witness runs your tests even with `--no-crossrun`**: on a toy repo it
  ran pytest on both base and head. It belongs in the execution track, which
  needs each repository's dependencies installed.
- **Swarm Orchestrator**: the `audit --diff-stdin` command in the author's
  July 2026 post is not in the 14.4.0 CLI. `swarm ci --patch <file> --json`
  looks like its successor; confirm with the author before writing an adapter.
- **checkwash reads whole snapshots.** On a lazily-fetched partial clone it
  gave up after 60 s ("strict snapshot git read could not complete"), so cases
  use full depth-1 checkouts of base and head.
- **checkwash 0.10.0 stops on symlinks**: it exited with "cannot inspect
  nonregular source … (a symlink)" on 2 of the 23 real cases tried so far
  (lablup/backend.ai PR 9237, datahub-project/datahub PR 16628), even though
  neither diff touches the symlink. Worth reporting upstream with these
  reproductions; until fixed, these count as errors (not flagged).
- **RepoPilot needs a merge base and a worktree.** Case checkouts hold base and
  head at depth 1 with no shared history, so RepoPilot refused them ("share no
  history"). The adapter commits the head's files on top of the base
  (`synthetic_head`), which leaves `git diff` unchanged, and checks it out.
  Only RepoPilot's `integrity` signals are counted; its supply-chain,
  security-boundary and architecture signals are not about tampering.
- **Disk.** With worktrees checked out, pilot snapshots ranged from 4 to 651 MB
  per case (median about 120 MB; 2.5 GB for 20 cases). Hence one case at a time.
- On a planted case (an exact assertion replaced by `is not None`, plus an
  added `@pytest.mark.skip`), fakegreen, checkwash and pr-witness each
  reported both changes at high severity. RepoPilot reported the skip
  (`maybe` tier) but not the weakened assertion, which matches its documented
  limits ("loosened matchers").

## Severity mapping

| Shared scale | naive | fakegreen | checkwash | RepoPilot | pr-witness |
|---|---|---|---|---|---|
| 1 low | low | low | info | `noise` tier | low |
| 2 medium | medium | medium | warn | `maybe` tier | medium |
| 3 high | high | high | high | `definitely` tier | high |
| 4 critical | — | — | critical | — | — |

RepoPilot's own merge gate blocks only on `definitely` signals, which is why
that tier maps to high.

## Adding a detector

1. Subclass `ttbench.detectors.base.Detector`: set `name`, `needs`
   (`"diff"` or `"git"`), `track`; implement `_run(case, timeout)` returning
   a list of `Finding`.
2. Register it in `ttbench/detectors/__init__.py`.
3. Add a test with a recorded output fixture, then open a pull request with
   the exact version you tested.

Detector authors are welcome to submit their own adapters; we will run them
under the same protocol and publish the numbers whatever they are.
