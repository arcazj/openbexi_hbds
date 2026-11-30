# HBDServlet

`HBDServlet` executes HBDS query text in Python or over HTTP. Each request selects one registered structure and reads one saved revision. Install the package from the checkout with `python -m pip install .`. The wheel contains the generated Python lexer, parser, visitor and functor catalog. Java is used only for regeneration.

## Embed or serve

```python
from hbdservlet import HBDServlet

with HBDServlet(data_root="/srv/my-app") as hbds:
    answer = hbds.query("hyperclass_mail_Carrier_with_links.json", """QUERY HYPER "Mail"'CONT;""")
    print([item["name"] for item in answer["results"][0]["items"]])
    # ['Letter', 'Package']
```

The local registry in that example is `/srv/my-app/HBDS/structures_manifest.json`. A Python host can mount the bound callable `hbds.wsgi_app` in its WSGI router and keep the service alive for the host’s lifetime. For example, a WSGI server can import `application` from this module.

```python
from hbdservlet import HBDServlet

service = HBDServlet(data_root="/srv/my-app")
application = service.wsgi_app
```

Start a standalone server from a directory containing `HBDS/` with `python -m hbdservlet --data-root . --port 8000`. The model list is at `GET /api/models`. To discover functors for one revision, use `GET /api/models/{name}/capabilities`. Send UTF-8 JSON to `POST /api/models/{name}/query`. The existing OpenBEXI server accepts text at its model query endpoint alongside its structured JSON queries.

For the same Mail query, save this body as `query.json`.

```json
{"text": "QUERY HYPER \"Mail\"'CONT;"}
```

```sh
curl -H "Content-Type: application/json" --data-binary @query.json http://127.0.0.1:8000/api/models/hyperclass_mail_Carrier_with_links.json/query
```

The CLI also accepts files such as `python scripts/query_hbds.py --model hyperclass_mail_Carrier_with_links --query-file BNF/examples/mail_reports.hbq`. [Grammar and designations](README.md) · [Report and path examples](REPORTS.md)

## Bind application values

```python
query = """
QUERY SELECT DISTINCT $person AS recipient
FROM "Letter"'OBJ AS $letter,
     $letter'OPSCRC("receives", "Person")'OFIN AS $person
WHERE $letter."Received date" BETWEEN :start_date AND :end_date
  AND $letter."Weight" > :minimum_weight AND $letter."Priority" = :priority
ORDER BY recipient;
"""
with HBDServlet(".") as hbds:
    result = hbds.query("hyperclass_mail_Carrier_with_links", query, parameters={
        "start_date": {"type": "date", "value": "2026-01-01"},
        "end_date": {"type": "date", "value": "2026-01-31"},
        "minimum_weight": 0.12, "priority": "normal",
    })
    print(result["results"][0]["total"])  # 15
```

Python and HTTP accept JSON scalar values or a `{"type": ..., "value": ...}` envelope. Supported types are `string`, `number`, `integer`, `boolean`, `date` and `null`. Dates use valid `YYYY-MM-DD` strings. Parameters are case-insensitive and bind as data. `BIND $name` defines a typed variable scoped to the current packet. A packet containing an edit is rejected before query evaluation.

Selections return `items`, reports return typed `columns`, `rows` and per-row `sources`, and paths return ordered `objects` and oriented `links`. Scalars return `value`. `size` defaults to 25 and accepts 1–200. Page each tabular or selection result using `offset` and the first response’s `revision` as `expectedRevision` (`expected_revision` in Python). HTTP 409 signals that the client should restart. Counts and aggregates use the complete selection. HTTP errors use `error.code` and `error.message`. Language diagnostics include a one-based line and zero-based Unicode column.

The binder checks named classes, hyperclasses, attribute ownership, functor inputs and directed relationships against the selected saved structure. For example, `QUERY "Person"'OBJ'OPSCR("receives");` reports that Person has no outgoing receipt relationship in Mail. Use `ONSCR("receives")` to follow incoming receipts. A valid weight filter with no matching letters returns an empty selection. `NAMED(kind,"label")` searches by label and can also return an empty selection.

## Supply host-owned data

Inject an object implementing `list_structures()`, `metadata(name)` and `load_snapshot(name)`. Supply an immutable model, manifest structure ID, metadata revision and typed graph in the same format as `DatabaseStore.load_snapshot`. Publish changed data with a new revision. `MemoryProvider` copies and validates snapshots on publication.

```python
from hbds_database import DatabaseStore
from hbdservlet import HBDServlet, MemoryProvider

snapshot = DatabaseStore(".").load_snapshot("human_and_car_links")
provider = MemoryProvider({"fleet": snapshot})
with HBDServlet(provider=provider) as hbds:
    print(hbds.query("fleet", """QUERY "Human"'OBJ'OPSCR("drive")'OFIN'CARD;""")["results"])
```

A provider declares chapter 10.7 coverage with `tad-associations-v1` in `typedGraph.requiredFeatures`. Store individual typed pairs as `role: "tadAssociation"`, oriented in the forward direction given by the language signatures. Each pair supports both direct and inverse traversal. Object-attribute and object-link counterparts require the corresponding declaration to be associated with the target object’s class. An older revision without the feature reports `unsupported_capability`. A revision declaring it with no matching facts returns a typed empty selection. [Association signatures](../prompts/hbds_tad_query_language_bnf_antlr_prompt.md#chapter-107-associations)

A complete instance snapshot supplies both `object` and `objectLink` arrays, including empty arrays for a known empty population. If either array is omitted, the service exposes metadata queries and reports `unsupported_capability` for instance queries. A host can also set `snapshot["capabilities"] = {"instanceData": False}` or supply a `functors` list to restrict the operations it offers. An exclusion query that needs unavailable data produces a capability error even when its input is empty.

## Regenerate and verify

```sh
python BNF/generate_python.py /path/to/antlr-4.13.2-complete.jar
python BNF/check_grammar.py hbdservlet/generated
python tests_and_integration/scripts/hbdservlet_test.py
python -m pip wheel . --wheel-dir dist
python tests_and_integration/scripts/hbdservlet_wheel_test.py dist
```
