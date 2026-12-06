"""Unit tests for the Click Coding Task Factory pipeline."""

from __future__ import annotations

from pathlib import Path

from harbor.models.task.config import TaskConfig

from task_factory.analyzer import analyze_repository
from task_factory.validator import compute_reward
from task_factory.mutator import _extract_added_lines


def test_compute_reward_rules():
    # Any regression failure forces 0.0 even if all feature tests pass
    assert compute_reward(feature_passed=5, feature_total=5, regression_failed=1) == 0.0
    # All feature tests pass and 0 regression failures -> 1.0
    assert compute_reward(feature_passed=5, feature_total=5, regression_failed=0) == 1.0
    # Partial feature pass -> fractional share
    assert compute_reward(feature_passed=2, feature_total=5, regression_failed=0) == 0.4
    # Zero feature tests -> 0.0
    assert compute_reward(feature_passed=0, feature_total=0, regression_failed=0) == 0.0


def test_extract_added_lines_ignores_comments_and_headers():
    patch = (
        "diff --git a/src/click/types.py b/src/click/types.py\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -1,2 +1,5 @@\n"
        "+# comment\n"
        "+if x == 1:\n"
        "+    return True\n"
    )
    added = _extract_added_lines(patch)
    assert "src/click/types.py" in added
    assert "if x == 1:" in added["src/click/types.py"]
    assert "    return True" in added["src/click/types.py"]
    assert "# comment" not in added["src/click/types.py"]


def test_analyzer_on_clean_click_repo():
    repo_path = Path("repos/click")
    if not repo_path.exists():
        return
    ctx = analyze_repository(repo_path)
    assert ctx.repo_name == "pallets/click"
    assert len(ctx.base_commit) == 40
    assert len(ctx.modules) >= 15
    assert len(ctx.pass_to_pass_tests) > 2000


def test_packaged_task_harbor_schema_valid():
    task_toml = Path("tasks/regex-param-type/task.toml")
    if not task_toml.exists():
        return
    cfg = TaskConfig.model_validate_toml(task_toml.read_text(encoding="utf-8"))
    assert cfg.schema_version == "1.4"
    assert len(cfg.metadata["base_commit"]) == 40
    assert cfg.metadata["repo"] == "pallets/click"
