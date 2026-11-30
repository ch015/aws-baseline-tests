# Adjudication of runtime deviations (status: procedure only, no decisions yet)

A runtime run (`abt runtime run`) lists two kinds of cases that need a person:

1. **deviation**: an emulator's runtime verdict differs from the reviewed `expected.yaml`.
2. **static-runtime-disagreement**: ours-static and the runtime check both decided
   (pass/fail) and disagree.

abt does not decide these cases and no LLM is used for them. It only writes a blank form:

```sh
uv run abt runtime adjudication-form results/<run_id>
# -> results/<run_id>/adjudication.csv  (first line: "# status: INCOMPLETE ...")
```

The command refuses to overwrite an existing form, because it may hold decisions.

## Columns

| column | filled by | meaning |
|---|---|---|
| case_id | abt | `<run_id>#<n>` |
| kind, backend, cis_id, fixture_id, expected, static, runtime, detail | abt | the case |
| decision | person | one of the values below |
| evidence | person | a link or reference that supports the decision (AWS documentation page, emulator source line at the pinned version, issue tracker entry) |
| reviewer | person | handle of the person who decided |
| reviewed_on | person | ISO date |

## Decision values

| value | use when | follow-up |
|---|---|---|
| `emulator-deviation` | the emulator behaves differently from documented AWS behavior | add to the public deviation catalogue; candidate bug report to the emulator project (DESIGN §6.3) |
| `expectation-error` | `expected.yaml` is wrong | fix the expectation in a separate commit before any policy or check change (DESIGN §5.5) |
| `fixture-error` | the fixture does not build what its description says | fix the fixture, re-plan, re-run |
| `runtime-check-error` | the boto3 check misreads the state | fix `src/abt/runtime_checks.py` with a regression test |
| `static-policy-error` | the Rego policy misjudges the plan | fix the policy with a regression test |
| `out-of-scope` | the case depends on something the item set does not claim (for example account-level defaults outside the fixture) | record why; no change |

## Rules

- Two people decide each case independently; disagreements are discussed and the
  agreement rate is reported with the case count (planned with the v0.4 κ work).
- A decision that says the emulator differs from AWS needs evidence from AWS
  documentation. Agreement between emulators is never evidence of AWS behavior.
- Decisions are committed as a CSV next to the run's `manifest.json` reference, never by
  editing the generated `deviations.json`.

## Current state (2026-11-30)

No case has been decided. The v0.2 runtime results in README and DESIGN §13 report
deviations and disagreements as observed, not as adjudicated findings.
