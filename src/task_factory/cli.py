"""CLI entrypoint for the automated Click Harbor Task Factory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .analyzer import analyze_repository
from .ideator import ideate_features
from .llm import DEFAULT_MODEL, LLMClient
from .models import FactoryRunReport, FeatureProposal, MutationReport, ValidationResult
from .mutator import run_mutation_testing
from .packager import package_harbor_task
from .synthesizer import repair_task, synthesize_task
from .validator import generate_patch, validate_task


def run_factory(
    repo_path: Path,
    output_dir: Path,
    evidence_dir: Path,
    count: int = 5,
    max_repairs: int = 3,
    model: str | None = None,
    run_mutations: bool = True,
    proposals_path: Path | None = None,
    skip_existing: bool = False,
) -> FactoryRunReport:
    """Execute the full automated task factory pipeline end-to-end."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] Analyzing repository at {repo_path} ...")
    repo = analyze_repository(repo_path)
    print(
        f"      Commit: {repo.base_commit} ({repo.tag_or_ref}) | "
        f"Modules: {len(repo.modules)} | Regression tests: {len(repo.pass_to_pass_tests)}"
    )

    llm = LLMClient(model=model)
    if proposals_path and proposals_path.exists():
        print(f"[2/5] Loading proposals from {proposals_path} ...")
        raw = json.loads(proposals_path.read_text(encoding="utf-8"))
        proposals = [FeatureProposal.model_validate(item) for item in raw][:count]
    else:
        print(f"[2/5] Ideating {count} diverse feature tasks using {llm.model} ...")
        proposals = ideate_features(repo, llm, count=count)
        (evidence_dir / "proposals.json").write_text(
            json.dumps([p.model_dump() for p in proposals], indent=2), encoding="utf-8"
        )
    for idx, p in enumerate(proposals, 1):
        print(f"      {idx}. {p.slug} [{p.variation_axis}]")

    prev_validations: dict[str, ValidationResult] = {}
    prev_mutations: dict[str, MutationReport] = {}
    prev_report_path = evidence_dir / "validation_report.json"
    if skip_existing and prev_report_path.exists():
        prev_report = FactoryRunReport.model_validate_json(prev_report_path.read_text(encoding="utf-8"))
        prev_validations = {v.task_slug: v for v in prev_report.validations}
        prev_mutations = {m.task_slug: m for m in prev_report.mutations}

    validations: list[ValidationResult] = []
    mutations: list[MutationReport] = []

    for idx, proposal in enumerate(proposals, 1):
        if skip_existing and (output_dir / proposal.slug / "task.toml").exists() and prev_validations.get(proposal.slug, ValidationResult(task_slug=proposal.slug)).valid:
            print(f"\n[3/5] Skipping already-validated task {idx}/{len(proposals)}: {proposal.slug}")
            validations.append(prev_validations[proposal.slug])
            if proposal.slug in prev_mutations:
                mutations.append(prev_mutations[proposal.slug])
            continue
        print(f"\n[3/5] Synthesizing task {idx}/{len(proposals)}: {proposal.slug} ...")
        try:
            task = synthesize_task(repo, proposal, llm)
            patch_text = generate_patch(repo, task)
        except Exception as exc:
            val = ValidationResult(
                task_slug=proposal.slug,
                valid=False,
                error_message=f"Synthesis failed: {exc}",
            )
            validations.append(val)
            print(f"      Synthesis failed for {proposal.slug}: {exc}")
            continue

        print(f"[4/5] Validating {proposal.slug} (nop + oracle) ...")
        val = validate_task(repo, task, patch_text, repair_attempts=0, check_nop_regression=True)

        attempt = 0
        while not val.valid and attempt < max_repairs:
            attempt += 1
            print(f"      Repair attempt {attempt}/{max_repairs} for {proposal.slug} ...")
            try:
                task = repair_task(repo, task, val.error_message, llm, patch_text=patch_text)
                patch_text = generate_patch(repo, task)
                val = validate_task(
                    repo,
                    task,
                    patch_text,
                    repair_attempts=attempt,
                    check_nop_regression=False,
                )
            except Exception as exc:
                val = ValidationResult(
                    task_slug=proposal.slug,
                    repair_attempts=attempt,
                    valid=False,
                    error_message=f"Repair {attempt} raised error: {exc}",
                )

        validations.append(val)
        print(
            f"      Result: valid={val.valid} | nop_reward={val.nop_reward} | "
            f"oracle_reward={val.oracle_reward} | repairs={val.repair_attempts}"
        )

        if val.valid:
            task_dir = package_harbor_task(output_dir, repo, task, patch_text)
            print(f"      Packaged Harbor task -> {task_dir}")
            if run_mutations:
                print(f"[5/5] Running mutation testing on {proposal.slug} ...")
                mut = run_mutation_testing(repo, task, patch_text)
                mutations.append(mut)
                print(
                    f"      Mutations: {mut.killed_mutants}/{mut.total_mutants} killed "
                    f"(kill_rate={mut.kill_rate:.0%})"
                )

    valid_count = sum(1 for v in validations if v.valid)
    status = "success" if valid_count == len(proposals) else ("partial" if valid_count > 0 else "failed")
    report = FactoryRunReport(
        repo_name=repo.repo_name,
        base_commit=repo.base_commit,
        model=llm.model,
        tasks_generated=len(proposals),
        tasks_valid=valid_count,
        validations=validations,
        mutations=mutations,
        status=status,
    )
    (evidence_dir / "validation_report.json").write_text(
        report.model_dump_json(indent=2), encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="task-factory",
        description="Automated Harbor 0.25.x Coding Task Factory for pallets/click",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("repos/click"),
        help="Path to clean local clone of pallets/click (default: repos/click)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("tasks"),
        help="Output directory for Harbor task packages (default: tasks)",
    )
    parser.add_argument(
        "--evidence",
        type=Path,
        default=Path("validation"),
        help="Directory for validation & mutation evidence JSON (default: validation)",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=5,
        help="Number of distinct tasks to generate (default: 5)",
    )
    parser.add_argument(
        "--max-repairs",
        type=int,
        default=3,
        help="Maximum self-repair iterations per task (default: 3)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL,
        help=f"LLM model name, e.g. gemini-3.5-flash-lite, gemini-3.5-flash, or gpt-4.1 (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--skip-mutations",
        action="store_true",
        help="Skip mutation testing step",
    )
    parser.add_argument(
        "--proposals",
        type=Path,
        default=None,
        help="Optional path to pre-generated proposals.json",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip tasks already packaged and valid in --out",
    )

    args = parser.parse_args(argv)
    report = run_factory(
        repo_path=args.repo,
        output_dir=args.out,
        evidence_dir=args.evidence,
        count=args.count,
        max_repairs=args.max_repairs,
        model=args.model,
        run_mutations=not args.skip_mutations,
        proposals_path=args.proposals,
        skip_existing=args.skip_existing,
    )
    print(f"\nDone: {report.tasks_valid}/{report.tasks_generated} tasks validated ({report.status}).")
    return 0 if report.status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
