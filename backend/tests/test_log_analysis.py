import os

import pytest

from services.classifier import LogClassifier
from services.parser import extract_error_block, strip_ansi_and_timestamps

RULES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules.yaml")


@pytest.fixture(scope="module")
def classifier():
    return LogClassifier(RULES)


@pytest.mark.parametrize(
    "log, tag",
    [
        ("bash: npm: command not found", "env_issue"),
        ("ModuleNotFoundError: No module named 'requests'", "env_issue"),
        ("E   AssertionError: expected 3, got 4", "flaky_test"),
        ("Failed to connect to registry.npmjs.org", "flaky_test"),
        ("  File 'app.py', line 3\nSyntaxError: invalid syntax", "syntax_error"),
        ("make: *** [all] Error 2", "build_failure"),
        ("everything looks fine", "unknown"),
    ],
)
def test_classifies_known_failures(classifier, log, tag):
    assert classifier.classify(log) == tag


def test_rules_file_keeps_original_categories(classifier):
    # Phase 1 added real-CI categories; the 4 original simulator tags must remain.
    tags = [r["tag"] for r in classifier.rules]
    assert len(tags) == 9
    assert {"env_issue", "flaky_test", "syntax_error", "build_failure"} <= set(tags)


def test_missing_rules_file_falls_back_to_unknown(tmp_path):
    c = LogClassifier(str(tmp_path / "missing.yaml"))
    assert c.classify("SyntaxError") == "unknown"


def test_strip_ansi_and_timestamps():
    raw = "\x1b[31m[2026-05-01T10:00:00Z] ERROR build failed\x1b[0m"
    assert strip_ansi_and_timestamps(raw) == "ERROR build failed"


def test_extract_error_block_keeps_context():
    lines = [f"line {i}" for i in range(20)]
    lines[10] = "Traceback (most recent call last):"
    block = extract_error_block("\n".join(lines), lines_context=2).splitlines()
    assert block == ["line 8", "line 9", "Traceback (most recent call last):", "line 11", "line 12"]


def test_extract_error_block_without_error_returns_tail():
    log = "ok\n" * 400
    assert extract_error_block(log) == log[-500:]
