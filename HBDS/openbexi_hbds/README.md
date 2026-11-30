# OpenBEXI HBDS application catalog

The application can query this structure to answer “Which example library belongs to Query, and which model should run its examples?” The production registry locates `openbexi_hbds` on disk. The catalog then supplies application metadata through the same HBDServlet used for domain queries. The query programs live in their authored `.hbq` files. [Registry](../structures_manifest.json) · [Committed manifest](manifest.json) · [Query panel implementation prompt](../../prompts/hbds_query_panel_hbdservlet_prompt.md)

| Class | Properties and identity | Current population |
| --- | --- | --- |
| Application section | `Name` is the display label and `Route` is the shell fragment. Each section retains its own object UUID. | Models, Edit, Tests, Query and Help |
| Query library | `Name` labels a collection of query programs. `Role` records its use and `Resource path` locates its file relative to the application root. | Mail examples (`examples`) and Mail reports (`reports`) |
| Structure reference | `Structure ID` is the exact case-sensitive key of a registered domain structure. Both libraries share one local reference object. | `hyperclass_mail_Carrier_with_links` |

`Application section → catalogs → Query library` assigns a library to a section. `Query library → targets → Structure reference` declares where its queries run. In the inverse direction a structure reference identifies all its libraries, and a library identifies the sections that catalog it. The four realized links record those assignments. The seed records the two libraries intended for Query. [Shell sections](../../js/hbds_shell.js) · [Mail examples](../../BNF/examples/mail.hbq) · [Mail reports](../../BNF/examples/mail_reports.hbq)

## Discover the Mail examples

Run this against `openbexi_hbds` through Python or the model query endpoint.

```text
QUERY SELECT $library."Resource path" AS resource, $target."Structure ID" AS model
FROM "Query"["Application section"]'OPSCR("catalogs")'OFIN AS $library,
     $library'OPSCR("targets")'OFIN AS $target
WHERE $library."Role" = "examples";
```

The result contains one row with `BNF/examples/mail.hbq` and `hyperclass_mail_Carrier_with_links`. Submit the chosen program in a second request to that registered model. For a counterexample, starting from `"Edit"["Application section"]` and following `'OPSCR("catalogs")'OFIN` returns an empty object selection. Each request uses the revision of its own structure. [Service guide](../../BNF/HBDServlet.md)

## Creation and audit

**CREATE, followed by verification of the saved revision.** The scope is shared, publicly readable application metadata. The profile is the production JSON store with embedded schema, named attributes and minimal collections. Revision `abdc1c4778f798d328c9ad75b5ee7a89da82db1b65301bd2cf6bda81d00b62d8` contains three ordinary classes, six string attribute declarations, two directed link declarations, eight objects, seventeen attribute values and four object links. Object and link UUIDs are permanent. [Audit procedure](../../prompts/hbds_structure_creation_and_audit_prompt.md) · [Storage profile](../../doc/HBDS_JSON_DATABASE.md)

Page numbers below refer to the PDF pages. [Chapter 10.12, *Les erreurs à éviter*](<../../doc/10_12 - Les erreurs a eviter.pdf>)

| Chapter 10.12 check | Result | Evidence in this revision |
| --- | --- | --- |
| 1. Duplicate information, pp. 6–7 | Pass | Both `targets` edges end at the same Mail reference. Query text has one owner, its resource file. |
| 2. Unclear attribute owner, pp. 8–9 | Pass | The resource path and role describe a particular library. Neither varies with a user's query execution. |
| 3. Attribute at the wrong level, p. 10 | Pass | Each section owns its route. Each library owns its own resource path. |
| 4. Attribute representing a class, p. 11 | Pass | The Mail target has a shared reference object and realized links. Its registry key is the lookup value at the boundary between the two structures. |
| 5. Inapplicable attributes, pp. 12–13 | Pass | Every section has a route, every library has a role and resource, and every target reference has a registry key. |
| 6. Link representing a class, p. 14 | Pass | Each assignment records one pair of identities. The reviewed scope has no dated attachment, execution or other occurrence with properties of its own. |
| 7. Unjustified grouping, p. 15 | Pass | Section, library and reference each classify individuals with the same purpose and properties. |
| 8. Objects cannot be individualized, p. 16 | Pass | The five shell destinations, two authored resources and one registry target can each be reidentified. |
| 9. Individual modeled as a class, p. 17 | Pass | Query and Mail examples are objects of ordinary classes. The Mail target is one instance of a general reference class. |
| 10. Class versus hyperclass, p. 18 | Pass | The three populations are concrete. A shared string label alone would give insufficient grounds for a hyperclass. |
| 11. Whole versus hyperclass of parts, p. 19 | Pass | `catalogs` expresses the section-to-library relationship. Both endpoints retain separate identities. |
| 12. Incompatible multiple inheritance, p. 20 | Not applicable | The committed membership and inheritance arrays are empty. |
| Chapter 10.11, pp. 5–23 | Pass | The inventory comes from shell routes, real query files and a registry entry. The discovery query and Edit counterexample exercise the resulting design. [Modeling method](<../../doc/10_11 - Methodologie de modelisation.pdf>) |
| Chapters 10.1 and 10.2 | Pass | Stored declarations, values and directed object links distinguish all six base TADs. `OPSCR` selects realized outgoing links for a declaration and `OFIN` follows their destination. [Base TADs, pp. 5, 13–20](../../doc/10_1_-_TAD_de_base.pdf) · [Basic functors, pp. 17, 35–37](../../doc/10_2_-_Les_foncteurs_de_base.pdf) |

**Verdict.** The saved revision conforms within this scope. The model, manifest and naming validators passed. Python and the normal application HTTP server both resolved the Mail example library. In the browser, all three class boxes were visible and selecting Query library returned its two objects. Desktop startup seeded the catalog in both a fresh workspace and an existing one, preserved a customized model, and retained catalog identities and revision on the second start. [Service regression](../../tests_and_integration/scripts/hbdservlet_test.py)
