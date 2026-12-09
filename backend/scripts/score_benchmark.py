"""Score the rule classifier and the LLM against hand-written labels.

    python -m scripts.score_benchmark --labels data/benchmark/labels.jsonl data/benchmark/*.jsonl

Exports come from `scripts.backfill_failed_runs --export`. Labels live in a
separate JSONL file so re-exporting never overwrites them. One line per job:

    {"repo": "owner/name", "job_id": 123, "label_tag": "test_failure",
     "label_root_cause_ok": true, "note": "optional"}

`label_tag` is the correct category: one of the tags in rules.yaml, or
"unknown" when none of them fits. `label_root_cause_ok` says whether the LLM's
root cause is right (null = not judged). Labels may also be written straight
into export rows under the same field names.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, TextIO

import yaml

from services.classifier import DEFAULT_RULES_PATH

UNKNOWN = "unknown"


def known_tags(rules_path: str = DEFAULT_RULES_PATH) -> list[str]:
    with open(rules_path, encoding="utf-8") as f:
        return [rule["tag"] for rule in yaml.safe_load(f)["rules"]] + [UNKNOWN]


def read_jsonl(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def merge_labels(rows: list[dict[str, Any]], labels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach labels (keyed by repo + job_id) to export rows; inline labels win."""
    by_key = {(lab["repo"], int(lab["job_id"])): lab for lab in labels}
    merged = []
    for row in rows:
        lab = by_key.get((row["repo"], int(row["job_id"])), {})
        out = dict(row)
        for name in ("label_tag", "label_root_cause_ok", "note"):
            if out.get(name) is None and lab.get(name) is not None:
                out[name] = lab[name]
        merged.append(out)
    return merged


@dataclass
class Score:
    total_rows: int = 0
    skipped_no_log: int = 0
    unlabelled: int = 0
    labelled: int = 0
    correct: int = 0
    covered: int = 0              # rule gave a tag other than unknown
    covered_correct: int = 0
    per_tag: dict[str, dict[str, int]] = field(default_factory=dict)
    confusions: Counter = field(default_factory=Counter)
    llm: Counter = field(default_factory=Counter)   # (provider, ok) -> count
    by_repo: dict[str, Counter] = field(default_factory=dict)  # repo -> labelled/correct/llm_judged/llm_ok

    @property
    def accuracy(self) -> float | None:
        return self.correct / self.labelled if self.labelled else None

    @property
    def coverage(self) -> float | None:
        return self.covered / self.labelled if self.labelled else None

    @property
    def covered_accuracy(self) -> float | None:
        return self.covered_correct / self.covered if self.covered else None


def score(rows: list[dict[str, Any]], tags: list[str]) -> Score:
    s = Score(per_tag={t: {"tp": 0, "fp": 0, "fn": 0} for t in tags})
    for row in rows:
        s.total_rows += 1
        if not row.get("excerpt"):
            s.skipped_no_log += 1
            continue
        label = row.get("label_tag")
        if label is None:
            s.unlabelled += 1
            continue
        if label not in s.per_tag:
            raise ValueError(f"{row['repo']} job {row['job_id']}: unknown label_tag {label!r}; use one of {tags}")
        predicted = row.get("rule_tag") or UNKNOWN
        s.labelled += 1
        repo = s.by_repo.setdefault(row["repo"], Counter())
        repo["labelled"] += 1
        repo["correct"] += predicted == label
        if predicted != UNKNOWN:
            s.covered += 1
        if predicted == label:
            s.correct += 1
            s.per_tag[label]["tp"] += 1
            if predicted != UNKNOWN:
                s.covered_correct += 1
        else:
            s.per_tag[label]["fn"] += 1
            s.per_tag.setdefault(predicted, {"tp": 0, "fp": 0, "fn": 0})["fp"] += 1
            s.confusions[(label, predicted)] += 1
        ok = row.get("label_root_cause_ok")
        if ok is not None and row.get("llm"):
            s.llm[(row["llm"].get("provider") or "?", bool(ok))] += 1
            repo["llm_judged"] += 1
            repo["llm_ok"] += bool(ok)
    return s


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def report(s: Score, out: TextIO) -> None:
    print(f"Rows: {s.total_rows}  (no log: {s.skipped_no_log}, unlabelled: {s.unlabelled}, labelled: {s.labelled})",
          file=out)
    print(f"Rule accuracy: {s.correct}/{s.labelled} = {_pct(s.accuracy)}", file=out)
    print(f"Coverage (rule gave a tag): {s.covered}/{s.labelled} = {_pct(s.coverage)}", file=out)
    print(f"Accuracy when a rule fired: {s.covered_correct}/{s.covered} = {_pct(s.covered_accuracy)}", file=out)
    print("\nPer tag (support = labelled jobs of that tag):", file=out)
    print(f"  {'tag':<18}{'support':>8}{'precision':>11}{'recall':>8}", file=out)
    for tag, c in s.per_tag.items():
        support = c["tp"] + c["fn"]
        if not support and not c["fp"]:
            continue
        precision = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else None
        recall = c["tp"] / support if support else None
        print(f"  {tag:<18}{support:>8}{_pct(precision):>11}{_pct(recall):>8}", file=out)
    if len(s.by_repo) > 1:
        print("\nPer repo (one repo's test matrix can repeat the same failure many times):", file=out)
        for name, c in sorted(s.by_repo.items()):
            llm = f"{c['llm_ok']}/{c['llm_judged']}" if c["llm_judged"] else "-"
            print(f"  {name:<28} rules {c['correct']}/{c['labelled']}   LLM {llm}", file=out)
    if s.confusions:
        print("\nMistakes (label -> rule tag):", file=out)
        for (label, predicted), n in s.confusions.most_common():
            print(f"  {label} -> {predicted}: {n}", file=out)
    if s.llm:
        print("\nLLM root cause judged correct:", file=out)
        for provider in sorted({p for p, _ in s.llm}):
            ok, bad = s.llm[(provider, True)], s.llm[(provider, False)]
            print(f"  {provider}: {ok}/{ok + bad} = {_pct(ok / (ok + bad))}", file=out)


def main(argv: list[str] | None = None, out: TextIO = sys.stdout) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("exports", nargs="+", help="JSONL files written by backfill_failed_runs --export")
    parser.add_argument("--labels", help="JSONL file of labels keyed by repo + job_id")
    args = parser.parse_args(argv)

    rows = [row for path in args.exports for row in read_jsonl(path)]
    if args.labels:
        rows = merge_labels(rows, read_jsonl(args.labels))
    try:
        result = score(rows, known_tags())
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report(result, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
