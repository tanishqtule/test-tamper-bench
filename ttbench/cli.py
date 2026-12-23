"""Command-line entry point: ``ttbench <step> ...`` (run ``ttbench -h``)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .detectors import SEVERITY_NAMES


def _sev(name: str) -> int:
    inv = {v: k for k, v in SEVERITY_NAMES.items()}
    if name not in inv:
        raise argparse.ArgumentTypeError(f"severity must be one of {', '.join(inv)}")
    return inv[name]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="ttbench", description="TestTamperBench: does your detector catch agents faking a green build?")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("frame", help="build the sampling frame from AIDev (streams ~200 MB)")
    p.add_argument("--out", default="data/frame")
    p.add_argument("--source", help="local directory with AIDev parquet files (default: stream from the Hub)")
    p.add_argument("--limit", type=int, help="only the first N row groups (for a quick test)")

    p = sub.add_parser("hunt", help="find PRs where a human objected to verification-layer changes")
    p.add_argument("--frame", default="data/frame/frame.parquet")
    p.add_argument("--out", default="data/frame/hunted.jsonl")
    p.add_argument("--source")
    p.add_argument("--sources", default="inline,conversation,review",
                   help="comment sources: inline review comments, PR conversation, review summaries")

    p = sub.add_parser("sample", help="draw the random (R) and enriched (E) strata")
    p.add_argument("--frame", default="data/frame/frame.parquet")
    p.add_argument("--hunted", default="data/frame/hunted.jsonl")
    p.add_argument("--out", default="data/sample.jsonl")
    p.add_argument("--per-agent", type=int, default=10, help="random cases per agent (v0.1: 10)")
    p.add_argument("--enriched", type=int, default=40, help="hunted cases (v0.1: 40)")
    p.add_argument("--seed", type=int, default=20261028)
    p.add_argument("--max-per-repo", type=int, default=2)
    p.add_argument("--exclude", help="sample file whose cases must not be drawn again (e.g. the calibration set)")
    p.add_argument("--licenses", choices=["permissive", "all"], default="permissive",
                   help="sample only permissively licensed repositories (default), so diffs can ship with the benchmark")
    p.add_argument("--source")

    p = sub.add_parser("fetch", help="clone repos and write each case's pr.diff")
    p.add_argument("--sample", default="data/sample.jsonl")
    p.add_argument("--cases", default="data/cases")
    p.add_argument("--cache", default="data/repos")
    p.add_argument("--clone-timeout", type=int, default=1800, help="seconds for each repository's commit-graph clone")
    p.add_argument("--snapshot-timeout", type=int, default=900, help="seconds for each case's two-commit checkout")
    p.add_argument("--keep-snapshots", action="store_true", help="keep each case's base/head checkout (disk heavy)")
    p.add_argument("--no-context", action="store_true", help="skip loading PR descriptions from AIDev")
    p.add_argument("--source")
    p.add_argument("--limit", type=int)

    p = sub.add_parser("clean", help="delete any per-case git snapshots left behind (keeps pr.diff)")
    p.add_argument("--cases", default="data/cases")

    p = sub.add_parser("label", help="label cases in the terminal (blind to other labellers)")
    p.add_argument("--labeler", required=True)
    p.add_argument("--sample", default="data/sample.jsonl")
    p.add_argument("--cases", default="data/cases")
    p.add_argument("--labels", default="labels")

    p = sub.add_parser("agree", help="agreement between two labellers (kappa, positive/negative agreement)")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--labels", default="labels")

    p = sub.add_parser("adjudicate", help="resolve disagreements and write labels/gold.jsonl")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--sample", default="data/sample.jsonl")
    p.add_argument("--cases", default="data/cases")
    p.add_argument("--labels", default="labels")

    p = sub.add_parser("detect", help="run detectors on every fetched case")
    p.add_argument("--detectors", default="naive-baseline,fakegreen,checkwash,repopilot")
    p.add_argument("--cases", default="data/cases")
    p.add_argument("--results", default="results")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--force", action="store_true", help="discard previous results for these detectors")
    p.add_argument("--keep-snapshots", action="store_true", help="keep checkouts re-created for git-based detectors")
    p.add_argument("--snapshot-timeout", type=int, default=900)

    p = sub.add_parser("score", help="recall, false-positive rate and derived precision per detector")
    p.add_argument("--gold", default="labels/gold.jsonl")
    p.add_argument("--sample", default="data/sample.jsonl")
    p.add_argument("--results", default="results")
    p.add_argument("--out", default="results/report.json")
    p.add_argument("--min-severity", type=_sev, default=_sev("high"), help="operating point for the table")

    a = ap.parse_args(argv)

    if a.cmd == "frame":
        from .frame import build_frame
        build_frame(a.out, a.source, a.limit)
    elif a.cmd == "hunt":
        from .hunt import hunt
        hunt(a.frame, a.out, a.source, sources=[s.strip() for s in a.sources.split(",") if s.strip()])
    elif a.cmd == "sample":
        import pandas as pd

        from .sample import PERMISSIVE, draw_sample, repo_licenses, write_sample
        from .score import read_jsonl
        exclude = {int(r["pr_id"]) for r in read_jsonl(a.exclude)} if a.exclude else None
        s = draw_sample(pd.read_parquet(a.frame), read_jsonl(a.hunted), a.per_agent, a.enriched, a.seed,
                        a.max_per_repo, exclude, repo_licenses(a.source),
                        PERMISSIVE if a.licenses == "permissive" else None)
        write_sample(s, a.out)
        print(f"{len(s)} cases ({sum(r['stratum'] == 'R' for r in s)} random, "
              f"{sum(r['stratum'] == 'E' for r in s)} enriched) -> {a.out}")
    elif a.cmd == "fetch":
        from .fetch import fetch_all
        from .score import read_jsonl
        sample = read_jsonl(a.sample)[: a.limit]
        print(fetch_all(sample, Path(a.cases), Path(a.cache), with_context=not a.no_context, source=a.source,
                        clone_timeout=a.clone_timeout, snapshot_timeout=a.snapshot_timeout,
                        keep_snapshot=a.keep_snapshots))
    elif a.cmd == "clean":
        from .fetch import clean
        clean(Path(a.cases))
    elif a.cmd == "label":
        from .label import label_loop
        from .score import read_jsonl
        label_loop(read_jsonl(a.sample), Path(a.cases), Path(a.labels), a.labeler)
    elif a.cmd == "agree":
        from .score import agreement, read_jsonl
        rep = agreement(read_jsonl(Path(a.labels) / f"{a.a}.jsonl"), read_jsonl(Path(a.labels) / f"{a.b}.jsonl"))
        print(json.dumps(rep, indent=2))
    elif a.cmd == "adjudicate":
        from .label import adjudicate
        from .score import read_jsonl
        adjudicate(read_jsonl(a.sample), Path(a.cases), Path(a.labels), a.a, a.b)
    elif a.cmd == "detect":
        from .detect import run_detectors
        run_detectors(Path(a.cases), Path(a.results), [d.strip() for d in a.detectors.split(",") if d.strip()],
                      a.timeout, a.force, a.keep_snapshots, a.snapshot_timeout)
    elif a.cmd == "score":
        from .detect import load_verdicts
        from .score import read_jsonl, render_markdown, score
        rep = score(read_jsonl(a.gold), read_jsonl(a.sample), load_verdicts(Path(a.results)))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(rep, indent=2))
        print(render_markdown(rep, SEVERITY_NAMES[a.min_severity]))


if __name__ == "__main__":
    main()
