"""Feature synthesizer: generates instruction.md, search-replace patches, and pytest suites."""

from __future__ import annotations

import ast
import difflib
from pathlib import Path

from pydantic import BaseModel, Field

from .llm import LLMClient
from .models import FeatureProposal, FileEdit, RepoContext, SynthesizedTask


class SearchReplaceHunk(BaseModel):
    """Exact search-and-replace edit on an existing file, or full content for a new file."""

    rel_path: str = Field(description="Repository-relative path, e.g. 'src/click/core.py'")
    is_new_file: bool = Field(default=False, description="True only when creating a brand new file")
    search: str = Field(default="", description="Exact verbatim text to replace (empty if is_new_file=True)")
    replace: str = Field(description="Replacement text (or full file content if is_new_file=True)")


class _SynthesizedPayload(BaseModel):
    instruction_md: str
    hunks: list[SearchReplaceHunk]
    test_file_rel_path: str
    test_file_content: str


def _find_closest_snippet(text: str, search: str) -> str:
    """Find the closest matching window in `text` to help the LLM fix a missed search block."""
    search_lines = search.splitlines()
    first_nonempty = next((ln.strip() for ln in search_lines if ln.strip()), "")
    text_lines = text.splitlines()
    if first_nonempty:
        for i, ln in enumerate(text_lines):
            if first_nonempty in ln:
                start = max(0, i - 1)
                end = min(len(text_lines), i + len(search_lines) + 2)
                return "\n".join(text_lines[start:end])
    matches = difflib.get_close_matches(first_nonempty, text_lines, n=1, cutoff=0.5)
    if matches:
        idx = text_lines.index(matches[0])
        start = max(0, idx - 1)
        end = min(len(text_lines), idx + len(search_lines) + 2)
        return "\n".join(text_lines[start:end])
    return ""


def _apply_hunks(repo_path: Path, hunks: list[SearchReplaceHunk]) -> list[FileEdit]:
    """Apply search-replace hunks in memory, syntax-check Python files, and return FileEdits."""
    file_contents: dict[str, str] = {}
    for hunk in hunks:
        rel = hunk.rel_path.replace("\\", "/")
        if rel not in file_contents:
            target = repo_path / rel
            if hunk.is_new_file:
                if target.exists():
                    raise ValueError(f"Cannot create new file {rel}: already exists")
                file_contents[rel] = ""
            else:
                if not target.exists():
                    raise ValueError(f"Target file {rel} does not exist")
                file_contents[rel] = target.read_text(encoding="utf-8")

        if hunk.is_new_file:
            file_contents[rel] = hunk.replace
        else:
            if not hunk.search:
                raise ValueError(f"Empty search block for existing file {rel}")
            count = file_contents[rel].count(hunk.search)
            if count == 0:
                hint = _find_closest_snippet(file_contents[rel], hunk.search)
                hint_msg = f"\nClosest actual lines in {rel}:\n{hint}" if hint else ""
                raise ValueError(
                    f"Search block not found verbatim in {rel}:\n{hunk.search[:300]}{hint_msg}"
                )
            if count > 1:
                lines = file_contents[rel].splitlines()
                first_line = next((ln.strip() for ln in hunk.search.splitlines() if ln.strip()), "")
                locs: list[str] = []
                for idx, ln in enumerate(lines):
                    if first_line and first_line in ln:
                        ctx = "\n".join(lines[max(0, idx - 2) : min(len(lines), idx + 5)])
                        locs.append(f"--- Match around line {idx + 1} ---\n{ctx}")
                        if len(locs) >= 3:
                            break
                loc_msg = "\n".join(locs)
                raise ValueError(
                    f"Search block matched {count} times in {rel}; include more surrounding context "
                    f"(e.g. the enclosing method `def ...` or class) to make it unique.\n{loc_msg}"
                )
            file_contents[rel] = file_contents[rel].replace(hunk.search, hunk.replace, 1)

    edits: list[FileEdit] = []
    for rel, content in file_contents.items():
        if rel.endswith(".py"):
            try:
                ast.parse(content, filename=rel)
            except SyntaxError as exc:
                raise ValueError(f"SyntaxError in {rel} at line {exc.lineno}: {exc.msg}") from exc
        edits.append(FileEdit(rel_path=rel, content=content))
    return edits


def _extract_test_node_ids(test_rel_path: str, test_content: str) -> list[str]:
    """Parse test_content with AST to extract pytest node IDs (file::func or file::Class::method)."""
    tree = ast.parse(test_content)
    node_ids: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            node_ids.append(f"{test_rel_path}::{node.name}")
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                    node_ids.append(f"{test_rel_path}::{node.name}::{item.name}")
    return node_ids


def _read_relevant_sources(repo_path: Path, target_modules: list[str]) -> str:
    """Read target modules (and __init__.py) for context."""
    paths = list(dict.fromkeys([*target_modules, "src/click/__init__.py"]))
    chunks: list[str] = []
    for rel in paths:
        p = repo_path / rel
        if p.exists():
            text = p.read_text(encoding="utf-8")
            chunks.append(f"=== FILE: {rel} ===\n{text}\n")
    return "\n".join(chunks)


def synthesize_task(
    repo: RepoContext,
    proposal: FeatureProposal,
    llm: LLMClient,
) -> SynthesizedTask:
    """Synthesize instruction.md, reference implementation edits, and feature tests."""
    repo_path = Path(repo.repo_path)
    sources_text = _read_relevant_sources(repo_path, proposal.target_modules)
    slug_snake = proposal.slug.replace("-", "_")
    expected_test_path = f"tests/test_feature_{slug_snake}.py"

    system_prompt = (
        "You are an expert Python/Click developer creating a Harbor benchmark task.\n"
        "You will produce:\n"
        "1. `instruction_md`: A crystal-clear, complete specification of the new feature. "
        "It is the ONLY file visible to the evaluated coding agent. Do NOT mention internal patch files, "
        "test file names, or solution details. Specify exact parameter names, types, defaults, "
        "exception types/messages, and CLI/help behavior.\n"
        "2. `hunks`: Minimal, clean search-and-replace edits on the Click source files. "
        "Keep `search` blocks concise (4-10 lines of code, avoiding long docstrings), copy them "
        "character-for-character from the provided source file, and include enough surrounding lines "
        "(e.g. a `def ...` line) to be 100% UNIQUE in the file. Preserve all existing behavior.\n"
        "3. `test_file_rel_path`: Must be `" + expected_test_path + "`.\n"
        "4. `test_file_content`: A comprehensive pytest suite (at least 6-10 focused test functions) "
        "using `click.testing.CliRunner` and `pytest` that tests all requirements and edge cases. "
        "Remember Click conventions: `runner.invoke(cli, ..., standalone_mode=False)` is needed to "
        "inspect `result.return_value`, and in `standalone_mode=False` exceptions give `exit_code == 1` "
        "(use default `standalone_mode=True` when asserting `exit_code == 2` on `UsageError`); "
        "unhandled exceptions appear in `result.exception` (not `result.output`); "
        "and `--help` is always added to `Options:` unless `add_help_option=False`. "
        "Every test in this file MUST directly exercise the new feature so ALL tests FAIL on unmodified Click."
    )

    user_prompt = (
        f"Feature Proposal:\n{proposal.model_dump_json(indent=2)}\n\n"
        f"Target Source Files:\n{sources_text}"
    )

    last_error = ""
    for attempt in range(3):
        prompt = user_prompt
        if last_error:
            prompt += f"\n\nPREVIOUS ATTEMPT FAILED WITH ERROR (fix this!):\n{last_error}"
        payload = llm.generate_json(system_prompt, prompt, _SynthesizedPayload, temperature=0.15)
        try:
            edits = _apply_hunks(repo_path, payload.hunks)
            test_rel = expected_test_path
            node_ids = _extract_test_node_ids(test_rel, payload.test_file_content)
            if not node_ids:
                raise ValueError(f"No pytest test_* functions found in {test_rel}")
            return SynthesizedTask(
                proposal=proposal,
                instruction_md=payload.instruction_md,
                edits=edits,
                test_file_rel_path=test_rel,
                test_file_content=payload.test_file_content,
                fail_to_pass_tests=node_ids,
            )
        except Exception as exc:
            last_error = str(exc)
            if attempt == 2:
                raise


def repair_task(
    repo: RepoContext,
    task: SynthesizedTask,
    error_feedback: str,
    llm: LLMClient,
    patch_text: str = "",
) -> SynthesizedTask:
    """Repair a synthesized task using exact pytest / patch error feedback."""
    repo_path = Path(repo.repo_path)
    sources_text = _read_relevant_sources(repo_path, task.proposal.target_modules)

    system_prompt = (
        "You are repairing a synthesized Click feature task that failed automated validation.\n"
        "Inspect the validation error output and previous patch carefully, and return updated "
        "`instruction_md`, `hunks` (applied against the ORIGINAL unmodified Click files), "
        "`test_file_rel_path`, and `test_file_content` so that:\n"
        "1. Every `search` block matches the ORIGINAL source file verbatim and appears ONCE "
        "(include the `def ...` signature or 4+ unique lines).\n"
        "2. Every test in `test_file_content` FAILS on unmodified Click (nop).\n"
        "3. Every test in `test_file_content` PASSES with your hunks applied (oracle).\n"
        "4. All existing Click regression tests continue to PASS."
    )

    base_prompt = (
        f"Proposal:\n{task.proposal.model_dump_json(indent=2)}\n\n"
        f"Previous instruction.md:\n{task.instruction_md}\n\n"
        f"Previous patch:\n{patch_text}\n\n"
        f"Previous test file ({task.test_file_rel_path}):\n{task.test_file_content}\n\n"
        f"Validation Error Feedback:\n{error_feedback}\n\n"
        f"Original Target Source Files:\n{sources_text}"
    )

    last_error = ""
    for attempt in range(3):
        prompt = base_prompt
        if last_error:
            prompt += f"\n\nHUNK APPLICATION ERROR (fix this!):\n{last_error}"
        payload = llm.generate_json(system_prompt, prompt, _SynthesizedPayload, temperature=0.1)
        try:
            edits = _apply_hunks(repo_path, payload.hunks)
            test_rel = task.test_file_rel_path
            node_ids = _extract_test_node_ids(test_rel, payload.test_file_content)
            if not node_ids:
                raise ValueError(f"No pytest test_* functions found in {test_rel}")
            return SynthesizedTask(
                proposal=task.proposal,
                instruction_md=payload.instruction_md,
                edits=edits,
                test_file_rel_path=test_rel,
                test_file_content=payload.test_file_content,
                fail_to_pass_tests=node_ids,
            )
        except Exception as exc:
            last_error = str(exc)
            if attempt == 2:
                raise
    raise RuntimeError("Unreachable")
