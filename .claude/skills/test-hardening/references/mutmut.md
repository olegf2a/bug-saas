# mutmut in a scratch virtualenv

Recipe that worked in `openspec/changes/test-hardening/` (mutmut 3.10.0). mutmut is never a repo
dependency and never runs in pre-commit or CI. Do all of this outside the repo.

1. Scratch virtualenv with the project's runtime and test dependencies plus mutmut (a sibling of the scratch copy, not in the repo):
   `python3 -m venv $SCRATCH/mmvenv && $SCRATCH/mmvenv/bin/pip install -r requirements.txt -r requirements-dev.txt mutmut`
2. Scratch copy containing `src/`, `tests/` and a `pyproject.toml` (copy from the repo or write a small one):
   `rsync -a --exclude .git --exclude .venv ./ $SCRATCH/mm/`
3. In the copy's `pyproject.toml` set pytest options (`pythonpath = ["src"]`, `testpaths = ["tests"]`,
   `addopts = "-m \"not integration\""`: unit tests only) and the mutmut section:
   ```toml
   [tool.mutmut]
   paths_to_mutate = ["src/app/services/", "src/app/models/", "src/app/api/body_limit.py"]
   tests_dir = ["tests/"]
   also_copy = ["tests/", "src/"]
   ```
4. Run from the copy: `cd $SCRATCH/mm && $SCRATCH/mmvenv/bin/mutmut run` (about 2 minutes for 83 mutants), then
   `mutmut results` to list survivors. `mutmut show <name>` prints a mutant's diff (name format
   like `...__call__ʘ_25`; verify the exact name and subcommands with `mutmut --help` for your version).
5. Score = killed / total. Record before and after (here 48/83 = 57.8%, then 82/83 = 98.8%).
6. For each survivor read the diff and judge it. Not equivalent: add the missing assert (test-first,
   through the public seam), copy the new tests into the scratch copy (`rsync -a tests/ $SCRATCH/mm/tests/`),
   re-run. Equivalent (no observable difference, e.g. `rejected = False` to `None` used only in
   truthiness checks): record and leave.

Not verified here: whether stale results need `rm -rf mutants/` between runs (the copy had a
`mutants/` directory and `mutmut-stats.json`; deleting it before a re-run was the safe choice, but
the exact requirement is unconfirmed). Other flags were not used; do not assume them.
