"""Diverse feature ideation along orthogonal Click architectural axes."""

from __future__ import annotations

from pydantic import BaseModel, Field

from .llm import LLMClient
from .models import FeatureProposal, RepoContext

VARIATION_AXES = [
    "Parameter & Option Interaction Rules (e.g., mutual exclusion, required-with/required-if, conditional defaults)",
    "Context & Configuration Resolution (e.g., structured config/envvar precedence, context-scoped overrides, fallback chains)",
    "Custom Parameter Types & Validation (e.g., new ParamType subclass, structured/constrained value parsing, range/format rules)",
    "Help Formatting & Output Rendering (e.g., option grouping, structured/filtered help sections, deprecation/alias annotations)",
    "Command/Group Routing & Execution Lifecycle (e.g., command aliases, prefix matching, pre/post-invoke hooks, dry-run/audit hooks)",
]


class _ProposalList(BaseModel):
    proposals: list[FeatureProposal] = Field(min_length=5, max_length=5)


def ideate_features(
    repo: RepoContext,
    llm: LLMClient,
    count: int = 5,
) -> list[FeatureProposal]:
    """Generate `count` substantively different feature proposals for the target repo."""
    module_overview = "\n".join(
        f"- {m.rel_path} ({m.line_count} lines): classes={m.classes[:12]}, functions={m.functions[:12]}"
        for m in repo.modules
    )
    axes_text = "\n".join(f"{i + 1}. {ax}" for i, ax in enumerate(VARIATION_AXES[:count]))

    system_prompt = (
        "You are a senior maintainer of pallets/click designing realistic feature-development "
        "benchmark tasks for AI coding agents.\n"
        "Strict rules:\n"
        "1. Every task MUST be a NEW feature or behavior extension. Bug fixes are strictly forbidden.\n"
        "2. None of the proposed features may already exist in pallets/click.\n"
        "3. The tasks MUST be substantively different in behavior, rules, and interactions — "
        "simple rewording or renaming does NOT count as variation.\n"
        "4. Each task must be self-contained, deterministic, and testable offline with pytest and CliRunner.\n"
        "5. Keep target_modules minimal (1-3 files under src/click/) and avoid breaking any existing Click API."
    )

    user_prompt = (
        f"Repository: {repo.repo_name} (tag/ref: {repo.tag_or_ref}, commit: {repo.base_commit})\n\n"
        f"Available source modules:\n{module_overview}\n\n"
        f"Propose exactly {count} distinct feature-development tasks, one for each of these orthogonal axes:\n"
        f"{axes_text}\n\n"
        "For each proposal, provide: slug (unique kebab-case), title, variation_axis, summary, "
        "target_modules (paths like 'src/click/core.py'), public_api_changes, edge_cases, and rationale."
    )

    result = llm.generate_json(system_prompt, user_prompt, _ProposalList, temperature=0.4)
    return result.proposals[:count]
