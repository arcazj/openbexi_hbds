# Build three query controls with one results section

In the OpenBEXI HBDS **Query** workspace, let a user paste any read-only query supported by HBDServlet, run it against the selected registered structure, and see the answer directly below the text area. On **Hyperclass Mail Carrier With Links**, the user can also start from a worked example.

## Use the embedded HBDServlet

Use the HBDServlet that `HBDSLocalServer.text_queries` already creates with the application's database provider. The normal OpenBEXI server or desktop launcher should provide the editor and execution together on one port. Verify that the supported source installation and desktop distribution include the generated Python parser, the pinned ANTLR runtime, the functor catalog and the example assets. [Server](../server.py) · [Python service contract](../BNF/HBDServlet.md) · [Windows packaging](../scripts/build_windows.py)

Read `GET /api/models/{name}/capabilities` for the selected registered model and use the existing `queryServerDatabase` client to send `POST /api/models/{name}/query`. Submit the verbatim text and any typed parameters to the service. Show the saved model and revision being queried, especially when the diagram comes from an Edit draft. For an unsaved structure, offer the existing saved-model selector. If only the static site is running, keep the editor and examples available for reading and copying, explain how to open the local application for execution, and retain the existing offline visual builders. If a connected server reports `query_runtime_unavailable`, show the setup action for its Python environment. Re-enable Run when the service and model are available. [API client](../js/hbds_server_api.js)

At startup the registry locates `openbexi_hbds`. Keep using the desktop launcher's existing workspace seeding for fresh installs and upgrades. Use the application catalog to discover the Query section's libraries with role `examples`. Match their target `Structure ID` to the selected model, then submit the chosen program to that model in a second request. Read the library resource relative to the application's base URL, including on a project subpath. Serve and package the cataloged example files explicitly. A model with no available library still accepts pasted queries. [Application catalog and discovery query](../HBDS/openbexi_hbds/README.md) · [Production registry](../HBDS/structures_manifest.json)

## Use one results section for all three query controls

In the right pane, show **Meta Query Builder**, **Instance Query Builder**, **Run a HBDS query** and one shared results section, in that order. All three controls stay visible. The shared section shows exactly one of **Meta results**, **Instance results** or **HBDS query results**, according to the active control. Returning to a control restores its current answer. Keep the functor reference accessible as a disclosure.

Provide a labeled multiline `<textarea>` where the user can type, paste, edit, select and copy a complete query. A user with a registered model selected can paste directly into this field. **Run query**, Ctrl+Enter or Cmd+Enter submits its full contents. Plain Enter inserts a newline. The searchable example picker is optional. Choosing an example loads its editable text and explains the question it answers. Preserve drafts when browsing the picker or changing models, and keep typed parameters in an expandable control.

Show progress, the answer or an explanation in **HBDS query results**. Check the whole packet against the selected saved structure. An unknown declaration, inapplicable attribute, incorrectly directed named relationship, incompatible functor or missing capability should identify the problem and its source position. A legal query with no matching instances should return an empty result. Keep the submitted text in view so the user can revise it and run it again. Show each result of a multi-statement packet in execution order. Render selections, values, scalars, report columns and rows, and ordered paths with oriented links. Show counts, typed empty results and a Copy JSON action. Use the existing result pagination with the returned revision as `expectedRevision`. On a revision conflict offer a fresh run. Ignore late responses from an earlier selection, model or run. For a syntax or binding error, show its code and message and place the cursor at the reported line and column. The service reports one-based lines and zero-based Unicode columns.

Use existing diagram highlights and legacy in-class object navigation for locatable references from the displayed result. A report row can expose source references and a path can expose ordered objects and links. Indicate when a result is a scalar or has no diagram representation. All location actions must apply to the matching structure and revision. Preserve the visual builders' results, gentle class focus, Escape/canvas restoration and read-only diagram behavior.

## Add 100 selectable examples to mail.hbq

Add **100 new, distinct, read-only worked examples** to `BNF/examples/mail.hbq` and retain its original examples. Give each entry a stable identifier, a short question as its title, a topic, and independently runnable HBDS text. The following entry illustrates how to carry the metadata in ordinary HBDS line comments.

```text
-- @example mail-direct-members
-- @title Which classes are direct members of Mail?
-- @topic Metadata
QUERY HYPER "Mail"'CONT;
```

An entry extends to the next example header or end of file. Keep local `BIND` statements together with their consuming `QUERY`. Recognize headers on complete comment lines and preserve quoted text, ordinary comments and statement boundaries. Keep the entire file usable by the existing CLI and parser with unique packet-level binding names and runnable literal defaults. Derive the picker from this file, so editing an example updates what the user sees and executes. [Mail source](../BNF/examples/mail.hbq) · [Grammar](../BNF/HBDSQuery.g4)

Cover metadata discovery, inherited declarations and values, directed and inverse links, object identities, multi-step functor chains, set operations and exclusions, date and numeric boundaries, correlated reports, grouping and aggregates, and shortest paths. Use the saved Mail model's capabilities and actual data. Include the January normal-priority letters weighing strictly more than 0.12 kg, Arjun Rao's received items, and J surnames with no non-fragile or uninsured package receipts. Each example should teach a distinct operation or answer a distinct question, including meaningful empty and boundary cases. [Worked reports](../BNF/REPORTS.md)

## Verify delivery

1. Parse every entry and the complete file against the formal BNF and generated parser. Execute every selectable example individually through the embedded HTTP endpoint on the same saved Mail revision and compare it with the Python API. Check a meaningful expected value, identity, count, orientation or empty result for each example from fixture data or a verified independent reference.
2. Demonstrate that `CONT` returns Letter and Package, the January query returns 15 distinct people, and the package-exclusion query returns Malik Johnson on the reference population. Run a model-independent query against Human And Car Links as well. Include a pasted parameterized packet, a packet containing an edit, an unavailable capability, paging and a model change while a request is pending.
3. In the actual right pane, verify the order of all four sections and that exactly one results heading is visible on desktop and at a narrow viewport. Start with a blank editor on Mail. Paste `QUERY HYPER "Mail"'CONT;` and `QUERY "Letter"'OBJ'CARD;` on separate lines and run them together. The editor must show **Letter** and **Package** as the first result and **180** as the second on the reference population. Switch builders and confirm the editor stays accessible. Check example selection, keyboard execution, error positioning, result navigation, diagram highlighting, server disconnect/reconnect, and static hosting under a subpath. Run the existing functor regressions and a packaged-app smoke test. Report the commands, fixture revision and observed results.

If the implementation requires a change to any HBDS structure, apply the repository's creation and audit prompt and verify the saved revision. [Structure audit procedure](hbds_structure_creation_and_audit_prompt.md)
