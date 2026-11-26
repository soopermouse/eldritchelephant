# Verification — Application Scanner & Mapper v0.4.0

25 November 2026

- Python unit tests: **43 passed** (previous 36 plus 7 new tests).
- CLI smoke test: `python -m mapper examples/legacy_app -o /mnt/data/mapper_v040_smoke` completed successfully.
- Separate `sql_analysis.json` and `function_references.json` exports verified.
- Query utility: `python -m mapper.inspect /mnt/data/mapper_v040_smoke --table orders` returned orders and customers references.
- Static analysis only: no SQL execution, no runtime call tracing, no actual production database checked.
- No real Keytrade environment or 15,000-file repository integration test was run.
- Remaining limitations: branch-sensitive SQL, fully dynamic identifiers, deep interprocedural data flow, namespaced method/callable binding, exhaustive PHP built-in list, and SQL dialect completeness.
