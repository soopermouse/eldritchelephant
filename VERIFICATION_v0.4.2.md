# Eldritch Elephant Mapper v0.4.2 — engineering verification

Date: 2026-11-26

## Implemented and verified

- Conditional / loop SQL assignments: conservative incomplete/dynamic, candidate table evidence retained.
- Namespace-aware global PHP function candidate matching, aliases imported via `use function`, global fallback.
- Method call report: explicit static methods, `$this` lexical methods, unresolved instance receivers.
- Configurable lexical SQL dialect mode (auto, MySQL, MariaDB, SQL Server, PostgreSQL, SQLite, Oracle); SQL Server temp identifiers, MySQL hash comments, PostgreSQL dollar quoting.
- Balanced lexical delimiter mapping; source-order scope sweep.

## Tests

Run: `python -m unittest discover -s tests -v`
Result: **75 run, 75 pass, 0 failures, 0 errors**.
Baseline: 56 tests in v0.4.1; added 19 regression cases in v0.4.2.

CLI smoke:
`python -m mapper examples/legacy_app -o /tmp/mapper-report --sql-dialect sqlserver`
Completed: 6 files, 32 graph nodes, 36 graph edges. Reports were written.

## Synthetic scaling measurements in this container

`python bench_mapper.py --files 1000`: 1000 files in 0.616 s (~1623 files/s)
`python bench_mapper.py --files 3000`: 3000 files in 1.815 s (~1653 files/s)
`python bench_mapper.py --files 10000`: 10000 files in 6.158 s (~1624 files/s)
One synthetic 162786-byte PHP file with 2500 functions: 0.475 s, 2500 statement records.

These are **synthetic benchmarks** on the current container. They do not establish production performance, memory ceilings, cross-host portability or a validated SLA.

## Remaining boundaries — not claimed as finished

1. **Complete path-sensitive/interprocedural PHP dataflow:** complex branch equivalence, loops, exceptions, by-reference variables, expression side effects, and cross-function SQL creation require a true control-flow graph and conservative dataflow engine. The delivered change is branch-aware *conservative marking*, not exhaustive reconstruction.
2. **Complete PHP semantics:** autoload, traits, inheritance, runtime dispatch, reflection, closures capturing values, namespaced aliases across all syntax, multiple namespace blocks and visibility checks require AST-level analysis. Static matches are explicitly *candidates*.
3. **Complete dialect parsing:** dialect option selects lexical rules, not vendor-complete parsers. Complex joins, aliases, DDL, stored routines, nested CTEs, vendor syntax and dynamic SQL may be missed or misclassified. Never treat static report as proof of executed SQL.
4. **Production-repository validation:** no customer repository was provided for full-scale benchmarks, security review or precision/recall scoring. The benchmark generator is included so test reviewers can reproduce the synthetic check.
5. **SaaS and local deployment:** standalone CLI remains local and offline. Hosted worker, tenant isolation, upload quarantine, authorization, resource limits, local installer, reporting APIs and release signing belong to the integration platform and have **not** been delivered in this ZIP.

This package is a **read-only analysis engine** and does not modify source or connect to a production database.
