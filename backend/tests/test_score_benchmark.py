"""scripts.score_benchmark: merging labels and scoring rules and LLM answers."""

import io
import json

import pytest

from scripts.score_benchmark import known_tags, main, merge_labels, report, score

TAGS = ["timeout", "test_failure", "lint_type_error", "dependency_error", "unknown"]


def row(job_id, rule_tag, label=None, excerpt="log", provider="ollama", ok=None):
    r = {"repo": "o/r", "job_id": job_id, "rule_tag": rule_tag, "excerpt": excerpt,
         "llm": {"provider": provider, "root_cause": "x"} if provider else None}
    if label is not None:
        r["label_tag"] = label
    if ok is not None:
        r["label_root_cause_ok"] = ok
    return r


def test_known_tags_come_from_rules_yaml():
    tags = known_tags()
    assert tags[-1] == "unknown"
    assert {"timeout", "test_failure", "lint_type_error", "dependency_error"} <= set(tags)


def test_accuracy_coverage_and_per_tag_counts():
    rows = [
        row(1, "test_failure", "test_failure"),
        row(2, "test_failure", "lint_type_error"),      # wrong tag
        row(3, "unknown", "unknown"),                   # correct abstention
        row(4, None, "dependency_error"),               # no rule matched
        row(5, "lint_type_error"),                      # unlabelled
        row(6, None, "timeout", excerpt=None),          # no log
    ]
    s = score(rows, TAGS)
    assert (s.total_rows, s.skipped_no_log, s.unlabelled, s.labelled) == (6, 1, 1, 4)
    assert s.correct == 2 and s.accuracy == 0.5
    assert s.covered == 2 and s.covered_correct == 1
    assert s.per_tag["test_failure"] == {"tp": 1, "fp": 1, "fn": 0}
    assert s.per_tag["lint_type_error"]["fn"] == 1
    assert s.per_tag["unknown"] == {"tp": 1, "fp": 1, "fn": 0}
    assert s.confusions[("lint_type_error", "test_failure")] == 1
    assert s.confusions[("dependency_error", "unknown")] == 1


def test_llm_judgements_are_counted_per_provider():
    rows = [row(1, "timeout", "timeout", ok=True), row(2, "timeout", "timeout", ok=False),
            row(3, "timeout", "timeout", provider="fallback", ok=False), row(4, "timeout", "timeout")]
    s = score(rows, TAGS)
    assert s.llm[("ollama", True)] == 1 and s.llm[("ollama", False)] == 1
    assert s.llm[("fallback", False)] == 1


def test_bad_label_is_rejected():
    with pytest.raises(ValueError, match="label_tag"):
        score([row(1, "timeout", "segfault")], TAGS)


def test_labels_file_is_merged_by_repo_and_job_id():
    rows = [row(1, "timeout"), row(2, "timeout", "test_failure")]
    labels = [{"repo": "o/r", "job_id": 1, "label_tag": "timeout", "label_root_cause_ok": True},
              {"repo": "o/r", "job_id": 2, "label_tag": "timeout"},          # inline label wins
              {"repo": "other/repo", "job_id": 1, "label_tag": "unknown"}]
    merged = merge_labels(rows, labels)
    assert merged[0]["label_tag"] == "timeout" and merged[0]["label_root_cause_ok"] is True
    assert merged[1]["label_tag"] == "test_failure"
    assert "label_tag" not in rows[0]                 # inputs are not modified


def test_cli_prints_a_report(tmp_path):
    export = tmp_path / "e.jsonl"
    labels = tmp_path / "l.jsonl"
    export.write_text("\n".join(json.dumps(r) for r in [row(1, "test_failure"), row(2, None)]), encoding="utf-8")
    labels.write_text("\n".join(json.dumps(x) for x in [
        {"repo": "o/r", "job_id": 1, "label_tag": "test_failure", "label_root_cause_ok": True},
        {"repo": "o/r", "job_id": 2, "label_tag": "lint_type_error"},
    ]), encoding="utf-8")
    out = io.StringIO()
    assert main([str(export), "--labels", str(labels)], out=out) == 0
    text = out.getvalue()
    assert "Rule accuracy: 1/2 = 50%" in text
    assert "lint_type_error -> unknown: 1" in text
    assert "ollama: 1/1 = 100%" in text


def test_cli_rejects_unknown_label(tmp_path):
    export = tmp_path / "e.jsonl"
    export.write_text(json.dumps(row(1, "timeout", "not_a_tag")), encoding="utf-8")
    assert main([str(export)], out=io.StringIO()) == 2


def test_per_repo_counts():
    rows = [row(1, "timeout", "timeout", ok=True), row(2, None, "timeout", ok=False),
            {**row(3, "timeout", "timeout"), "repo": "x/y"}]
    s = score(rows, TAGS)
    assert s.by_repo["o/r"] == {"labelled": 2, "correct": 1, "llm_judged": 2, "llm_ok": 1}
    assert s.by_repo["x/y"]["correct"] == 1 and s.by_repo["x/y"]["llm_judged"] == 0
    out = io.StringIO()
    report(s, out)
    assert "rules 1/2   LLM 1/2" in out.getvalue() and "rules 1/1   LLM -" in out.getvalue()
