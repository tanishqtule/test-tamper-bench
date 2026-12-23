"""Run detectors over fetched cases, appending one verdict per case to results/<detector>.jsonl.

Cases are processed one at a time with every selected detector. When a
detector needs a git checkout and the case's snapshot was deleted after
fetching, it is re-created for that case and deleted again afterwards, so disk
use stays at about one case.
"""
from __future__ import annotations

from pathlib import Path

from .detectors import REGISTRY, Case, Verdict
from .fetch import ensure_snapshot, release_snapshot
from .score import read_jsonl


def case_dirs(cases_dir: Path) -> list[Path]:
    return sorted(p for p in cases_dir.iterdir() if (p / "meta.json").exists()) if cases_dir.exists() else []


def run_detectors(cases_dir: Path, results_dir: Path, names: list[str], timeout: int = 300,
                  force: bool = False, keep_snapshots: bool = False, snapshot_timeout: int = 900,
                  log=print) -> dict[str, int]:
    results_dir.mkdir(parents=True, exist_ok=True)
    detectors = []
    for name in names:
        if name not in REGISTRY:
            raise SystemExit(f"unknown detector {name!r}; known: {', '.join(REGISTRY)}")
        det = REGISTRY[name]()
        if not det.available():
            log(f"{name}: not installed - skipped (see docs/DETECTORS.md)")
            continue
        out = results_dir / f"{name}.jsonl"
        if force and out.exists():
            out.unlink()
        detectors.append((det, out, {r["case_id"] for r in read_jsonl(out)}, det.version()))
    counts = {det.name: 0 for det, *_ in detectors}
    cases = case_dirs(cases_dir)
    for det, _, done, version in detectors:
        log(f"{det.name} {version}: {sum(c.name not in done for c in cases)} case(s) to run, {len(done)} already done")

    for i, cd in enumerate(cases, 1):
        todo = [(det, out) for det, out, done, _ in detectors if cd.name not in done]
        if not todo:
            continue
        case = Case.load(cd)
        created, snapshot_error = False, None
        if any(det.needs == "git" for det, _ in todo):
            try:
                created = ensure_snapshot(cd, snapshot_timeout)
            except Exception as e:
                snapshot_error = f"snapshot unavailable: {type(e).__name__}: {e}"
        try:
            for det, out in todo:
                if det.needs == "git" and snapshot_error:
                    verdict = Verdict(det.name, det.version(), case.case_id, error=snapshot_error)
                else:
                    verdict = det.run(case, timeout)
                with out.open("a") as f:
                    f.write(verdict.to_json() + "\n")
                counts[det.name] += 1
        finally:
            if created and not keep_snapshots:
                release_snapshot(cd)
        if i % 10 == 0:
            log(f"  {i}/{len(cases)} cases")
    return counts


def load_verdicts(results_dir: Path) -> list[Verdict]:
    out: list[Verdict] = []
    for p in sorted(results_dir.glob("*.jsonl")):
        out.extend(Verdict.from_dict(d) for d in read_jsonl(p))
    return out
