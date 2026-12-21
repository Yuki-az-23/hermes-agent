---
name: qa-regression
description: Use for every bug fix to write the regression test, prove it fails on the base for the reported reason, and prove the fix.
---

# QA Regression

1. Write the test first, through the entry point the user or the model reaches.
2. Run it without the fix. It must fail **on its assertion**; an import or attribute error proves nothing.
3. Apply the fix, then run the test and every test file that covers the changed modules.
4. Use `scripts/run_tests.sh`, never bare `pytest`. Follow `tests/AGENTS.md`.

## False success

The most common bug class in the upstream tracker: an operation fails, the error is only logged, and
the caller still reports success. For any code that saves, sends, deletes or stops something:

- Make the operation fail in a test, then assert on what the user or the model is told.
- Report from the resulting state, not from the intent.
- Mark something answered, sent or removed only after the write that makes it true.

Never skip, delete or loosen a failing test to get green.
