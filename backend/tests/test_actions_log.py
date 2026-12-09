"""parse_actions_log, the real-CI rules in rules.yaml, and redact()."""

import pytest

from services.classifier import LogClassifier, classifier
from services.parser import (
    MAX_EXCERPT_BYTES,
    clean_actions_log,
    extract_error_block,
    parse_actions_log,
)
from services.redact import MASK, redact
from tests.helpers import fixture_log

FIXTURES = {
    "pytest_failure.log": ("pytest -q", "test_failure"),
    "npm_eresolve.log": ("npm install", "dependency_error"),
    "typescript_error.log": ("npm run build", "lint_type_error"),
    "job_timeout.log": ("./scripts/integration.sh", "timeout"),
}


# ── parse_actions_log ────────────────────────────────────────────────────────

def test_clean_strips_bom_timestamps_and_ansi():
    raw = "﻿2026-12-09T06:35:31.1234567Z \x1b[36;1mpytest -q\x1b[0m\n2026-12-09T06:35:32.0000000Z ##[error]boom"
    assert clean_actions_log(raw) == ["pytest -q", "##[error]boom"]


@pytest.mark.parametrize("name", FIXTURES)
def test_fixture_excerpt_is_clean(name):
    excerpt = parse_actions_log(fixture_log(name)).excerpt
    assert "﻿" not in excerpt
    assert "\x1b" not in excerpt
    assert "2026-12-09T" not in excerpt
    assert "##[endgroup]" not in excerpt


@pytest.mark.parametrize("name, expected", [(n, s) for n, (s, _) in FIXTURES.items()])
def test_failed_step_is_found(name, expected):
    assert parse_actions_log(fixture_log(name)).failed_step == expected


def test_pytest_excerpt_has_failure_and_error_line():
    parsed = parse_actions_log(fixture_log("pytest_failure.log"))
    assert "FAILED tests/test_api.py::test_list_pagination" in parsed.excerpt
    assert parsed.excerpt.splitlines()[-1] == "##[error]Process completed with exit code 1."
    # Context never reaches back into the previous step (pip install).
    assert "Successfully installed" not in parsed.excerpt


def test_all_error_lines_are_kept_once():
    parsed = parse_actions_log(fixture_log("typescript_error.log"))
    assert [line for line in parsed.error_lines if "error TS" in line] == [
        "##[error]src/components/Table.tsx(14,7): error TS2322: Type 'string' is not assignable to type 'number'.",
        "##[error]src/api/client.ts(31,18): error TS2339: Property 'items' does not exist on type 'Response'.",
    ]


def test_context_is_about_thirty_lines():
    body = [f"2026-12-09T06:00:00.0000000Z line {i}" for i in range(200)]
    log = "\n".join(["2026-12-09T06:00:00.0000000Z ##[group]Run make test", *body,
                     "2026-12-09T06:00:00.0000000Z ##[error]Process completed with exit code 2."])
    lines = parse_actions_log(log, head_lines=0).excerpt.splitlines()
    assert lines[0] == "line 170" and lines[-2] == "line 199"
    assert len(lines) == 31


def test_long_step_keeps_its_first_lines():
    # npm ci prints the real cause first, then ~70 lines of usage text.
    body = ["npm error `npm ci` can only install packages when your package.json and package-lock.json are in sync."]
    body += [f"npm error usage {i}" for i in range(80)]
    log = "\n".join(["##[group]Run npm ci", *body, "##[error]Process completed with exit code 1."])
    excerpt = parse_actions_log(log).excerpt
    assert "can only install packages" in excerpt
    assert "lines omitted" in excerpt
    assert classifier.classify(excerpt) == "dependency_error"


def test_failure_lines_from_the_omitted_middle_are_kept():
    # pre-commit prints the failing hook long before ##[error]; the tail is passing hooks.
    body = [f"    Checking crate{i} v1.0" for i in range(100)]
    body.insert(50, "Lint.....................................................................Failed")
    body.insert(51, "Found 1 error.")
    body += [f"Hook{i}..................................................................Passed" for i in range(40)]
    log = "\n".join(["##[group]Run pre-commit run --all-files", *body, "##[error]Process completed with exit code 1."])
    excerpt = parse_actions_log(log).excerpt
    assert "Lint.....................................................................Failed" in excerpt
    assert "2 failure-looking line(s) kept" in excerpt
    assert classifier.classify(excerpt) == "lint_type_error"


def test_excerpt_is_bounded_to_8kb():
    noise = "\n".join(f"2026-12-09T06:00:00.0000000Z {'x' * 500} {i}" for i in range(200))
    errors = "\n".join(f"##[error]failure number {i} " + "y" * 200 for i in range(100))
    parsed = parse_actions_log("##[group]Run build\n" + noise + "\n" + errors)
    assert len(parsed.excerpt.encode("utf-8")) <= MAX_EXCERPT_BYTES
    assert parsed.excerpt.startswith("##[error]failure number 0")


def test_log_without_error_marker_falls_back_to_tail():
    log = "\n".join(f"2026-12-09T06:00:00.0000000Z ok {i}" for i in range(100))
    parsed = parse_actions_log(log)
    assert parsed.failed_step is None
    assert parsed.excerpt.splitlines()[-1] == "ok 99"


def test_simulator_extract_error_block_still_works():
    assert "SyntaxError" in extract_error_block("a\nb\nSyntaxError: invalid syntax\nc")


# ── classifier on real logs ──────────────────────────────────────────────────

@pytest.mark.parametrize("name, tag", [(n, t) for n, (_, t) in FIXTURES.items()])
def test_classifier_on_fixtures(name, tag):
    assert classifier.classify(parse_actions_log(fixture_log(name)).excerpt) == tag


@pytest.mark.parametrize(
    "log, tag",
    [
        ("ERROR: Could not find a version that satisfies the requirement foo==9.9", "dependency_error"),
        ("ERR_PNPM_OUTDATED_LOCKFILE Cannot install with frozen-lockfile", "dependency_error"),
        ("FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory", "out_of_memory"),
        ("src/app.py:3:1: F401 [*] `os` imported but unused\nFound 1 error.\nruff check failed", "lint_type_error"),
        ("Tests: 2 failed, 10 passed, 12 total", "test_failure"),
        # pytest-pretty summary: no "failed, " but a failures table full of AssertionError.
        ("Summary of Failures\n| tests/t.py | test_x | AssertionError |\nResults (12.1s):\n   10 failed", "test_failure"),
        ("app/models.py:12: error: Incompatible types\nFound 3 errors in 2 files (checked 40 source files)", "lint_type_error"),
        ("##[group]Run uv run ruff check .\nsrc/a.py:1:8: F401 `os` imported but unused", "lint_type_error"),
        ("Would reformat: src/app.py\n1 file would reformat", "lint_type_error"),
        ("+ ruff format httpx tests --diff\nerror: Failed to parse httpx/_client.py:423:13", "lint_type_error"),
        ("+ coverage report --fail-under=100\nCoverage failure: total of 99 is less than fail-under=100", "test_failure"),
        # Found by the held-out benchmark (Dependabot, Vitest, pytest-xdist).
        ("| security_update_not_possible | {\n##[error]Dependabot encountered an error performing the update",
         "dependency_error"),
        ("⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯\n FAIL  serve  playground/csp/__tests__/csp.spec.ts", "test_failure"),
        ("Vitest caught 1 unhandled error during the test run.\n Test Files  80 passed (80)", "test_failure"),
        ("[gw0] [ 65%] PASSED tests/a.py::test_ok\n##[error]test_installer_extras[True]\n"
         "##[error]Process completed with exit code 1.", "test_failure"),
    ],
)
def test_classifier_real_ci_categories(log, tag):
    assert classifier.classify(log) == tag


def test_rule_order_specific_before_generic():
    # A pytest failure contains AssertionError (flaky_test) but is a test_failure.
    assert classifier.classify("E AssertionError\nFAILED tests/test_x.py::test_y") == "test_failure"
    # ERESOLVE output also says "build failed" further down: still a dependency error.
    assert classifier.classify("npm ERR! code ERESOLVE\nbuild failed") == "dependency_error"
    # A timed-out job that was running tests is a timeout.
    assert classifier.classify("1 failed, 2 passed\nhas exceeded the maximum execution time") == "timeout"
    # A gate job that only lists other jobs' names is not a lint failure.
    assert classifier.classify("x test-mypy -> success\nx lint -> failure [required]") == "unknown"


def test_classifier_order_is_rule_order(tmp_path):
    rules = tmp_path / "r.yaml"
    rules.write_text("rules:\n  - tag: first\n    patterns: ['boom']\n  - tag: second\n    patterns: ['boom']\n")
    assert LogClassifier(str(rules)).classify("boom") == "first"


# ── redact ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "secret",
    [
        "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
        "github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz",
        "AKIAIOSFODNN7EXAMPLE",
        "sk-proj-abcdefghijklmnop1234",
        "gsk_abcdefghijklmnopqrstuvwxyz012345",
        "xoxb-1234567890-abcdefghij",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
    ],
)
def test_redact_known_token_formats(secret):
    out = redact(f"using {secret} now")
    assert secret not in out and MASK in out


@pytest.mark.parametrize(
    "line, leaked",
    [
        ("mysql -u root password=hunter2 -h db", "hunter2"),
        ("DB_PASSWORD: 's3cr3t!'", "s3cr3t!"),
        ("export API_KEY=abc123def", "abc123def"),
        ("client_secret = xyz789", "xyz789"),
        ("Authorization: Bearer abc.def.ghi", "abc.def.ghi"),
        ("git clone https://deploy:p4ss@github.com/octo/x.git", "p4ss"),
    ],
)
def test_redact_key_value_pairs(line, leaked):
    assert leaked not in redact(line)


def test_redact_private_key_block():
    pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"
    assert "MIIE" not in redact(f"key:\n{pem}\ndone")


def test_redact_leaves_ordinary_log_alone():
    line = "FAILED tests/test_api.py::test_list - AssertionError: assert 7 == 10"
    assert redact(line) == line
    assert redact("token: ***") == "token: ***"   # already masked by GitHub
    assert redact("") == ""
