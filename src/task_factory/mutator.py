"""Automated mutation testing to verify feature test suite sensitivity."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .models import MutantOutcome, MutationReport, RepoContext, SynthesizedTask

_MUTATION_RULES: list[tuple[str, str, str]] = [
    ("flip_eq_to_neq", r" == ", " != "),
    ("flip_neq_to_eq", r" != ", " == "),
    ("flip_true_to_false", r"\bTrue\b", "False"),
    ("flip_false_to_true", r"\bFalse\b", "True"),
    ("flip_is_none", r"\bis None\b", "is not None"),
    ("flip_is_not_none", r"\bis not None\b", "is None"),
    ("flip_gt_to_lt", r" > ", " < "),
    ("flip_lt_to_gt", r" < ", " > "),
    ("flip_and_to_or", r" and ", " or "),
    ("flip_in_to_not_in", r" in ", " not in "),
    ("negate_if_not", r"^(\s*)if\s+not\s+(.+):$", r"\1if \2:"),
    ("negate_if", r"^(\s*)if\s+(?!not\b)(.+):$", r"\1if not (\2):"),
    ("disable_raise", r"^(\s*)raise\s+.+$", r"\1pass"),
    ("disable_self_fail", r"^(\s*)self\.fail\(.+\)$", r"\1return value"),
    ("nullify_return", r"^(\s*)return\s+(?!None\b).+$", r"\1return None"),
]


def _extract_added_lines(patch_text: str) -> dict[str, set[str]]:
    """Extract added code lines per file from a unified diff."""
    added: dict[str, set[str]] = {}
    current_file: str | None = None
    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            added.setdefault(current_file, set())
        elif current_file and line.startswith("+") and not line.startswith("+++"):
            stripped = line[1:].strip()
            if stripped and not stripped.startswith("#") and not stripped.startswith('"""'):
                added[current_file].add(line[1:])
    return added


def run_mutation_testing(
    repo: RepoContext,
    task: SynthesizedTask,
    patch_text: str,
    max_mutants: int = 8,
    python_exe: str | None = None,
) -> MutationReport:
    """Apply deliberate mutations to newly added/modified lines and verify tests kill them."""
    exe = python_exe or sys.executable
    added_by_file = _extract_added_lines(patch_text)
    outcomes: list[MutantOutcome] = []

    with tempfile.TemporaryDirectory(prefix=f"click_mut_{task.proposal.slug}_") as tmp:
        work_repo = Path(tmp) / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", repo.repo_path, str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        patch_file = Path(tmp) / "feature.patch"
        patch_file.write_text(patch_text, encoding="utf-8", newline="\n")
        subprocess.run(
            ["git", "-C", str(work_repo), "apply", "--whitespace=nowarn", str(patch_file)],
            check=True,
            capture_output=True,
            text=True,
        )
        test_file = work_repo / task.test_file_rel_path
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(task.test_file_content, encoding="utf-8", newline="\n")

        # Discover candidate mutations across added lines
        candidates: list[tuple[str, int, str, str, str]] = []
        for rel_path, target_lines in added_by_file.items():
            if not rel_path.endswith(".py") or not target_lines:
                continue
            full_path = work_repo / rel_path
            if not full_path.exists():
                continue
            lines = full_path.read_text(encoding="utf-8").splitlines()
            for idx, line in enumerate(lines, start=1):
                if line not in target_lines:
                    continue
                for rule_name, pattern, repl in _MUTATION_RULES:
                    if re.search(pattern, line):
                        mutated_line = re.sub(pattern, repl, line, count=1)
                        if mutated_line != line:
                            candidates.append((rel_path, idx, rule_name, line, mutated_line))
                            break
                if len(candidates) >= max_mutants:
                    break
            if len(candidates) >= max_mutants:
                break

        env = os.environ.copy()
        env["PYTHONPATH"] = str(work_repo / "src")

        for m_idx, (rel_path, line_no, rule_name, orig_line, mut_line) in enumerate(candidates, start=1):
            full_path = work_repo / rel_path
            lines = full_path.read_text(encoding="utf-8").splitlines()
            saved = lines[line_no - 1]
            lines[line_no - 1] = mut_line
            full_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

            proc = subprocess.run(
                [exe, "-m", "pytest", task.test_file_rel_path, "-q", "--tb=no"],
                cwd=str(work_repo),
                env=env,
                capture_output=True,
                text=True,
            )

            # Restore original line
            lines[line_no - 1] = saved
            full_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

            killed = proc.returncode != 0
            fail_count = 0
            m = re.search(r"(\d+)\s+failed", proc.stdout)
            if m:
                fail_count = int(m.group(1))
            elif killed:
                fail_count = 1

            outcomes.append(
                MutantOutcome(
                    mutant_id=f"M{m_idx}",
                    file_path=rel_path,
                    line_number=line_no,
                    description=f"{rule_name}: `{orig_line.strip()}` -> `{mut_line.strip()}`",
                    killed=killed,
                    failing_tests=fail_count,
                )
            )

    total = len(outcomes)
    killed_count = sum(1 for o in outcomes if o.killed)
    return MutationReport(
        task_slug=task.proposal.slug,
        total_mutants=total,
        killed_mutants=killed_count,
        survived_mutants=total - killed_count,
        kill_rate=round(killed_count / total, 4) if total else 0.0,
        outcomes=outcomes,
    )
