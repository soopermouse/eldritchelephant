# Verification — Application Scanner & Mapper v0.4.1

Date: 26 November 2026

- **56 tests passed** (`python -m unittest discover -s tests -v`): 43 original plus 13 review regressions.
- All 13 independently reported cases A1–A3, B1–B6, C1–C3 are covered by a regression test (A3 has 3 procedure variants).
- Read-only static analyzer; no SQL execution, database connection or source transformation.
- No production-scale benchmark, external environment validation, runtime instrumentation, or complete SQL dialect certification performed.
- Function-scoped recovery remains a conservative lexical approximation, not branch-sensitive dataflow; namespace/method resolution remains partial.

Run:
```
python -m unittest discover -s tests -v
python -m mapper examples/legacy_app -o sample-report
```
