# Report templates

Placeholders in `<angle brackets>`. Values in parentheses are examples from this repo's change.

## audit.md

```markdown
# Audit of the <module> tests

## 1. Seams
Method: read every test file, grep for `_`-prefixed imports from `app.*` and for asserts on SQL text.

| Seam | Used by | Verdict |
|---|---|---|
| <HTTP API via TestClient> | <test files> | Good / Weak: <why> |

Findings:
- <private imports: none / list>
- <interaction asserts kept on purpose: reason>
- <functions with no unit test (e.g. get_repository)>

## 2. "Returned nothing" litmus test and extra mutants
Method: <script, scratch copy, one mutant at a time, test command>. <N> mutants (<a> return None,
<b> extra): <k> killed, **<s> survived**. *clear* = a behavior assert failed; *exception* = failed via
a framework exception only.

| Mutant | Result | First failure | Action |
|---|---|---|---|
| `return None`: `<fn>` | killed, clear / killed, exception / **SURVIVED** | `<message>` | <new test / accepted: why / none> |

## 3. Fixes and re-run
- `<tests/file.py>` (new/changed): <what it now asserts>
Re-run of the same mutants: **<n> of <n> killed**. Checked independently: <new test fails alone against its mutant, passes on real code>.
Caveat: <mutants killed only by the integration suite>.

## 4. Property selection
<Properties chosen and why; properties not applicable and why (e.g. no sanitizer, so no f(f(x))==f(x) for it).>
```

## report.md

````markdown
# Report

## Counterexamples (red run)
<test id, backend (fake / real PostgreSQL), max_examples=200, unfixed code>
```
<Hypothesis "Falsifying example", verbatim>
```
- Observed: <status / exception>. Explanation: <root cause>.
- Shrunk to <field>; same gap in <other fields>, so the fix covers all of them.
- Nothing else found: <control property, seeds, runs>.

## Pin: regression tests red on the unfixed code
<file, parametrization, what is asserted (status, repo.calls == [], body keys, no echoed input)>, `@example` on the properties.
Unfixed run: `<n> failed, <m> passed`, reasons: `<assert 202 == 422>`, `<DID NOT RAISE ...>`; no import errors.

## Fix
<Root cause fixed at the boundary; file changed; message without echoing input.>

## No defensive masking
`git diff -- src`:
```diff
<complete diff>
```
- No new try/except (grep added lines): <result>
- No `return None` guard: <result>
- No storage-error catching: <git diff --stat -- src shows N file>
- No stripping or replacing: <property "otherwise accepted unchanged">

## Green run
- `make test`: <n> passed, <m> deselected, <s> s. `make test-integration` (DATABASE_URL=<...>): <n> passed.
| seed | unit properties | integration properties |
|---|---|---|
| <seed> | <n passed, s> | <n passed, s> |
- Hypothesis statistics: <200 passing, 0 failing, k invalid>. `make check`: <all hooks passed>.

## CRAP
`make crap`: CRAP = CC^2 * (1 - coverage)^3 + CC, threshold 10.
| function | CC | coverage % | CRAP |
|---|---|---|---|
Total: <n> functions; max CRAP <x> (<function>). Gate proof on a scratch copy: <untested complex function fails with exit 1>.
````

## mutation.md

```markdown
# Mutation check

Method: each mutant on a scratch copy; unit suite first, then integration if green. Killed = either fails; hang = killed.

## Manual mutant gate
| Mutant | File | Before new tests | After new tests |
|---|---|---|---|
| <label> | `<path>` | KILLED by unit: <test id> / SURVIVED | KILLED by unit|integration: <test id> |

| Totals | Mutants | Killed | Survived | Equivalent |
|---|---|---|---|---|
| Before | <n> | <k> | <s> | <e> |
| After | <n> | <k> | <s> | <e> |

Notes: <why each survivor survived; equivalent judgments>.
### New tests
- `<file>`: `<test name>`: <what it kills>

## mutmut (scratch virtualenv, not a repo dependency)
Scope: <paths>; <unit tests only>; mutmut <version>; <minutes> per run.
| | Mutants | Killed | Survived | Mutation score |
|---|---|---|---|---|
| Before new tests | <n> | <k> | <s> | <%> |
| After new tests | <n> | <k> | <s> | <%> |
Remaining survivors: <name>: <equivalent because ...>
```

## PR description skeleton

```markdown
## Summary
<one paragraph: what was hardened and why>

## Invariants checked by the property tests
- Roundtrip: <...>
- Idempotence: <...>
- Bounds: <...>

## Counterexample found
<shrunk example, observed failure, which fields it affected>

## Root-cause fix (no defensive masking)
<fix at the boundary, diff summary, the checklist result>

## Test evidence
<terminal log of the passing run: make test, make test-integration, make check; counts; CRAP and mutation summary>

<attribution line required by project rules>
```
