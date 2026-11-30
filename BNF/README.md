# HBDS query and edit language

Use a TAD as the starting point and an apostrophe to apply each functor. This query asks which items **Arjun Rao** received in **Hyperclass Mail Carrier With Links**.

```text
QUERY "Arjun Rao"["Person"]'ONSC'OINI;
```

`ONSC` returns the incoming object links. `OINI` follows each link to its source. The saved Mail example contains two letters (TR-L052 and TR-L151) and one package (TR-P073). The caller selects the HBDS structure, so the same syntax works with other model vocabularies.

[ANTLR 4 grammar](HBDSQuery.g4) · [Formal BNF](HBDSQuery.bnf) · [Mail queries](examples/mail.hbq) · [Edit example](examples/edit.hbq) · [HBDS and ADT’81 design analysis](DESIGN.md)

## Write a query

| To select | Example |
| --- | --- |
| A class or hyperclass | `"Person"` or `HYPER "Mail"` |
| An attribute on its declaring class or hyperclass | `"Letter"."Format"` or `HYPER "Mail"."Tracking code"` |
| An object or one of its attributes | `"Arjun Rao"["Person"]` or `"Arjun Rao"["Person"]."Last name"` |
| A directed class link | `"Human" "drive" "Car"` |
| A directed object link | `"TR-L052"["Letter"] "receives" "Arjun Rao"["Person"]` |
| A selection by kind, label or stable ID | `ALL(object)`, `EMPTY(classLink)`, `NAMED(prototype,"Dispatch")`, or `REF(kind,"id")` |

End each statement with a semicolon. Use parentheses for functors that take additional operands, as in `"Human"'COUPLE("Car")`. The wildcard in `COUPLE(*)` means all target classes. `OATTN("Last name", equals="Rao")` supplies an attribute and an equality filter. The binder checks which arguments each functor accepts.

`BIND` gives a result a name for reuse in the same request. In **Human And Car Links**, the first statement below finds the 19 drivers. The second returns the other 81 people.

```text
BIND $drivers AS LIST<object> := "Human"'OBJ'OPSCR("drive")'OINI;
QUERY "Human"'OBJ EXCEPT $drivers;
```

Use `UNION`, `INTER` and `EXCEPT` on compatible selections. Functor chains bind first, followed by `INTER`. `UNION` and `EXCEPT` then apply from left to right. Parentheses override that order. The lexer accepts keywords in either case and preserves the original spelling of tokens. Put model names in double quotes, write a literal double quote twice, and use `--` for a comment to the end of the line.

### Who received a normal-priority letter weighing more than 0.12 kg?

The [worked text query](examples/mail_received_letters.hbq) starts with Letter objects, filters by their inherited receipt date and priority, then removes the exact 0.12 kg boundary. Following each qualifying letter’s `receives` links returns each Person once. For **January 1–31, 2026**, the saved example has **15 qualifying letters and 15 distinct recipients**.

Install HBDServlet with `python -m pip install .` from the repository root. Run the text query directly, or use its equivalent JSON request with the same CLI. [Python and HTTP guide](HBDServlet.md)

```sh
python scripts/query_hbds.py --model hyperclass_mail_Carrier_with_links.json --query-file BNF/examples/mail_received_letters.hbq
```

Both dates are inclusive. The [structured JSON request](examples/mail_received_letters.json) uses `0.12000000000000001`, the next representable binary64 number above `0.12`, to express strict comparison on this model’s numeric weights. The text packet uses `EXCEPT`. A report can compare weight directly with `> :minimum_weight`.

### Which people received at least two qualifying letters?

Use `QUERY SELECT` to keep each letter paired with its recipient while filtering and counting. This report uses the first quarter of 2026 and tests the weight directly in kilograms.

```text
QUERY SELECT $person AS person, COUNT(DISTINCT $letter) AS letters
FROM "Letter"'OBJ AS $letter,
     $letter'OPSCRC("receives", "Person")'OFIN AS $person
WHERE $letter."Received date" BETWEEN "2026-01-01" AND "2026-03-31"
  AND $letter."Priority" = "normal" AND $letter."Weight" > .12
GROUP BY $person
HAVING COUNT(DISTINCT $letter) >= 2
ORDER BY letters DESC, person;
```

The saved Mail records give **13 people**. The [seven worked questions](examples/mail_reports.hbq) also cover transit time, a person dispatching and receiving the same letter, the five largest totals, receipt rows, a shortest route and median weight. See the [report and path reference](REPORTS.md) for their expected answers and how the language handles duplicate links, ties and missing dates.

## Edit a TAD

`CREATE`, `UPDATE` and `DELETE` take an explicit kind. A qualified designation identifies an object, its attribute, or the endpoints of a link. `AS $name` captures the newly created identity, including for anonymous objects and parallel links. This example starts in an empty scratch structure.

```text
CREATE class "Depot" AS $depot;
CREATE classAttribute "Depot"."Loading bays" SET type = "number";
CREATE object "North Quay"["Depot"] AS $north;
CREATE objectAttribute "North Quay"["Depot"]."Loading bays" SET value = 3;
UPDATE objectAttribute "North Quay"["Depot"]."Loading bays" SET value = 4;
QUERY $north'OATTN("Loading bays")'VAL;
DELETE objectAttribute "North Quay"["Depot"]."Loading bays";
```

The intended query result is `4`. The final statement clears this depot’s assignment. The class declaration and the effective attribute on the object remain available for a later assignment. An explicit `SET value = NULL` records a known null. [Object-attribute storage](../doc/HBDS_TYPED_STORAGE.md#readable-object-attributes)

| Family | Kinds accepted by all three edit verbs |
| --- | --- |
| Declarations | `class`, `classAttribute`, `classLink` |
| Instances | `object`, `objectAttribute`, `objectLink` |
| Hypercomponents | `hyperclass`, `hyperattribute`, `hyperlink` |
| Embryons | `classEmbryon`, `attributeEmbryon`, `linkEmbryon`, `hyperclassEmbryon`, `hyperattributeEmbryon`, `hyperlinkEmbryon` |
| Composite TADs | `prototype`, `structure`, `oStructure` |
| Additional OpenBEXI entities | `mixedLink`, `relation`, `property`, `set` |

A field can hold a literal, a typed reference, a binding, an ordered array or a record. For example, `CREATE object SET objectClass = $depot AS $other;` allocates a new object without a display name. Use the field names and association roles for the selected kind, such as `value`, `linkTarget`, `embryonOrigin` or `kernel`. `UPDATE` changes only the listed fields. For a collection role its array gives the complete replacement, in order where position is meaningful. Use `REF` for identity and `NAMED` to look up a label within a kind. Each update or deletion target must resolve to exactly one entity.

The short form of `CREATE` also accepts the four chapter 11.1 designations, as in `CREATE "Depot";` or `CREATE "Depot" "serves" "Route";`. `INCLUDE "Depot" INTO HYPER "Facility";` records classification. `ASSOC "Depot"."Loading bays" WITH "Bay survey";` records a chapter 10.7 association once both TADs exist. `DISSOC` removes that association. The [edit packet](examples/edit.hbq) illustrates how a class-level relationship, a realized object link and an association each answer a different question.

## Try it with ANTLR

Run these commands from the repository root with Java 11 or later. Replace the JAR filename with its full path if you downloaded it elsewhere. The first command prints the parse tree for the complete library of 103 Mail examples. Each entry also runs independently in the Query panel. [Download ANTLR 4.13.2](https://www.antlr.org/download/antlr-4.13.2-complete.jar)

```sh
java -cp antlr-4.13.2-complete.jar org.antlr.v4.gui.Interpreter BNF/HBDSQuery.g4 request -tree BNF/examples/mail.hbq
java -cp antlr-4.13.2-complete.jar org.antlr.v4.gui.Interpreter BNF/HBDSQuery.g4 request -tree BNF/examples/edit.hbq
java -cp antlr-4.13.2-complete.jar org.antlr.v4.gui.Interpreter BNF/HBDSQuery.g4 request -tree BNF/examples/mail_reports.hbq
java -jar antlr-4.13.2-complete.jar -Dlanguage=Python3 -visitor -no-listener -Xexact-output-dir -o build/hbds-query/python BNF/HBDSQuery.g4
java -jar antlr-4.13.2-complete.jar -Dlanguage=JavaScript -visitor -no-listener -Xexact-output-dir -o build/hbds-query/javascript BNF/HBDSQuery.g4
```

With `antlr4-python3-runtime==4.13.2` installed, run `python BNF/check_grammar.py build/hbds-query/python` to check the generated parser against the TAD registry, functor names, examples and malformed statements. The checker also recognizes each token stream with the parser productions in the formal BNF. For JavaScript, use `antlr4@4.13.2` and `antlr4.CharStreams.fromString(text)` so diagnostic columns count Unicode code points on both targets.

To compare both parsers, install the matching runtime into the generated JavaScript directory and run the same checks with the second target. These commands were tested with Node 24.

```sh
npm install --prefix build/hbds-query/javascript antlr4@4.13.2
npm --prefix build/hbds-query/javascript pkg set type=module
python BNF/check_grammar.py build/hbds-query/python --javascript-dir build/hbds-query/javascript
```

HBDServlet and the CLI execute the read-only language through the packaged Python parser. The grammar also recognizes edit packets for the separate Edit workflow. [Service guide](HBDServlet.md) · [Edit integration specification](../prompts/hbds_tad_query_language_bnf_antlr_prompt.md)
