# Build HBDServlet, an embeddable Python query server for HBDS

Implement `HBDServlet` so an application can submit HBDS query text and get answers from any HBDS structure it selects. A Python application can embed the service and call it directly. Applications written in other languages can send the same query over HTTP. Use `HBDS/` as the default local store and let a host supply its own HBDS data.

## Generate the Python lexer and parser

Use the formal BNF and the existing combined ANTLR 4 grammar under `BNF/`. Generate `HBDSQueryLexer`, `HBDSQueryParser` and the Python visitor using the repository’s pinned ANTLR 4.13.2 tool and matching `antlr4-python3-runtime`. Provide a reproducible generation command and package the generated code so an application can install and import the service with only Python and its runtime dependencies. [Formal BNF](../BNF/HBDSQuery.bnf) · [ANTLR grammar](../BNF/HBDSQuery.g4) · [Generation and grammar checks](../BNF/README.md#try-it-with-antlr)

Parse the complete `request` through `EOF`. Collect lexical and syntax errors, including errors in the last statement. Preserve source positions and quoted names. Use the visitor to build a typed query plan, validate functor inputs, operands and result types, and execute it against one model revision. Keep `BIND` names local to each request. Reuse the existing workspace evaluator and functor catalog for the operations they implement. [Language semantics](hbds_tad_query_language_bnf_antlr_prompt.md) · [Workspace evaluator](../hbds_workspace.py) · [Functor catalog](../openapi_docs/FUNCTOR_CATALOG.md)

Support designations for every TAD kind, functor chains, chapter 10.7 associations, set operations, correlated `QUERY SELECT` reports and `QUERY SHORTEST PATH`. Preserve stable identities, link direction, parallel links and inherited attribute declarations. Distinguish a missing assignment from explicit null, false or zero. The parser must also recognize the grammar’s edit statements. Enforce read-only access at both query entry points and reject an entire packet containing an edit before executing any statement. Existing Edit authorization and revision checks govern mutations. [Design decisions](../BNF/DESIGN.md) · [Reports and paths](../BNF/REPORTS.md)

Package the canonical machine-readable functor catalog with the generated Python code and load it as an installed resource. Publish the capabilities of each provider for the selected revision. The inspected 141-entry catalog omits the seven chapter 10.7 association pairs. Implement and test all 14 directions on known associations, including independently verified inverse results. An unavailable operation must produce an explicit capability error, including inside an exclusion query such as “people who never received a package.” [Catalog resource](../js/hbds_functor_catalog.json) · [Chapter 10.7 signatures](hbds_tad_query_language_bnf_antlr_prompt.md#chapter-107-associations)

Add a typed `parameters` map to Python and HTTP. Extend the BNF and ANTLR grammar together to accept `:name` in scalar-value positions, including comparisons and functor filter arguments. Bind values as data before execution. Keep `$name` and `BIND` for query-local variables. The same Mail query should accept `:start_date`, `:end_date`, `:minimum_weight` and `:priority` across repeated calls. Document the wire types, date format and null handling. Test missing names, incompatible types, and strings containing quotes.

## Embed the service and connect data

Provide this public Python interface, or an equally small equivalent. In this example the application keeps its registry at `/srv/my-app/HBDS/structures_manifest.json`.

```python
from hbdservlet import HBDServlet

with HBDServlet(data_root="/srv/my-app") as service:
    result = service.query(
        model="hyperclass_mail_Carrier_with_links.json",
        text="""QUERY HYPER "Mail"'CONT;""",
    )
```

Expose the same operation through a mountable HTTP handler and a small standalone launch command. The host controls the address, port and lifetime. Importing the package or issuing an in-process query must work without starting a listener. Extend `POST /api/models/{name}/query` to accept the following JSON body while preserving its current structured query requests. Both examples must return the two direct member classes, **Letter** and **Package**, with their IDs and the same model revision. [Existing HTTP API](../doc/HBDS_JSON_DATABASE.md)

```json
{"text": "QUERY HYPER \"Mail\"'CONT;"}
```

Return one result per `QUERY` in statement order, with the selected model and snapshot revision. Use the same result and error fields over Python and HTTP. Keep typed IDs on selections, typed columns and source references on report rows, and ordered objects and oriented links on paths.

Expose a standard WSGI callable that a second application can mount under its own URL prefix and listener.

Return results in a deterministic order with their revision on page one. Require that revision on continuations. If the model changes, return a revision conflict so the caller can restart. Calculate totals, groups and aggregates over the complete matching selection before slicing pages. Test an update between page one and page two and concurrent paging in two different registered structures.

Use `DatabaseStore(data_root)` for local data. It appends `HBDS/`, discovers models through `structures_manifest.json` and follows each model’s manifest to its saved snapshot. The caller selects the model and can supply `expectedRevision`. Allow the host to inject a provider that lists models and supplies revisioned HBDS snapshots. Demonstrate this with in-memory application data mapped to HBDS types, IDs and links. The same query must work with either provider. [Snapshot store](../hbds_database.py)

## Verify delivery

- Run the existing grammar checks and parse every `.hbq` example. Exercise each documented query family from text to results. Return structured diagnostics for lexical, syntax and type errors with the offending line and column. Give unknown models, stale revisions and unavailable provider capabilities distinct errors. A successful empty query returns a typed empty result.
- Execute the Mail example above and the January letter query through Python and HTTP. Compare recipient IDs with the existing JSON workspace query. The reference population has 15 distinct recipients of normal-priority letters received in January 2026 weighing strictly more than 0.12 kg. Verify the saved report and path examples against their documented answers. [Letter query](../BNF/examples/mail_received_letters.hbq) · [Equivalent JSON request](../BNF/examples/mail_received_letters.json) · [Report examples](../BNF/examples/mail_reports.hbq)
- On **Human And Car Links**, `QUERY "Human"'OBJ'OPSCR("drive")'OFIN'CARD;` must return 10 distinct cars. Run `QUERY ALL(class)'CARD;` on every registered model and on the injected provider. Check that concurrent requests keep their bindings and snapshots independent and that a rejected mixed query/edit packet leaves the saved revision intact.
- Install the built wheel in a clean second application outside both checkouts. Execute the same Mail query in-process, over a WSGI mount and through standalone HTTP using the packaged parser and catalog. Compare IDs, results, revisions and error fields. Include a minimal host example and a regeneration command.
