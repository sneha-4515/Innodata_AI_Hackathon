# Walkthrough Demo Script (Track 1 — Click Task Factory)

Use this script when recording the end-to-end video demonstration:

1. **Environment & Clean Base Repo (~30s)**:
   - Show `git -C repos/click rev-parse HEAD` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, tag `8.5.1`) and `git -C repos/click status`.
   - Show `harbor --version` (`0.25.0`) and `pytest` passing on `repos/click`.

2. **Pipeline Architecture (~45s)**:
   - Walk through `src/task_factory/` (`analyzer.py`, `ideator.py`, `synthesizer.py`, `validator.py`, `mutator.py`, `packager.py`, `cli.py`).
   - Run `pytest tests/test_factory.py -v` to show deterministic unit tests passing.

3. **Running the Automated Factory (~60s)**:
   - Ensure `OPENAI_API_KEY` has active credits.
   - Run:
     ```powershell
     task-factory --repo repos/click --out tasks --evidence validation --count 5 --max-repairs 4
     ```
   - Show the 5 orthogonal proposals in `validation/proposals.json` and the generated Harbor task directories under `tasks/`.

4. **Harbor Docker Validation (`nop` vs `oracle`) (~60s)**:
   - Start Docker Desktop.
   - Run baseline (`nop`) check (expected reward `0.0`):
     ```powershell
     harbor run -p tasks/regex-param-type -a nop -k 1 -o out/nop --no-delete -y
     ```
   - Run oracle (`oracle`) check (expected reward `1.0`):
     ```powershell
     harbor run -p tasks/regex-param-type -a oracle -k 1 -o out/oracle --no-delete -y
     ```

5. **Mutation Testing Evidence (~30s)**:
   - Show `validation/regex_param_type_mutation.json` (5/6 mutants killed, 83% kill rate) and `validation/validation_report.json`.
