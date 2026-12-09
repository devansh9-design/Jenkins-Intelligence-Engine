"""Mask secrets in log text before it leaves the process (LLM prompts, exports).

GitHub already masks registered secrets as `***`, but logs still leak things
that were never registered: tokens echoed by scripts, URLs with credentials,
`password=...` in a command line. This is a best-effort pattern list; it
prefers false positives (masking a harmless value) over leaks.
"""

import re
from typing import List, Pattern, Tuple

MASK = "[REDACTED]"

# (pattern, replacement). Order matters: specific token formats first, then
# generic key=value, so a GitHub token in `token=ghp_...` is masked once.
_RULES: List[Tuple[Pattern[str], str]] = [
    # PEM private keys (whole block)
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), MASK),
    # GitHub tokens: classic, fine-grained, OAuth, app, refresh
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), MASK),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), MASK),
    # Cloud / SaaS keys
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), MASK),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"), MASK),
    (re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"), MASK),
    (re.compile(r"\bgsk_[A-Za-z0-9]{20,}"), MASK),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), MASK),
    (re.compile(r"\bnpm_[A-Za-z0-9]{30,}"), MASK),
    # JWTs
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), MASK),
    # Authorization headers
    (re.compile(r"(?i)(authorization\s*[:=]\s*(?:bearer|token|basic)\s+)[^\s'\"]+"), r"\1" + MASK),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9\-._~+/]{16,}=*"), r"\1" + MASK),
    # Credentials inside URLs: scheme://user:pass@host
    (re.compile(r"([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@", re.I), r"\1" + MASK + "@"),
    # key=value / key: value where the key name looks secret
    (
        re.compile(
            r"(?i)\b([A-Za-z0-9_.\-]*(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret)[A-Za-z0-9_.\-]*)"
            r"(\s*[=:]\s*)([\"']?)(?!\*\*\*)(?!\[REDACTED\])([^\s\"'&,;]+)"
        ),
        r"\1\2\3" + MASK,
    ),
]


def redact(text: str) -> str:
    """Return `text` with anything that looks like a secret replaced by [REDACTED]."""
    if not text:
        return text
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text
