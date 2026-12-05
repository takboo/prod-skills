# Uncommitted Backlog

> **Non-authoritative pool**: Tracks uncommitted candidate ideas, open design questions, and external probe dependencies using semantic `kebab-case` IDs. Never treat entries here as current L1 behavior or committed L2 plans.

## Candidates

- `review-baseline-dual-delta-display`: Explicitly display both `BASE..final_tree` and `prior_approved_tree..final_tree` in review/handoff summaries so post-`APPROVED` follow-up edits do not confuse diff baselines.
- `eval-harness-path-and-full-receipt-grading`: Fix isolated-workspace path mapping in ablation eval harnesses and pass verbatim review receipt outputs (not summary fields only) to blind judges.
- `cross-model-skill-ablation-eval`: Expand skill A/B ablation benchmarks across additional model families, repositories, and larger replicate counts.
