"""Local failure triage. Never send logs to an external model automatically."""

import re

from services.classifier import classifier
from services.parser import parse_actions_log
from services.redact import redact

ADVICE = {
    "timeout": "Compare the last active step with a passing run. Check stalled downloads and waits before increasing the timeout.",
    "out_of_memory": "Check peak memory and retry with fewer parallel workers. Inspect the largest build stage first.",
    "dependency_error": "Compare the manifest and lockfile against the last passing commit. Reproduce with a clean install and the same runtime.",
    "test_failure": "Run the first failing test in isolation. Compare the expected and actual values and check fixture changes.",
    "lint_type_error": "Run the same checker locally with the pinned version. Fix the first reported file and line, then run it again.",
    "env_issue": "Compare runtime versions and required environment variable names with a passing job. Keep values out of logs.",
    "flaky_test": "Repeat the failing test in isolation and in the suite. Check ordering and shared state before calling it flaky.",
    "syntax_error": "Inspect the first parser error and the preceding line. Verify the runner uses the expected language version.",
    "build_failure": "Rebuild the failed target from a clean checkout. Start with the first compiler error above the exit code.",
    "unknown": "Open the failed step on GitHub and compare its first error with the last passing run.",
}


def words(text):
    return set(re.findall(r"[a-z0-9_]+", text.lower()))


# Nearest labelled example by token overlap for wording variants missed by exact rules.
EXAMPLES = [(words(p), rule["tag"]) for rule in classifier.rules for p in rule["patterns"] if len(words(p)) >= 3]


def nearest(lines):
    best = (0.0, "unknown")
    for line in lines[:30]:
        tokens = words(line)
        for sample, tag in EXAMPLES:
            common = len(tokens & sample)
            if common >= 3:
                best = max(best, (common / len(tokens | sample), tag))
    return best[1] if best[0] >= 0.6 else "unknown"


def diagnose(text, conclusion):
    parsed = parse_actions_log(text)
    excerpt = redact(parsed.excerpt)
    signal = re.compile(
        r"FAILED tests/|AssertionError|ERESOLVE|could not resolve|error TS|##\[error\]|exception|timed out|out of memory|SyntaxError",
        re.IGNORECASE,
    )
    lines = [line[:350] for line in excerpt.splitlines() if signal.search(line)]
    lines.sort(key=lambda line: ("Process completed with exit code" in line, "FAILED tests/" not in line))
    lines = list(dict.fromkeys(lines))
    tag = "timeout" if conclusion == "timed_out" else classifier.classify(excerpt)
    method = "Local rules"
    if tag == "unknown":
        tag = nearest(lines or excerpt.splitlines())
        method = "Similar error" if tag != "unknown" else "No clear match"
    return {"category": tag, "method": method, "evidence": lines[:3], "fix": ADVICE.get(tag, ADVICE["unknown"])}
