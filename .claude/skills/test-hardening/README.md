# test-hardening skill

Manual workflow to check that a test suite would catch regressions: seam audit, "returned nothing"
litmus test, Hypothesis properties, pin-and-fix of counterexamples, mutant gate, CRAP, evidence.

- Invoke by asking Claude to harden the tests (see the triggers in `SKILL.md`), or run the script by hand:
  `python3 scripts/litmus.py --repo <root> --config <targets.json> [--copy-dir DIR] [--out results.json] [--python PY] [--test-cmd "..."] [--env KEY=VAL ...]`
- `scripts/targets.example.json` reproduces the 22 mutants of `openspec/changes/test-hardening/audit.md`.
- `references/` holds the mutmut recipe and the report templates.
- Does not run on commit or push; nothing is added to hooks, the Makefile or CI. The script only
  writes to a scratch copy and to the `--out` file.
