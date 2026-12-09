import re

def strip_ansi_and_timestamps(log_content: str) -> str:
    # Strip ANSI escape codes
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    clean_log = ansi_escape.sub('', log_content)
    
    # Strip common timestamps (e.g., [2023-01-01T12:00:00Z] or 2023-01-01 12:00:00)
    timestamp_pattern = re.compile(r'\[?\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\]?\s*')
    clean_log = timestamp_pattern.sub('', clean_log)
    
    return clean_log

def extract_error_block(clean_log: str, lines_context: int = 5) -> str:
    lines = clean_log.splitlines()
    error_keywords = ["error", "exception", "failed", "traceback"]
    
    for i, line in enumerate(lines):
        if any(keyword in line.lower() for keyword in error_keywords):
            start = max(0, i - lines_context)
            end = min(len(lines), i + lines_context + 1)
            return "\n".join(lines[start:end])
    return clean_log[-500:] # Default to last 500 characters if no error found


# ── Real GitHub Actions logs ──────────────────────────────────────────────────
#
# A raw job log looks like:
#   <BOM>2026-12-09T06:35:31.1234567Z ##[group]Run pytest -q
#   2026-12-09T06:35:31.1234567Z \x1b[36;1mpytest -q\x1b[0m
#   2026-12-09T06:35:40.0000000Z ##[error]Process completed with exit code 1.
#
# Every `run:` or `uses:` step opens with a `##[group]Run <command>` line, so
# those markers split the log into steps. Anything before the first marker is
# the "Set up job" step.

from dataclasses import dataclass, field
from typing import List, Optional

MAX_EXCERPT_BYTES = 8 * 1024
CONTEXT_LINES = 30
STEP_HEAD_LINES = 12   # tools often print the real cause first (npm ci), long before ##[error]
KEY_LINES = 15         # failure-looking lines kept from the omitted middle of a long step

# "ruff....Failed" (pre-commit), "FAILED tests/x.py", "error: ...", "npm ERR!"
_KEY_LINE = re.compile(r'(\.\.\.Failed\b|\bFAILED\b|\berror\b|\bERR!|\bfailed\b)', re.IGNORECASE)

_ANSI = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
_ACTIONS_TIMESTAMP = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ?')
_STEP_MARKER = "##[group]Run "
_ERROR_MARKER = "##[error]"


@dataclass
class ActionsLogStep:
    name: str
    start: int            # index into cleaned lines
    end: int              # exclusive


@dataclass
class ActionsLogParse:
    failed_step: Optional[str]
    excerpt: str
    error_lines: List[str] = field(default_factory=list)
    steps: List[ActionsLogStep] = field(default_factory=list)


def clean_actions_log(text: str) -> List[str]:
    """Strip BOMs, ANSI codes and the leading per-line timestamp."""
    lines = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.replace("\ufeff", "")
        line = _ACTIONS_TIMESTAMP.sub("", line, count=1)
        line = _ANSI.sub("", line)
        lines.append(line)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def split_actions_steps(lines: List[str]) -> List[ActionsLogStep]:
    steps: List[ActionsLogStep] = []
    current = ActionsLogStep(name="Set up job", start=0, end=0)
    for i, line in enumerate(lines):
        if line.startswith(_STEP_MARKER):
            current.end = i
            if current.end > current.start or steps:
                steps.append(current)
            current = ActionsLogStep(name=line[len(_STEP_MARKER):].strip(), start=i, end=i)
    current.end = len(lines)
    steps.append(current)
    return [s for s in steps if s.end > s.start]


def _truncate_utf8(text: str, max_bytes: int) -> str:
    data = text.encode("utf-8")
    if len(data) <= max_bytes:
        return text
    return data[:max_bytes].decode("utf-8", errors="ignore")


def _bounded_excerpt(
    context: List[str], errors: List[str], max_bytes: int, head: Optional[List[str]] = None
) -> str:
    """Join head + context + error lines within max_bytes.

    Drops the oldest context lines first, then the step head, and only then
    truncates, so the error lines are the last thing to go.
    """
    def size(ls: List[str]) -> int:
        return len("\n".join(ls).encode("utf-8"))

    head = list(head or [])
    context = list(context)
    while context and size(head + context + errors) > max_bytes:
        context.pop(0)
    while head and size(head + context + errors) > max_bytes:
        head.pop()
    return _truncate_utf8("\n".join(head + context + errors), max_bytes)


def parse_actions_log(
    text: str,
    context_lines: int = CONTEXT_LINES,
    max_bytes: int = MAX_EXCERPT_BYTES,
    head_lines: int = STEP_HEAD_LINES,
) -> ActionsLogParse:
    """Find the failed step of a GitHub Actions job log and cut an excerpt.

    The excerpt is up to `context_lines` lines before the first `##[error]`
    line (never reaching back past the start of its step), then every
    `##[error]` line after it, at most `max_bytes` bytes in total. If the
    failed step started before that window, its first `head_lines` lines are
    kept too, followed by an "omitted" marker: tools such as `npm ci` print
    the real cause first and a long usage text after it. Without any
    `##[error]` line it falls back to the tail of the log.
    """
    lines = clean_actions_log(text)
    steps = split_actions_steps(lines)
    error_idx = [i for i, line in enumerate(lines) if _ERROR_MARKER in line]

    if not error_idx:
        tail = [l for l in lines[-context_lines:] if l != "##[endgroup]"]
        return ActionsLogParse(
            failed_step=None,
            excerpt=_bounded_excerpt(tail, [], max_bytes),
            steps=steps,
        )

    first = error_idx[0]
    step = next((s for s in steps if s.start <= first < s.end), None)
    step_start = step.start if step else 0
    context_start = max(step_start, first - context_lines)
    context = [l for l in lines[context_start:first] if l != "##[endgroup]"]
    head: List[str] = []
    if step and head_lines > 0 and context_start > step_start:
        head_end = min(step_start + head_lines, context_start)
        head = [l for l in lines[step_start:head_end] if l != "##[endgroup]"]
        middle = lines[head_end:context_start]
        key = [l for l in middle if _KEY_LINE.search(l)][:KEY_LINES]
        if middle:
            head.append(f"[... {len(middle)} lines omitted"
                        + (f"; {len(key)} failure-looking line(s) kept:" if key else "")
                        + " ...]")
            head.extend(key)
            if key:
                head.append("[...]")
    seen = set()
    errors: List[str] = []
    for i in error_idx:
        if lines[i] not in seen:
            seen.add(lines[i])
            errors.append(lines[i])

    return ActionsLogParse(
        failed_step=step.name if step else None,
        excerpt=_bounded_excerpt(context, errors, max_bytes, head),
        error_lines=errors,
        steps=steps,
    )
