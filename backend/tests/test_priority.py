import pytest

from services.priority import PriorityCalculator as P


@pytest.mark.parametrize(
    "branch, expected",
    [
        ("main", 40),
        ("master", 40),
        ("hotfix/login-crash", 35),
        ("release/v2.0", 30),
        ("develop", 20),
        ("feature/dark-mode", 10),
        ("FEATURE/Upper-Case", 10),
        ("experiment", 5),
    ],
)
def test_branch_score(branch, expected):
    assert P._branch_score(branch) == expected


def test_criticality_known_and_unknown_repos():
    assert P._criticality_score("Repo1") == 25  # critical
    assert P._criticality_score("Repo2") == 15  # standard
    assert P._criticality_score("Repo3") == 5   # low
    assert P._criticality_score("not-configured") == 10


@pytest.mark.parametrize("files, expected", [(1, 5), (10, 5), (11, 10), (50, 10), (51, 15)])
def test_change_size_boundaries(files, expected):
    assert P._change_size_score(files) == expected


def test_failure_streak_is_capped():
    assert [P._failure_streak_score(n) for n in range(5)] == [0, 5, 10, 15, 15]


def test_total_is_sum_of_parts():
    # main (40) + critical (25) + large change (15) + 2 failures (10)
    assert P.calculate("Repo1", "main", files_changed=80, consecutive_failures=2) == 90


def test_hotfix_on_critical_repo_beats_feature_branch():
    hotfix = P.calculate("Repo1", "hotfix/x", files_changed=3)
    feature = P.calculate("Repo1", "feature/x", files_changed=3)
    assert hotfix > feature


def test_score_never_exceeds_100():
    assert P.calculate("Repo1", "main", files_changed=500, consecutive_failures=50) <= 100


def test_describe_matches_calculate():
    d = P.describe("Repo2", "develop", files_changed=20, consecutive_failures=1)
    parts = d["branch_score"] + d["criticality_score"] + d["change_size_score"] + d["failure_streak_score"]
    assert d["total"] == min(parts, 100)
