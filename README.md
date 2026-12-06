# Click Coding Task Factory (Innodata AI Hackathon — Track 1)

Automated pipeline that reads a clean checkout of [`pallets/click`](https://github.com/pallets/click) and continuously generates, validates, mutation-tests, and packages **5 distinct, realistic feature-development tasks** conforming to **Harbor 0.25.x**.

## Architecture

1. **Repository Analyzer** (`src/task_factory/analyzer.py`): Verifies clean git state, extracts the 40-character `base_commit`, summarizes `src/click/*.py` via Python AST, and collects baseline `pytest` node IDs (`pass_to_pass.json`).
2. **Diverse Feature Ideator** (`src/task_factory/ideator.py`): Proposes 5 substantively different features across orthogonal Click subsystems (parameter interaction rules, context/config resolution, custom `ParamType`s, help formatting, and command/group routing & lifecycle hooks).
3. **Feature Synthesizer & Repair Loop** (`src/task_factory/synthesizer.py`): Generates `instruction.md`, search-and-replace implementation hunks, and comprehensive `pytest` feature tests (`fail_to_pass.json`).
4. **Isolated Validator** (`src/task_factory/validator.py`): Clones the base commit into an isolated temporary directory and verifies:
   - **Baseline (`nop`)**: all feature tests fail, all regression tests pass (`reward = 0.0`).
   - **Oracle (`oracle`)**: `git apply` patch succeeds, all feature tests and regression tests pass (`reward = 1.0`).
   - Feeds exact `pytest` / `git apply` errors back into up to `max_repairs` automated repair iterations.
5. **Mutation Tester** (`src/task_factory/mutator.py`): Injects deliberate faults into the newly added/modified lines and verifies the generated feature test suite kills them.
6. **Harbor 0.25.x Packager** (`src/task_factory/packager.py`): Emits `instruction.md`, `task.toml` (validated against `harbor.models.task.config.TaskConfig`), `environment/Dockerfile`, `solution/solve.sh` + `solution/feature.patch`, and `tests/`.

## Quickstart

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies and task-factory
pip install -e .

# 3. Clone pallets/click at stable release tag 8.5.1
git clone https://github.com/pallets/click.git repos/click
git -C repos/click checkout 8.5.1

# 4. Set your OpenAI API key
$env:OPENAI_API_KEY = "sk-..."

# 5. Run the automated task factory pipeline
task-factory --repo repos/click --out tasks --evidence validation --count 5
```

## Harbor Docker Validation

With Docker Desktop running, validate any generated task package using Harbor 0.25.x:

```powershell
# Baseline (nop) check — expected reward: 0.0
harbor run -p tasks/<task-slug> -a nop -k 1 -o out/nop -y --no-delete

# Oracle check — expected reward: 1.0
harbor run -p tasks/<task-slug> -a oracle -k 1 -o out/oracle -y --no-delete
```
