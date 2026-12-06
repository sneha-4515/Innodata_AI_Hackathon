"""Repository analyzer: extracts commit metadata, AST module summaries, and regression test IDs."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

from .models import ModuleSummary, RepoContext


def _run_git(repo_path: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def ensure_clean_repo(repo_path: Path) -> None:
    """Verify the target repository has no uncommitted modifications or untracked files."""
    status = _run_git(repo_path, "status", "--porcelain")
    if status:
        raise RuntimeError(
            f"Target repository at {repo_path} is not clean. "
            f"Tasks must start from an unmodified commit.\n{status}"
        )


def summarize_python_file(file_path: Path, repo_root: Path) -> ModuleSummary:
    """Extract top-level classes and functions from a Python module using AST."""
    source = file_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(file_path))
    classes: list[str] = []
    functions: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            classes.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            functions.append(node.name)
    return ModuleSummary(
        rel_path=file_path.relative_to(repo_root).as_posix(),
        classes=classes,
        functions=functions,
        line_count=len(source.splitlines()),
    )


def collect_pytest_node_ids(repo_path: Path, python_exe: str | None = None) -> list[str]:
    """Collect all existing pytest test node IDs from the target repository."""
    exe = python_exe or sys.executable
    proc = subprocess.run(
        [exe, "-m", "pytest", "tests", "--collect-only", "-q"],
        cwd=str(repo_path),
        capture_output=True,
        text=True,
    )
    node_ids: list[str] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if "::" in line and not line.startswith("<") and not line.startswith("="):
            node_ids.append(line)
    return node_ids


def analyze_repository(
    repo_path: Path,
    repo_name: str = "pallets/click",
    repo_url: str = "https://github.com/pallets/click",
    license_name: str = "BSD-3-Clause",
    python_exe: str | None = None,
) -> RepoContext:
    """Analyze a clean git checkout and build a RepoContext."""
    repo_path = repo_path.resolve()
    ensure_clean_repo(repo_path)

    base_commit = _run_git(repo_path, "rev-parse", "HEAD")
    if len(base_commit) != 40:
        raise ValueError(f"Expected 40-character commit hash, got: {base_commit!r}")

    tag_or_ref = _run_git(repo_path, "describe", "--tags", "--exact-match") if _has_exact_tag(repo_path) else base_commit[:12]

    src_dir = repo_path / "src" / "click"
    modules = [
        summarize_python_file(p, repo_path)
        for p in sorted(src_dir.glob("*.py"))
        if p.name != "__init__.py"
    ]

    tests_dir = repo_path / "tests"
    test_files = sorted(
        p.relative_to(repo_path).as_posix()
        for p in tests_dir.rglob("test_*.py")
    )

    pass_to_pass = collect_pytest_node_ids(repo_path, python_exe=python_exe)

    return RepoContext(
        repo_path=str(repo_path),
        repo_name=repo_name,
        repo_url=repo_url,
        license_name=license_name,
        base_commit=base_commit,
        tag_or_ref=tag_or_ref,
        modules=modules,
        test_files=test_files,
        pass_to_pass_tests=pass_to_pass,
    )


def _has_exact_tag(repo_path: Path) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), "describe", "--tags", "--exact-match"],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0
