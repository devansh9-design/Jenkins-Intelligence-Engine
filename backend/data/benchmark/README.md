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

## Labelling (Phase 3)

Add your own fields when labelling, for example `label_tag` (the correct
category) and `label_root_cause_ok` (true/false), and leave the original fields
untouched so rule and LLM accuracy can be measured against your labels.
