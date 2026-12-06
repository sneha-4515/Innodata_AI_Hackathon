"""Harbor 0.25.x task package generator and schema validator."""

from __future__ import annotations

import json
from pathlib import Path

import tomli_w
from harbor.models.task.config import TaskConfig

from .models import RepoContext, SynthesizedTask

_VERIFY_REWARD_PY = '''"""Harbor verifier script: runs feature + regression tests and writes reward.txt."""

from __future__ import annotations

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_junit(xml_path: Path) -> tuple[int, int, list[str]]:
    if not xml_path.exists():
        return 0, 1, [f"Missing JUnit XML: {xml_path}"]
    tree = ET.parse(xml_path)
    root = tree.getroot()
    passed = 0
    failed = 0
    failures: list[str] = []
    for tc in root.iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            failed += 1
            failures.append(f"{tc.attrib.get('classname')}::{tc.attrib.get('name')}")
        elif tc.find("skipped") is not None:
            continue
        else:
            passed += 1
    return passed, failed, failures


def main() -> int:
    tests_dir = Path("/tests")
    logs_dir = Path("/logs/verifier")
    logs_dir.mkdir(parents=True, exist_ok=True)

    fail_to_pass = json.loads((tests_dir / "fail_to_pass.json").read_text(encoding="utf-8"))
    pass_to_pass = json.loads((tests_dir / "pass_to_pass.json").read_text(encoding="utf-8"))

    feature_test_rel = fail_to_pass["test_file"]
    feature_junit = logs_dir / "feature_junit.xml"
    reg_junit = logs_dir / "regression_junit.xml"

    subprocess.run(
        [sys.executable, "-m", "pytest", feature_test_rel, f"--junitxml={feature_junit}", "-q"],
        cwd="/app",
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests",
            f"--ignore={feature_test_rel}",
            f"--junitxml={reg_junit}",
            "-q",
        ],
        cwd="/app",
    )

    feat_passed, feat_failed, feat_failures = parse_junit(feature_junit)
    reg_passed, reg_failed, reg_failures = parse_junit(reg_junit)
    feat_total = feat_passed + feat_failed

    if reg_failed > 0 or feat_total == 0:
        reward = 0.0
    elif feat_passed == feat_total:
        reward = 1.0
    else:
        reward = round(feat_passed / feat_total, 4)

    (logs_dir / "reward.txt").write_text(f"{reward}\\n", encoding="utf-8")
    summary = {
        "reward": reward,
        "feature_passed": feat_passed,
        "feature_failed": feat_failed,
        "feature_total": feat_total,
        "feature_failures": feat_failures,
        "regression_passed": reg_passed,
        "regression_failed": reg_failed,
        "regression_expected_count": len(pass_to_pass.get("tests", [])),
        "regression_failures": reg_failures,
    }
    (logs_dir / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def package_harbor_task(
    output_root: Path,
    repo: RepoContext,
    task: SynthesizedTask,
    patch_text: str,
) -> Path:
    """Write a complete Harbor 0.25.x task package and validate its task.toml."""
    task_dir = output_root / task.proposal.slug
    env_dir = task_dir / "environment"
    sol_dir = task_dir / "solution"
    tests_dir = task_dir / "tests"
    for d in (env_dir, sol_dir, tests_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. instruction.md
    (task_dir / "instruction.md").write_text(
        task.instruction_md.rstrip() + "\n", encoding="utf-8", newline="\n"
    )

    # 2. environment/Dockerfile
    dockerfile = (
        "FROM python:3.12-slim\n\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends git less \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n\n"
        "WORKDIR /app\n\n"
        f"RUN git clone {repo.repo_url}.git /app \\\n"
        f"    && git checkout {repo.base_commit}\n\n"
        "RUN pip install --no-cache-dir -e . pytest\n"
    )
    (env_dir / "Dockerfile").write_text(dockerfile, encoding="utf-8", newline="\n")

    # 3. solution/feature.patch and solution/solve.sh
    (sol_dir / "feature.patch").write_text(patch_text, encoding="utf-8", newline="\n")
    solve_sh = (
        "#!/bin/bash\n"
        "set -euo pipefail\n\n"
        "cd /app\n"
        "git apply --whitespace=nowarn /solution/feature.patch\n"
    )
    (sol_dir / "solve.sh").write_text(solve_sh, encoding="utf-8", newline="\n")

    # 4. tests/
    test_filename = Path(task.test_file_rel_path).name
    (tests_dir / test_filename).write_text(
        task.test_file_content.rstrip() + "\n", encoding="utf-8", newline="\n"
    )
    (tests_dir / "fail_to_pass.json").write_text(
        json.dumps(
            {
                "test_file": task.test_file_rel_path,
                "tests": task.fail_to_pass_tests,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (tests_dir / "pass_to_pass.json").write_text(
        json.dumps(
            {
                "test_runner": repo.test_runner,
                "tests": repo.pass_to_pass_tests,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (tests_dir / "verify_reward.py").write_text(
        _VERIFY_REWARD_PY, encoding="utf-8", newline="\n"
    )
    test_sh = (
        "#!/bin/bash\n"
        "set -uo pipefail\n\n"
        "mkdir -p /logs/verifier\n"
        f"cp /tests/{test_filename} /app/{task.test_file_rel_path}\n"
        "cd /app\n"
        "python /tests/verify_reward.py\n"
    )
    (tests_dir / "test.sh").write_text(test_sh, encoding="utf-8", newline="\n")

    # 5. task.toml (validated against Harbor 0.25.0 TaskConfig)
    toml_dict = {
        "schema_version": "1.4",
        "metadata": {
            "title": task.proposal.title,
            "slug": task.proposal.slug,
            "category": "feature-development",
            "variation_axis": task.proposal.variation_axis,
            "repo": repo.repo_name,
            "repo_url": repo.repo_url,
            "base_commit": repo.base_commit,
            "tag": repo.tag_or_ref,
            "language": repo.language,
            "test_runner": repo.test_runner,
            "license": repo.license_name,
        },
        "verifier": {"timeout_sec": 300.0},
        "agent": {"timeout_sec": 600.0},
        "environment": {"build_timeout_sec": 600.0},
    }
    toml_str = tomli_w.dumps(toml_dict)
    TaskConfig.model_validate_toml(toml_str)
    (task_dir / "task.toml").write_text(toml_str, encoding="utf-8", newline="\n")

    return task_dir
