"""Generate realistic GitHub Actions job logs for backend/tests/fixtures.

Each line gets the 7-digit-fraction timestamp prefix GitHub uses, the file
starts with a UTF-8 BOM, and command echoes carry the ANSI colour codes the
runner emits.
"""
import sys
from pathlib import Path

ESC = "\x1b"
BOM = "﻿"

SETUP = [
    "Current runner version: '2.321.0'",
    "##[group]Runner Image Provisioner",
    "Hosted Compute Agent",
    "Version: 20241211.1",
    "##[endgroup]",
    "##[group]Operating System",
    "Ubuntu",
    "24.04.1",
    "LTS",
    "##[endgroup]",
    "##[group]GITHUB_TOKEN Permissions",
    "Contents: read",
    "Metadata: read",
    "##[endgroup]",
    "Secret source: Actions",
    "Prepare workflow directory",
    "Prepare all required actions",
    "Getting action download info",
    "Download action repository 'actions/checkout@v4' (SHA:11bd71901bbe5b1630ceea73d27597364c9af683)",
    "Complete job name: build",
    "##[group]Run actions/checkout@v4",
    "with:",
    "  repository: octo/demo",
    "  token: ***",
    "##[endgroup]",
    "Syncing repository: octo/demo",
    "##[group]Getting Git version info",
    "git version 2.47.1",
    "##[endgroup]",
    "Fetching the repository",
    "HEAD is now at 3f2a9c1 Add pagination",
]


def run_step(cmd, extra=()):
    return [
        f"##[group]Run {cmd}",
        f"{ESC}[36;1m{cmd}{ESC}[0m",
        "shell: /usr/bin/bash -e {0}",
        *extra,
        "##[endgroup]",
    ]


PYTEST = SETUP + [
    "##[group]Run actions/setup-python@v5",
    "with:",
    "  python-version: 3.12",
    "##[endgroup]",
    "Successfully set up CPython (3.12.8)",
] + run_step("pip install -r requirements.txt") + [
    "Collecting fastapi (from -r requirements.txt (line 1))",
    "Collecting ruff (from -r requirements.txt (line 9))",
    "Successfully installed fastapi-0.115.6 ruff-0.8.4",
] + run_step("pytest -q", ["env:", "  DATABASE_URL: sqlite:///test.db", "  API_TOKEN: ghp_abcdefghijklmnopqrstuvwxyz0123456789"]) + [
    f"{ESC}[1m============================= test session starts =============================={ESC}[0m",
    "platform linux -- Python 3.12.8, pytest-8.3.4, pluggy-1.5.0",
    "rootdir: /home/runner/work/demo/demo",
    "collected 42 items",
    "",
    f"tests/test_api.py {ESC}[32m.......{ESC}[0m{ESC}[31mF{ESC}[0m{ESC}[32m...{ESC}[0m",
    f"tests/test_models.py {ESC}[32m...............................{ESC}[0m",
    "",
    "=================================== FAILURES ===================================",
    "____________________________ test_list_pagination _____________________________",
    "",
    "    def test_list_pagination(client):",
    "        r = client.get('/items?page=2&size=10')",
    ">       assert len(r.json()) == 10",
    "E       AssertionError: assert 7 == 10",
    "E        +  where 7 = len([...])",
    "",
    "tests/test_api.py:58: AssertionError",
    "=========================== short test summary info ============================",
    "FAILED tests/test_api.py::test_list_pagination - AssertionError: assert 7 == 10",
    f"{ESC}[31m========================= {ESC}[1m1 failed{ESC}[0m, {ESC}[32m41 passed{ESC}[0m{ESC}[31m in 3.21s{ESC}[0m =========================",
    "##[error]Process completed with exit code 1.",
    "Post job cleanup.",
    "Cleaning up orphan processes",
]

NPM = SETUP + [
    "##[group]Run actions/setup-node@v4",
    "with:",
    "  node-version: 20",
    "##[endgroup]",
    "Found in cache @ /opt/hostedtoolcache/node/20.18.1/x64",
] + run_step("npm install") + [
    "npm ERR! code ERESOLVE",
    "npm ERR! ERESOLVE unable to resolve dependency tree",
    "npm ERR! ",
    "npm ERR! While resolving: web@0.1.0",
    "npm ERR! Found: react@19.0.0",
    "npm ERR! node_modules/react",
    "npm ERR!   react@\"^19.0.0\" from the root project",
    "npm ERR! ",
    "npm ERR! Could not resolve dependency:",
    "npm ERR! peer react@\"^16.8.0 || ^17.0.0 || ^18.0.0\" from react-beautiful-dnd@13.1.1",
    "npm ERR! node_modules/react-beautiful-dnd",
    "npm ERR!   react-beautiful-dnd@\"^13.1.1\" from the root project",
    "npm ERR! ",
    "npm ERR! Fix the upstream dependency conflict, or retry",
    "npm ERR! this command with --force or --legacy-peer-deps",
    "npm ERR! to accept an incorrect (and potentially broken) dependency resolution.",
    "npm ERR! ",
    "npm ERR! A complete log of this run can be found in: /home/runner/.npm/_logs/2024-12-12T10_01_02_123Z-debug-0.log",
    "##[error]Process completed with exit code 1.",
    "Post job cleanup.",
]

TSC = SETUP + [
    "##[group]Run actions/setup-node@v4",
    "with:",
    "  node-version: 20",
    "##[endgroup]",
] + run_step("npm ci") + [
    "added 312 packages, and audited 313 packages in 9s",
    "found 0 vulnerabilities",
] + run_step("npm run build") + [
    "",
    "> web@0.1.0 build",
    "> tsc -b && vite build",
    "",
    "##[error]src/components/Table.tsx(14,7): error TS2322: Type 'string' is not assignable to type 'number'.",
    "##[error]src/api/client.ts(31,18): error TS2339: Property 'items' does not exist on type 'Response'.",
    "",
    "Found 2 errors in 2 files.",
    "",
    "Errors  Files",
    "     1  src/api/client.ts:31",
    "     1  src/components/Table.tsx:14",
    "##[error]Process completed with exit code 2.",
    "Post job cleanup.",
]

TIMEOUT = SETUP + run_step("./scripts/integration.sh") + [
    "Starting docker compose stack...",
    "Waiting for postgres to become healthy...",
    "Waiting for postgres to become healthy...",
    "Waiting for postgres to become healthy...",
    "##[error]The job running on runner GitHub Actions 7 has exceeded the maximum execution time of 10 minutes.",
    "##[error]The operation was canceled.",
    "Post job cleanup.",
]


def write(path: Path, lines):
    seconds = 0
    out = []
    for line in lines:
        seconds += 1
        ts = f"2026-12-09T06:{30 + seconds // 60:02d}:{seconds % 60:02d}.{1234567 + seconds:07d}Z"
        out.append(f"{ts} {line}")
    path.write_text(BOM + "\n".join(out) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    write(target / "pytest_failure.log", PYTEST)
    write(target / "npm_eresolve.log", NPM)
    write(target / "typescript_error.log", TSC)
    write(target / "job_timeout.log", TIMEOUT)
    print("wrote", sorted(p.name for p in target.iterdir()))
