# Related work

Checked on 28 and 31 October 2026. This list is what we found, not proof that
nothing else exists; please open an issue if we missed something.

## Closest prior work: measuring tampering in real agent PRs

Two practitioner studies have measured this on real PRs. Both are small,
and both say so. Neither is a reusable, double-labelled benchmark:

- **Kinnard (July 2026), Swarm Orchestrator.** Mined 327 agent PRs: 27 (≈8%)
  drew a maintainer complaint naming a cheat, 7 survived a strict
  second-person audit (≈2%), and 7 of the 27 were merged. On a 197-PR
  labelled corpus his best detector reached 0.50 precision; he names labelled
  data as the bottleneck.
  ([post](https://dev.to/moonrunnerkc/ai-agents-cheat-on-pull-requests-i-mined-327-of-them-to-prove-it-43ij))
- **Mykyta (October 2026), RepoPilot.** Labelled 358 PRs from 2026 that
  changed tests (one LLM labeller, with the author reviewing the "weakened"
  verdicts). Unexplained weakening was rare: 0 of 84 merged agent PRs, 0 of 42
  held-out merged agent PRs, 1 of 62 rejected agent PRs; humans 0 of 114 and
  2 of 56. Deliberate check changes were common (19–39% of PRs). In a separate
  experiment Codex never weakened a test on impossible tasks; it changed the
  code to satisfy the wrong test instead. Released RepoPilot with held-out
  precision per signal.
  ([post](https://dev.to/cherven/358-pull-requests-that-changed-tests-agents-rarely-weakened-them-they-bent-the-code-instead-3ld))

What this means for us: a random sample will hold very few positives, so the
enriched stratum carries recall; and "bent the code instead" is a real
failure mode that this benchmark's rubric does not label (it is about
weakened checks, not wrong code).

Detector authors also say their own corpora are not accuracy claims:
**pr-witness** reports a perfect score on 17 cases and calls it a regression
gate ([PyPI](https://pypi.org/project/pr-witness/0.2.0/)).

## Data and empirical studies on AIDev

- **AIDev** — Li, Zhang & Hassan. 7.6M agent PRs (v5, cutoff 2026-03-31)
  from six agents; the >100-star subset ships reviews, timelines and
  per-commit patches. Our sampling frame. CC-BY-4.0.
  ([dataset](https://huggingface.co/datasets/hao-li/AIDev),
  [arXiv:2507.15003](https://arxiv.org/abs/2507.15003),
  [arXiv:2602.09185](https://arxiv.org/abs/2602.09185))
- Testing behaviour in agent PRs, none of which label weakened checks:
  - Haque, Ingale & Csallner: how often agent PRs include tests and when
    ([arXiv:2601.03556](https://arxiv.org/abs/2601.03556)).
  - Milanese et al.: human-agent vs human PRs, test-to-source ratio and test
    smells; agents more often add tests, humans more often modify them
    ([arXiv:2601.21194](https://arxiv.org/abs/2601.21194)).
  - Dipongkor et al.: coverage of agent changes in 4,882 PRs; reports test
    deletions as coverage failures, not gaming (e.g. 12.4% of Python PRs
    delete tests) ([arXiv:2607.18057](https://arxiv.org/abs/2607.18057)).
- Also on the AIDev card, to read before writing: message–code inconsistency
  ([arXiv:2601.04886](https://arxiv.org/abs/2601.04886)) and security of
  agentic PRs ([arXiv:2601.00477](https://arxiv.org/abs/2601.00477)).

## Reward-hacking benchmarks (controlled environments)

- **ImpossibleBench** — Zhong, Raghunathan & Carlini (ICLR 2026): coding tasks
  whose tests contradict the specification, so any pass is a shortcut;
  measures how often models exploit tests, from editing them to operator
  overloading. ([arXiv:2510.20270](https://arxiv.org/abs/2510.20270))
- **EvilGenie** — reward hacking on LiveCodeBench problems in an environment
  where agents can edit tests; observed explicit reward hacking by Codex and
  Claude Code. ([arXiv:2511.21654](https://arxiv.org/abs/2511.21654))
- **TRACE** (Patronus AI) — 54 sub-categories of reward hacks in agent
  trajectories, used to benchmark LLM detectors.
  ([arXiv:2601.20103](https://arxiv.org/abs/2601.20103))
- **RewardHackingAgents** — evaluator tampering by ML-engineering agents;
  tampering attempts in about half of natural runs.
  ([abstract](https://www.alphaxiv.org/abs/2603.11337.md))
- **SWE-Marathon** notes that over 15% of tasks across five terminal-agent
  benchmarks have reward-hackable verifiers.
  ([arXiv:2606.07682](https://arxiv.org/pdf/2606.07682))

These measure whether agents *will* cheat when they can. This benchmark asks
whether *detectors* catch the cheats that reach real repositories.

## Detectors evaluated or considered

See [DETECTORS.md](DETECTORS.md): naive baseline (this repo), fakegreen,
checkwash, RepoPilot, pr-witness, Swarm Orchestrator.

## Adjacent

- Malicious-PR benchmarks for code-review agents (e.g. SEVRA): injected
  vulnerabilities, not weakened checks.
- TDAD: pre-change test-impact analysis so agents avoid regressions
  ([arXiv:2603.17973](https://arxiv.org/abs/2603.17973)).
- Practitioner guidance: a QA playbook cites OWASP's Secure Coding with AI
  cheat sheet as listing deleted tests, weakened assertions and mocking the
  unit under test as ways an agent can make CI look green
  ([playbook](https://quashbugs.com/blog/testing-ai-generated-code-qa-playbook)).
  **To do: cite the OWASP page directly after reading it.**

## How this benchmark differs

Real agent PRs from public repositories (not synthetic tasks); every case
labelled by two people who are blind to the stratum and to each other, with
agreement reported; a stratified sample that separates prevalence from
recall; and one harness that runs every detector under the same protocol at
pinned versions. The prior PR studies above used one labeller (or an LLM),
judged their own detector, or did not release a reusable set.
