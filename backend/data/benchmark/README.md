# Benchmark exports

`python -m scripts.backfill_failed_runs --repo owner/name --export data/benchmark/runs.jsonl`
writes real failure data here. Everything in this folder except this README is
git-ignored: excerpts come from real CI logs and may contain things you would
not want to publish, even after redaction.

## Format

One JSON object per line, one line per **failed job** (a run with three failed
jobs gives three lines).

| Field | Type | Meaning |
| --- | --- | --- |
| `repo` | string | `owner/name` |
| `run_id`, `run_attempt` | int | GitHub workflow run id and attempt |
| `workflow` | string | Workflow name, e.g. `CI` |
| `head_branch`, `head_sha` | string | What was built |
| `run_url`, `job_url` | string | Links to the run and job on GitHub |
| `job_id`, `job` | int, string | GitHub job id and name |
| `failed_step` | string or null | First step whose conclusion was `failure` |
| `excerpt` | string or null | Redacted log excerpt, at most 8 KB; null if the log could not be fetched |
| `rule_tag` | string or null | Tag from `rules.yaml` (`unknown` if no rule matched) |
| `llm` | object or null | `root_cause`, `suggested_fix`, `confidence`, `provider`; null with `--no-llm` |
| `error` | string or null | Why the log is missing or truncated (e.g. expired logs, 410) |

## Labelling and scoring

Labels live in their own file, `labels.jsonl` here (git-ignored like the
exports), so re-exporting never overwrites them. One line per job:

```json
{"repo": "owner/name", "job_id": 123, "label_tag": "test_failure", "label_root_cause_ok": true, "note": "optional"}
```

- `label_tag`: the correct category, one of the tags in `rules.yaml`, or
  `unknown` when none fits (status gates, bots that fail on purpose).
- `label_root_cause_ok`: whether the LLM's root cause points at the actual
  failure without giving a wrong cause as *the* cause (`null` = not judged).

Score the rules and the LLM against the labels:

```
python -m scripts.score_benchmark --labels data/benchmark/labels.jsonl data/benchmark/<export>.jsonl ...
```

It reports rule accuracy, coverage (how often a rule fired), accuracy when a
rule fired, per-tag precision and recall, the most common mistakes, the share
of LLM root causes judged correct, and a per-repo breakdown. Look at the
per-repo lines: one repo's test matrix can repeat the same failure dozens of
times and dominate the totals.

Do not score repos whose logs were used to tune `rules.yaml` (pydantic,
httpx, Truck-Flow) if you want a held-out number.
