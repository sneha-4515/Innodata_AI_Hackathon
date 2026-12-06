"""Pydantic data models for the automated task factory pipeline."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ModuleSummary(BaseModel):
    """AST-derived summary of a Python module in the target repository."""

    rel_path: str
    classes: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    line_count: int = 0


class RepoContext(BaseModel):
    """Metadata and structural inventory of the target repository at base_commit."""

    repo_path: str
    repo_name: str
    repo_url: str
    license_name: str
    base_commit: str
    tag_or_ref: str
    language: str = "Python"
    test_runner: str = "pytest"
    modules: list[ModuleSummary] = Field(default_factory=list)
    test_files: list[str] = Field(default_factory=list)
    pass_to_pass_tests: list[str] = Field(default_factory=list)


class FeatureProposal(BaseModel):
    """A single proposed feature-development task along a distinct variation axis."""

    slug: str = Field(description="Kebab-case task identifier, e.g. 'option-mutually-exclusive'")
    title: str = Field(description="Short human-readable feature title")
    variation_axis: str = Field(description="Architectural subsystem / variation axis")
    summary: str = Field(description="Concise summary of the new feature or behavior change")
    target_modules: list[str] = Field(description="Relative paths under src/click/ to modify")
    public_api_changes: list[str] = Field(description="New parameters, classes, functions, or behaviors")
    edge_cases: list[str] = Field(description="Key edge cases and error conditions to handle")
    rationale: str = Field(description="Why this feature is realistic and distinct from other tasks")


class FileEdit(BaseModel):
    """Complete updated content for a single repository file."""

    rel_path: str
    content: str


class SynthesizedTask(BaseModel):
    """LLM-generated task specification, reference implementation, and feature tests."""

    proposal: FeatureProposal
    instruction_md: str
    edits: list[FileEdit]
    test_file_rel_path: str
    test_file_content: str
    fail_to_pass_tests: list[str] = Field(default_factory=list)


class ValidationResult(BaseModel):
    """Results from baseline (nop), oracle, and optional Harbor Docker validation."""

    task_slug: str
    nop_reward: float | None = None
    nop_feature_passed: int = 0
    nop_feature_failed: int = 0
    nop_regression_failed: int = 0
    oracle_reward: float | None = None
    oracle_feature_passed: int = 0
    oracle_feature_failed: int = 0
    oracle_regression_failed: int = 0
    repair_attempts: int = 0
    valid: bool = False
    error_message: str = ""


class MutantOutcome(BaseModel):
    """Outcome of testing a single deliberate code mutant."""

    mutant_id: str
    file_path: str
    line_number: int
    description: str
    killed: bool
    failing_tests: int = 0


class MutationReport(BaseModel):
    """Mutation testing summary for a single task."""

    task_slug: str
    total_mutants: int = 0
    killed_mutants: int = 0
    survived_mutants: int = 0
    kill_rate: float = 0.0
    outcomes: list[MutantOutcome] = Field(default_factory=list)


class FactoryRunReport(BaseModel):
    """End-to-end report for a task factory generation run."""

    repo_name: str
    base_commit: str
    model: str
    tasks_generated: int
    tasks_valid: int
    validations: list[ValidationResult] = Field(default_factory=list)
    mutations: list[MutationReport] = Field(default_factory=list)
    status: Literal["success", "partial", "failed"] = "success"
