"""Harbor verifier script: runs feature + regression tests and writes reward.txt."""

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

    (logs_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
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
