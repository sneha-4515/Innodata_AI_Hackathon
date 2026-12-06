"""Isolated baseline (nop) and oracle validation + git diff patch generation."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import RepoContext, SynthesizedTask, ValidationResult


def compute_reward(
    feature_passed: int,
    feature_total: int,
    regression_failed: int,
) -> float:
    """Compute Harbor reward per hackathon rules:
    - Any regression failure -> 0.0
    - All feature tests pass -> 1.0
    - Otherwise -> share of passing feature tests
    """
    if regression_failed > 0 or feature_total == 0:
        return 0.0
    if feature_passed == feature_total:
        return 1.0
    return round(feature_passed / feature_total, 4)


def _parse_junit_xml(xml_path: Path) -> tuple[int, int, list[str]]:
    """Return (passed_count, failed_or_error_count, failure_messages)."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    passed = 0
    failed = 0
    messages: list[str] = []

    for tc in root.iter("testcase"):
        failure = tc.find("failure")
        error = tc.find("error")
        skipped = tc.find("skipped")
        if failure is not None or error is not None:
            failed += 1
            node = failure if failure is not None else error
            msg = (node.attrib.get("message", "") + "\n" + (node.text or ""))[:600]
            messages.append(f"{tc.attrib.get('classname')}::{tc.attrib.get('name')}: {msg}")
        elif skipped is not None:
            continue
        else:
            passed += 1
    return passed, failed, messages


def _run_pytest_isolated(
    work_repo: Path,
    args: list[str],
    junit_path: Path,
    python_exe: str,
) -> tuple[int, int, list[str]]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(work_repo / "src")
    proc = subprocess.run(
        [python_exe, "-m", "pytest", *args, f"--junitxml={junit_path}", "-q"],
        cwd=str(work_repo),
        env=env,
        capture_output=True,
        text=True,
    )
    if not junit_path.exists():
        detail = (proc.stdout + "\n" + proc.stderr).strip()[-1500:]
        return 0, 1, [f"pytest failed (rc={proc.returncode}) without JUnit XML:\n{detail}"]
    return _parse_junit_xml(junit_path)


def generate_patch(repo: RepoContext, task: SynthesizedTask) -> str:
    """Create a clean unified git diff patch for the synthesized edits."""
    with tempfile.TemporaryDirectory(prefix="click_patch_") as tmp:
        work_repo = Path(tmp) / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", repo.repo_path, str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        for edit in task.edits:
            target = work_repo / edit.rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(edit.content, encoding="utf-8", newline="\n")
            subprocess.run(
                ["git", "-C", str(work_repo), "add", edit.rel_path],
                check=True,
                capture_output=True,
                text=True,
            )
        diff = subprocess.run(
            ["git", "-C", str(work_repo), "diff", "--cached", "--binary"],
            check=True,
            capture_output=True,
            text=True,
        )
        if not diff.stdout.strip():
            raise ValueError("Generated patch is empty; no changes detected.")
        return diff.stdout


def validate_task(
    repo: RepoContext,
    task: SynthesizedTask,
    patch_text: str,
    python_exe: str | None = None,
    repair_attempts: int = 0,
    check_nop_regression: bool = True,
) -> ValidationResult:
    """Run isolated nop and oracle validation checks against the task."""
    exe = python_exe or sys.executable
    slug = task.proposal.slug
    errors: list[str] = []

    with tempfile.TemporaryDirectory(prefix=f"click_val_{slug}_") as tmp:
        tmp_dir = Path(tmp)
        work_repo = tmp_dir / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", repo.repo_path, str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )

        # Write new feature test file
        test_file = work_repo / task.test_file_rel_path
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(task.test_file_content, encoding="utf-8", newline="\n")

        # 1. Baseline (nop) check
        nop_feat_p, nop_feat_f, nop_feat_msgs = _run_pytest_isolated(
            work_repo, [task.test_file_rel_path], tmp_dir / "nop_feat.xml", exe
        )
        if check_nop_regression:
            _, nop_reg_f, nop_reg_msgs = _run_pytest_isolated(
                work_repo, ["tests", f"--ignore={task.test_file_rel_path}"], tmp_dir / "nop_reg.xml", exe
            )
        else:
            nop_reg_f, nop_reg_msgs = 0, []
        nop_reward = compute_reward(nop_feat_p, nop_feat_p + nop_feat_f, nop_reg_f)

        if nop_feat_p > 0:
            errors.append(
                f"Baseline (nop) had {nop_feat_p} passing feature tests (expected 0). "
                "All new feature tests must fail on unmodified Click."
            )
        if nop_reg_f > 0:
            errors.append(
                f"Baseline (nop) had {nop_reg_f} regression failures:\n" + "\n".join(nop_reg_msgs[:3])
            )

        # 2. Oracle check: apply patch
        patch_file = tmp_dir / "feature.patch"
        patch_file.write_text(patch_text, encoding="utf-8", newline="\n")
        apply_proc = subprocess.run(
            ["git", "-C", str(work_repo), "apply", "--whitespace=nowarn", str(patch_file)],
            capture_output=True,
            text=True,
        )
        if apply_proc.returncode != 0:
            return ValidationResult(
                task_slug=slug,
                nop_reward=nop_reward,
                nop_feature_passed=nop_feat_p,
                nop_feature_failed=nop_feat_f,
                nop_regression_failed=nop_reg_f,
                repair_attempts=repair_attempts,
                valid=False,
                error_message=f"git apply failed: {apply_proc.stderr}",
            )

        ora_feat_p, ora_feat_f, ora_feat_msgs = _run_pytest_isolated(
            work_repo, [task.test_file_rel_path], tmp_dir / "ora_feat.xml", exe
        )
        _, ora_reg_f, ora_reg_msgs = _run_pytest_isolated(
            work_repo, ["tests", f"--ignore={task.test_file_rel_path}"], tmp_dir / "ora_reg.xml", exe
        )
        oracle_reward = compute_reward(ora_feat_p, ora_feat_p + ora_feat_f, ora_reg_f)

        if ora_feat_f > 0:
            errors.append(
                f"Oracle had {ora_feat_f} failing feature tests:\n" + "\n".join(ora_feat_msgs[:5])
            )
        if ora_reg_f > 0:
            errors.append(
                f"Oracle had {ora_reg_f} regression failures:\n" + "\n".join(ora_reg_msgs[:5])
            )

        is_valid = (
            nop_reward == 0.0
            and nop_feat_p == 0
            and nop_reg_f == 0
            and oracle_reward == 1.0
            and ora_feat_f == 0
            and ora_reg_f == 0
        )

        return ValidationResult(
            task_slug=slug,
            nop_reward=nop_reward,
            nop_feature_passed=nop_feat_p,
            nop_feature_failed=nop_feat_f,
            nop_regression_failed=nop_reg_f,
            oracle_reward=oracle_reward,
            oracle_feature_passed=ora_feat_p,
            oracle_feature_failed=ora_feat_f,
            oracle_regression_failed=ora_reg_f,
            repair_attempts=repair_attempts,
            valid=is_valid,
            error_message="\n".join(errors),
        )
