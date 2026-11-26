# Eldritch Elephant Mapper — v0.4.2

Read-only, target-independent architecture mapping for PHP repositories. **This is a scanner and migration-option assessor, not a migration converter.**

## Quick start

Requires **Python 3.10+**. PHP CLI is recommended for token-aware scanning; if PHP is unavailable, a less reliable lexical fallback is used. The Python code requires no third-party packages. No network access is needed.

From the directory containing `mapper/`:

```bash
python -m mapper /path/to/your/php/application -o /path/to/report
python -m unittest discover -s tests -v
```

Try the bundled sample:

```bash
python -m mapper examples/legacy_app -o /tmp/legacy-app-report
```

Open `architecture.html` in a browser. Outputs:

- `architecture.json` — versioned nodes/edges with source line evidence, findings, options.
- `architecture.dot` — Graphviz DOT architecture graph (`dot -Tsvg architecture.dot -o architecture.svg` if Graphviz installed).
- `architecture.html` — self-contained searchable architecture explorer (no network required).
- `options.md` — **assessment-only** modernization options for PHP 8.x, ASP.NET Core, Spring Boot, Django, FastAPI and Mendix.

## Detection scope

- PHP source classes, namespaces, grouped and aliased `use` imports, `new`/inheritance references, includes, CLI and HTTP entrypoint candidates, simple route declarations. Also scans embedded PHP in `.html`/`.htm` pages and `.inc` files.
- Composer package declarations, version requirements and locked versions; independently identifies standalone components versus frameworks.
- JavaScript script references and common frontend libraries.
- Database API usage (including object `query`/`prepare`/`exec`), literal SQL tables and DDL statements, dynamic-SQL findings.
- Each relationship carries its evidence and discovery confidence; declarations are not misrepresented as runtime behavior.

## Safety and constraints

- Never modifies or executes the scanned repository.
- Does not connect to a database or migrate schema.
- Does not clone repositories or use Git credentials; provide a local checkout or archive extracted locally.
- Does not execute unknown code, build production artifacts or provision resources.
- This is a **PHP token-aware** static pass with a lexical fallback, not a full AST or runtime tracer. It can miss dynamic includes, generated SQL, custom routers, reflection, vendor code and complex PHP constructs. A complete AST and optional runtime traces are future work.
- `vendor` and `node_modules` are excluded; potentially meaningful `cache`, `var`, `logs`, `dist` and `build` folders are scanned and flagged. Composer metadata is still read. There is a 2MB per-file and configurable file-count limit. Source text is processed one file at a time rather than retained for all files.
- Scanning untrusted source may expose secrets in the report's evidence excerpts; handle output as sensitive, and redact before sharing.
- PHP 7.4 is not offered as a target; modern PHP 8.x is offered only as a **candidate for assessment**. All target generators are currently **OPEN**.

## Roadmap / implementation status

| Workstream | Status |
|---|---|
| Read-only repository scanning | DONE (basic/static) |
| Independent framework/component evidence | PARTIAL (Composer + source-reference rules) |
| Application dependency graph / interactive inspector | DONE (basic/static) |
| Database inventory and table-use graph | PARTIAL (dialect-selectable lexical SQL patterns; no live schema inspection) |
| Target fit options | PARTIAL (unranked catalogue; no feasibility rules or proof) |
| PHP-native tokenization, function references and single-function SQL variable tracking | PARTIAL (token-aware, not a full AST or call graph) |
| PHP-native AST parsing and interprocedural call graph resolution | OPEN (namespace-aware lexical candidate matching in v0.4.2) |
| Runtime instrumentation and behavioral flow mapping | OPEN |
| Database schema upgrade / data migration engine | OPEN |
| Code migration generators (PHP 8.x, .NET, Spring, Django, FastAPI) | OPEN |
| Differential validation of generated applications | OPEN |

All output is marked **static / assessment-only**. The example app is a deliberately synthetic fixture, not proof of general compatibility.

## v0.1.1 corrections

- Detect SQL from common object method calls; flag dynamic queries.
- Parse `require_once` / `include_once`, normalize relative paths and resolve literal `.inc` includes.
- Scan PHP embedded in HTML; include directly addressed pages as **candidates**, never runtime-confirmed routes.
- Scan previously omitted ambiguous folder names and report their presence.
- Ignore comments and string literals when detecting class references; recognize grouped aliases and basic inheritance.
- Reduce false-positive SQL table matches; correct DOT multiline labels.
- Remove arbitrary migration target rankings. Add Mendix to the unranked target catalogue.
- Avoid retaining every scanned source file in memory.

### Known limitations

Still a static scanner, not a complete PHP AST parser. Complex/dynamic includes, SQL across branches or functions, SQL aliases, implicit framework routes, indirect calls and generated entrypoints may not be resolved. It does not validate or migrate any database, PHP code or framework. Reported relationships are source-level evidence, not runtime confirmation. The scanner does not promise full coverage for a large legacy intranet.

## v0.2.0 correction notes

Regression coverage: object SQL calls and dynamic SQL, `require_once` / `include_once`, relative `.inc` and `__DIR__` includes, PHP embedded in HTML, comments vs symbols, grouped imports / aliases / `implements`, SQL table false positives, directory skipping, DOT newlines, unranked targets and memory retention. Fixed defects are supported by synthetic tests; real-world intranet completeness has **not** been independently measured.

This still is **not** a PHP AST parser or a complete executable-flow mapper. Static evidence for a direct-entry page is labelled as an inferred candidate, not observed traffic.

## v0.3.1 — second-round defect fixes

- Parenthesized includes resolve configured include paths and `$_SERVER['DOCUMENT_ROOT']` expressions.
- Multibyte UTF-8 is preserved during PHP token masking. PHP CLI is started **once per scanner run** instead of once per file.
- Database wrappers and stored procedure prefixes are exclusively project-configured. Copy `examples/legacy-intranet-config.json` and adjust it for your own source code.
- Variable names with a stored-procedure-looking prefix no longer become procedures; wrappers have one consistently cased graph node.
- Simple literal SQL variables are local to each recognized function declaration. v0.4.2 conservatively marks conditional/loop assignments incomplete; this is not a complete branch/path solver.
- Common PHP built-in functions are omitted from function-reference nodes (this list is not exhaustive).
- Included `.inc` HTML fragments are no longer promoted to HTTP entrypoints solely because they contain markup.
- Tests: `python -m unittest discover -s tests -v`.

Example:

```bash
python -m mapper /path/to/legacy/application -o /path/to/report --config examples/legacy-intranet-config.json
```

Static evidence does **not** establish a migration-approved functionality or a runtime-confirmed flow.

## v0.4.0 — SQL analysis and function reference utilities

The scan now exports **`sql_analysis.json`** and **`function_references.json`** alongside `architecture.json`. SQL records include path, line, source type, operation, recovered table/procedure references and an explicit incomplete/dynamic marker. SQL comments, CTE names and `ON DUPLICATE KEY UPDATE` assignments are filtered conservatively. Unresolved SQL arguments are retained as evidence instead of silently disappearing.

Function records include file/line declarations, call references, dynamic call expressions, unique static candidate links, ambiguous targets and unresolved external/builtin targets. These links are lexical candidates, not a runtime call graph; a function with a namespace or PHP built-in outside the filter may require manual examination.

Query the exported reports without scanning again:

```bash
python -m mapper /path/to/source -o /path/to/report --config examples/legacy-intranet-config.json
python -m mapper.inspect /path/to/report --function doWork
python -m mapper.inspect /path/to/report --table orders
python -m mapper.inspect /path/to/report --unresolved
```

**Limits:** Generated SQL, joins assembled across branches, dynamic callables, method dispatch, namespace-aware function lookup, and runtime function binding are not exhaustively resolved. Static literals are not proof of queries executed or their actual table impact. No SQL is executed.

## v0.4.2 — 26 November 2026

Hardening for independently identified open issues, retaining read-only behavior and SaaS/local portability.

- **Branch-sensitive conservative SQL tracking:** assignments in `if`/`else`, loops, and other control blocks are never certified as complete on their own; evidence for candidate tables can still be recorded. Later unconditional reassignment can restore confidence. This is not symbolic execution and does not resolve multi-function dataflow, switch fall-through, complex ternaries, exceptions, or branch equivalence.
- **PHP cross-file references:** namespace-sensitive lexical function matching with global fallback and `use function` aliases. Explicit static method candidates and `$this` lexical candidates are separately reported as `function_references.json` → `method_references`; arbitrary instance receivers stay dynamic. Does not model inheritance, trait adaptations, autoload configuration, runtime callables, reflection, method visibility or full PHP AST semantics.
- **SQL dialect selection:** choose `--sql-dialect {auto,mysql,mariadb,sqlserver,postgresql,sqlite,oracle}` or set `"sql_dialect"` in the JSON config. SQL Server `#temp`, MySQL `#` comments, schema-qualified names and PostgreSQL dollar-quoted strings are handled; operation/table/procedure detection remains lexical, not a complete grammar for any dialect. SQL never executes. Every statement now declares `dialect` and `analysis_scope`.
- **Scaling:** linear delimiter-pair matching and event-sweep function scoping avoid quadratic rescans of many PHP functions. A reproducible synthetic benchmark is included (`python bench_mapper.py --files 10000`). Synthetic tests do NOT establish performance on real repositories.
- **Tests:** 75 passing (56 retained, 19 additional) in this environment. See `VERIFICATION_v0.4.2.md`.

### Safety and deployment boundary

The mapper stays a **read-only local CLI engine**. No hosted SaaS execution endpoint, tenant isolation, background job queue, customer installer or migration converter is included in this mapper release. The same engine can be used in a local worker or a properly isolated SaaS worker **once those integration layers are built and independently validated**. Never point a SaaS upload directly at a trusted source tree; quarantine, resource limits, private storage and tenant authorization must be enforced by the hosting layer.
