# Eldritch Elephant Mapper — release history

## v0.4.2 — 26 November 2026

- Conservative control-dependent SQL recovery; branch/loop mutation never certified complete.
- Namespace-aware and import-alias-aware global function resolution, and separately reported static/instance method call evidence.
- Explicit SQL dialect selection and additional SQL Server, MySQL, PostgreSQL syntax handling.
- Linear delimiter matching and source-event scope tracking, plus bundled scaling benchmark.
- 19 new tests (75 total), all passing. Full AST/SQL grammar/runtime verification remain open.

## v0.4.1 — 26 November 2026
- Fix PHP SQL `.=` recovery, including conservative dynamic/incomplete tracking.
- Use balanced function scopes for typed returns, nested defaults and closures.
- Recognize EXEC / EXECUTE / CALL and assignment-return stored-procedure syntax.
- Fix comma-join tables, SQL Server #temp tables, qualified bracket identifiers, comment markers in string literals, FROM in SQL functions, and REPLACE() function false writes.
- Exclude PHP `declare` and `use` from calls; classify methods separately from global functions; track call_user_func dispatch and literal callable references.
- Add 13 independent-regression tests; 56 total passed.
- Still static analysis: no runtime proof, no fully sound cross-branch dataflow or exhaustive SQL/PHP grammar.

## v0.4.0 — 25 November 2026
- Structured SQL analysis and function-reference utilities with standalone JSON reports and query CLI.
- CTE and comments filtering, procedure extraction and explicit unresolved SQL records.
- Cross-file function candidates and dynamic call evidence, with conservative confidence.
- Additional regression tests; static limitations remain documented.

# Changelog

## v0.3.1 — 25 November 2026

Resolved bracketed includes, UTF-8 masking, process-per-file overhead, project-specific wrapper leakage, sp_-prefixed variable false positives, duplicate/case-divergent wrapper nodes, cross-function SQL variable leakage, common PHP built-in function clutter, and `.inc` fragment HTTP-entry false positives. Added nine regressions.

## v0.3.0

Added PHP-native tokenization with lexical fallback, SQL variable recovery, dynamic SQL flags, configurable wrappers and include paths, and improvements to large-file performance. All results remain static evidence, not confirmed runtime flows.

## v0.2.0

Fixed object SQL, `_once` includes, relative includes, `.inc` targets, PHP embedded in HTML, ambiguous folders, comment false references, grouped imports, basic class dependencies, false SQL tables, DOT line breaks, and direct page entrypoint candidates. Removed arbitrary migration ranks and added Mendix as assessment-only.
