"""
Priority Calculator for CI/CD Job Scheduling

Assigns a deterministic priority score (0-100) to each git push based on:
  1. Branch Type   — production branches build first (max +40)
  2. Repo Criticality — core services outweigh experiments (max +25)
  3. Change Size   — larger diffs carry more risk (max +15)
  4. Failure Streak — repeatedly failing branches need fast feedback (max +15)

Higher score = higher priority = dequeued first.
"""

import re
from typing import Optional


# ── Repository Configuration ──────────────────────────────────────────────────
# Maps repo names to their language, criticality tier, and available branches.

REPO_CONFIG = {
    "Repo1": {
        "language": "python",
        "criticality": "critical",
        "branches": ["main", "develop", "feature/repo1-ci"],
    },
    "Repo2": {
        "language": "javascript",
        "criticality": "standard",
        "branches": ["main", "develop", "feature/repo2-ci"],
    },
    "Repo3": {
        "language": "go",
        "criticality": "low",
        "branches": ["main", "develop", "feature/repo3-ci"],
    },
}


# ── Scoring Tables ────────────────────────────────────────────────────────────

BRANCH_SCORES = {
    "main": 40,
    "master": 40,
    "release": 30,   # matched via prefix
    "develop": 20,
    "feature": 10,   # matched via prefix
    "hotfix": 35,    # matched via prefix
}

CRITICALITY_SCORES = {
    "critical": 25,
    "standard": 15,
    "low": 5,
}


class PriorityCalculator:
    """Computes a deterministic priority score for a CI/CD job."""

    @staticmethod
    def _branch_score(branch: str) -> int:
        """Score based on the branch name / type.

        Exact matches take precedence, then prefix-based matching is tried.
        """
        branch_lower = branch.lower().strip()

        # Exact match first
        if branch_lower in BRANCH_SCORES:
            return BRANCH_SCORES[branch_lower]

        # Prefix match (e.g. "release/v2.0" → "release")
        for prefix, score in BRANCH_SCORES.items():
            if branch_lower.startswith(prefix + "/") or branch_lower.startswith(prefix + "-"):
                return score

        # Unknown branch type gets minimal score
        return 5

    @staticmethod
    def _criticality_score(repo_name: str) -> int:
        """Score based on the repository's criticality tier."""
        config = REPO_CONFIG.get(repo_name)
        if config:
            return CRITICALITY_SCORES.get(config["criticality"], 5)
        return 10  # unknown repos get a mid-range default

    @staticmethod
    def _change_size_score(files_changed: int) -> int:
        """Score based on the number of files modified in the push.

        Larger changesets are riskier and deserve faster feedback.
        """
        if files_changed > 50:
            return 15   # Large change
        elif files_changed > 10:
            return 10   # Medium change
        else:
            return 5    # Small change

    @staticmethod
    def _failure_streak_score(consecutive_failures: int) -> int:
        """Score based on how many times this branch has failed consecutively.

        Capped at +15 (3 consecutive failures).
        """
        return min(consecutive_failures * 5, 15)

    @classmethod
    def calculate(
        cls,
        repo_name: str,
        branch: str,
        files_changed: int = 1,
        consecutive_failures: int = 0,
    ) -> int:
        """Compute the final priority score (0-100).

        Parameters
        ----------
        repo_name : str
            Name of the repository (e.g. "Repo1").
        branch : str
            Branch that was pushed to (e.g. "main", "feature/dark-mode").
        files_changed : int
            Number of files modified in the push.
        consecutive_failures : int
            How many times this repo+branch combination has failed in a row.

        Returns
        -------
        int
            Priority score between 0 and 100.
        """
        score = (
            cls._branch_score(branch)
            + cls._criticality_score(repo_name)
            + cls._change_size_score(files_changed)
            + cls._failure_streak_score(consecutive_failures)
        )
        return min(score, 100)

    @classmethod
    def describe(cls, repo_name: str, branch: str, files_changed: int = 1, consecutive_failures: int = 0) -> dict:
        """Return a breakdown of the priority score for debugging / display."""
        return {
            "branch_score": cls._branch_score(branch),
            "criticality_score": cls._criticality_score(repo_name),
            "change_size_score": cls._change_size_score(files_changed),
            "failure_streak_score": cls._failure_streak_score(consecutive_failures),
            "total": cls.calculate(repo_name, branch, files_changed, consecutive_failures),
        }


# Module-level convenience
priority_calculator = PriorityCalculator()
