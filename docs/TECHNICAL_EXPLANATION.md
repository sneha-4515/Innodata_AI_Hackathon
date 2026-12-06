# Technical Explanation — Click Coding Task Factory (Track 1)

## 1. Overview & Design Decisions

This project implements an **automated Harbor 0.25.x Coding Task Factory** targeting [`pallets/click`](https://github.com/pallets/click) at release tag `8.5.1` (base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

Rather than hand-crafting individual tasks, the pipeline (`src/task_factory/`) automates the entire lifecycle:

1. **Repository Analysis (`analyzer.py`)**:
   - Enforces a clean git working tree (`git status --porcelain` must be empty).
   - Records the full 40-character `base_commit` hash and license (`BSD-3-Clause`).
   - Uses Python's `ast` module to inventory public classes and functions across `src/click/*.py` without LLM hallucination.
   - Collects all existing `pytest` node IDs (`pass_to_pass.json`) directly from the repository.
2. **Task Variation Strategy (`ideator.py`)**:
   - Guarantees substantive behavioral diversity (not renaming or rewording) by assigning each of the 5 tasks to an **orthogonal Click architectural axis**:
     1. Parameter & Option Interaction Rules (`option-mutually-exclusive`)
     2. Context & Configuration Resolution (`context-scoped-defaults`)
     3. Custom Parameter Types & Validation (`regex-param-type`)
     4. Help Formatting & Output Rendering (`help-option-grouping`)
     5. Command/Group Routing & Execution Lifecycle (`command-pre-post-hooks`)
   - Explicitly prohibits bug-fix tasks and network/credential-dependent tests.
3. **Synthesis & Automated Repair (`synthesizer.py`)**:
   - Generates `instruction.md` (the sole file visible to evaluated coding agents, free of solution hints), search-and-replace implementation hunks, and a dedicated `pytest` feature suite (`fail_to_pass.json`).
   - Validates hunk uniqueness, syntax-checks every edited `.py` file via `ast.parse`, and provides `difflib` closest-line hints if a search block misses.
   - Feeds exact `git apply` and `pytest` JUnit XML failure tracebacks back into up to `max_repairs` automated repair iterations.
4. **Isolated Validation (`validator.py`)**:
   - Clones the unmodified `base_commit` into an isolated temporary directory and runs:
     - **Baseline (`nop`)**: feature tests must all fail (`0` passed), regression tests must all pass -> `reward = 0.0`.
     - **Oracle (`oracle`)**: applies `solution/feature.patch` via `git apply`, all feature tests and regression tests must pass -> `reward = 1.0`.
   - Implements the exact Harbor reward formula: any regression failure forces `0.0`; all feature tests passing gives `1.0`; otherwise `passed_feature / total_feature`.
5. **Mutation Testing (`mutator.py`)**:
   - Extracts added/modified Python lines from `solution/feature.patch` and applies deliberate single-line faults (negating `if` conditions, disabling `raise` / `self.fail`, nullifying `return` values, flipping boolean/comparison operators).
   - Runs the feature test suite against each mutant to prove test sensitivity.
6. **Harbor 0.25.x Packaging (`packager.py`)**:
   - Emits `instruction.md`, `task.toml` (validated with `harbor.models.task.config.TaskConfig.model_validate_toml`), `environment/Dockerfile`, `solution/solve.sh` + `solution/feature.patch`, and `tests/` (`test.sh`, `verify_reward.py`, `fail_to_pass.json`, `pass_to_pass.json`, `test_feature_*.py`).

## 2. Reused Components & Model Choices

- **Harbor `0.25.0`**: Reused `harbor.models.task.config.TaskConfig` for strict `task.toml` schema validation (`schema_version = "1.4"`).
- **`pallets/click` (`8.5.1`)**: Unmodified upstream repository, `pytest` test runner, and `click.testing.CliRunner`.
- **LLM (`gpt-4.1` via OpenAI API)**: Used with structured JSON schema outputs (`response_format={"type": "json_object"}`) for deterministic Pydantic parsing in ideation, synthesis, and repair.

## 3. Observed Failure Cases & Pipeline Improvements

During development runs against `pallets/click`:
- **Hunk matching on large files (`src/click/core.py`, ~3,400 lines)**: Initial runs failed when multi-line docstrings matched twice or missed whitespace. We added `difflib` closest-line hints, duplicate-match line-context reporting, and immediate `ast.parse` syntax checks inside `_apply_hunks`.
- **Silent JUnit failures**: When a synthesized edit caused a `SyntaxError`, `pytest` exited before writing JUnit XML. We updated `_run_pytest_isolated` to surface `stdout`/`stderr` directly to the repair loop.
- **API credit exhaustion**: Repeatedly sending full `core.py` across 4 repair iterations exhausted the configured `OPENAI_API_KEY` credits (`HTTP 429`) after validating `regex-param-type`.

## 4. Validation & Mutation Evidence Summary

- **Baseline Click `8.5.1` suite**: `2350 passed, 108 skipped, 1 xfailed` (0 failures).
- **Pipeline unit tests (`tests/test_factory.py`)**: `4 passed`.
- **`tasks/regex-param-type` (packaged & validated)**:
  - `nop_reward = 0.0` (0/11 feature tests passed, 0 regression failures).
  - `oracle_reward = 1.0` (11/11 feature tests passed, 0 regression failures).
  - Mutation testing (`validation/regex_param_type_mutation.json`): **5/6 mutants killed (83%)** — M1 (`raise ValueError`), M2 (`if self._regex.fullmatch(s)`), M3 (`return s`), M4 (`self.fail(...)`), and M5 (`get_metavar`) were killed; M6 (`__repr__`) survived, demonstrating concrete test-coverage feedback.
