# What the ADT’81 parser contributes to the HBDS language

Course page numbers refer to the locally supplied PDFs. The public course lists the HBDS architecture and modeling materials under François Bouillé’s name. [ENSG course index](https://cours-fad-public.ensg.eu/course/view.php?id=44)

The most consequential choice is what an expression returns. In the Rust parser a qualified object attribute can denote its value, and a pair of objects around a relation name can test whether that relationship holds. Either form followed by an apostrophe can also start a functor chain. OpenBEXI needs the actual TAD identities for the diagram, inverse traversal and editing. Its `QUERY` therefore returns the designated TADs. Ask for `VAL` to read values or `CARD` to count matches. A class link can have zero realizations, and parallel object links with identical displayed endpoints can have distinct IDs. [Rust expression rules][expressions] · [Functor prefix and invocation][calls] · [OpenBEXI storage](../doc/HBDS_TYPED_STORAGE.md)

For example, in the saved Mail structure the following first selects the **object attribute** inherited by one letter. The second returns the string **TR-L170**. The third starts with an **object link** and returns its target, **Arjun Rao**.

```text
QUERY "TR-L170"["Letter"]."Tracking code";
QUERY "TR-L170"["Letter"]."Tracking code"'VAL;
QUERY "TR-L052"["Letter"] "receives" "Arjun Rao"["Person"]'OFIN;
```

## Where syntax ends and HBDS semantics begin

| Evidence | Decision for OpenBEXI |
| --- | --- |
| The Rust `designation`, `adt` and `functor_expression` rules recognize the object’s class in brackets, the declaring owner before a dot, the two ordered endpoints of a link and repeated apostrophes. | Preserve these visible forms. A quoted positional argument takes its meaning from the functor signature. In `COUPLE("Car")` it supplies a target class. In `OATTN("Last name")` it supplies an attribute name. `NAMED` and `REF` also reach embryons, structures and anonymous entities. [Designation rules][designations] · [Invocation rules][calls] |
| The upstream lexer retains the source spelling and position, recognizes keywords case-insensitively, chooses the longest symbol and treats doubled quotes as one literal quote. Its comments have a closing double hyphen on the same line. | Fold grammar keywords, functor names and binding names in ASCII. Preserve model labels, IDs and string values. OpenBEXI uses line comments from `--` through end of line. Consume the entire request and report the offending span, including errors in the final statement. [Lexer and tests][lexer] · [Parser entry points][entry] |
| Chapter 11.1 checks the starting kind, the connection between successive functors and the result receiver. Chapter 11.5 passes identities through direct, inverse and homogeneous traversals and removes duplicate identities. | Parse arbitrary registered operation names, then bind and type-check every step. In Mail, `ONSC` changes object → object link and `OINI` changes object link → object. In `BIND $x AS LIST<object>`, the receiver checks the last result. Preserve directional views and attribute provenance through set operations. Two distinct attributes with the same numeric value still contribute twice to a sum. [Chapter 11.1, pp. 19–25][anreq] · [Chapter 11.5, pp. 28–39][mfct] |
| The Rust statement dispatcher handles creation, lifecycle changes, `LET`, `ASSERT`, `SPECIFY`, inclusion and association separately. Chapter 11.1 gives state transitions for four named base TADs and illustrates `MODIFY` on a declaration. | Keep the four historical short creation designations. Typed CRUD extends this syntax to all stored kinds. Route class metadata to declarations, an object’s value to its effective attribute, and a realized link to an object-link record with two endpoints and a compatible declaration. `DELETE` removes a record or assignment in the next saved revision. Historical `DESTROY`, `RESUR` and `PURGE` describe a different lifecycle. [Rust edit dispatcher][statements] · [Worked store program][schema] · [Chapter 11.1, pp. 11–17][anreq] |

## Association, inclusion and ordinary links

An association can give a TAD a counterpart of another kind. The declaration `"Depot"."Loading bays"` can be associated with the class `"Bay survey"`. Its `AC_ASS` answer is that class. An individual depot’s bay-count attribute can then be associated with a particular survey object belonging to that class. The same prerequisite applies to a realized object link and an object of the class associated with its link declaration. For each instance association, check the owning declaration and the class of the target object. [Chapter 10.7, pp. 14–17][associations]

The worked diagrams on pp. 28–34 build up attributes on links and attributes on attributes through these counterparts. Suppose `"Depot" "serves" "Route"` is associated with the class `"Service period"`. A particular service link is associated with an object of that class, which carries its start date. This query first selects the realized link, follows the lowercase-ell functor `lO_ASS` to the period object, then reads its date. [Chapter 10.7, pp. 28–34][associations]

```text
QUERY "North Quay"["Depot"] "serves" "Harbour loop"["Route"]'lO_ASS'OATTN("Start date")'VAL;
```

An object’s owning class, the members of a hyperclass and the class associated with an object answer three different questions. Keep `OBJOF`/`OBJ`, `CONT`/`CONTOF` and `OC_ASS`/`CO_ASS` independently testable. `INCLUDE … INTO` and `EXCLUDE … OUTOF` change classification. For a class and hyperclass pair, the container holds the member through the stored inclusion role. The editor must recalculate affected inherited projections. Ordinary class inheritance has its own directed role. The hidden counterpart in the system class C₀ is reserved. [Chapter 10.7, pp. 12–13, 18–27][associations] · [Typed roles](../hbds_typed_graph.py)

The Rust parser accepts explicit pairs for `ASSOC` and `DISSOC`. The course also illustrates systematic association and propagation. The OpenBEXI syntax distinguishes their scopes in a single statement each.

| Form | Intended effect |
| --- | --- |
| `ASSOC $source WITH $target;` | Record one legal typed pair. Resolve both endpoints. An author can create a new counterpart earlier in the same packet. |
| `ASSOC OBJECTS OF "Mollusque" WITH CLASSES;` | OpenBEXI shorthand for the course’s loop over the current objects. Give each object its corresponding class. `HYPERCLASSES` selects the other documented variant. Reuse existing association identities and report name collisions. |
| `ASSOC "Mollusque" WITH HYPER "MOLLUSQUE" OBJECTS WITH CLASSES;` | Associate the class with the hyperclass and place each object’s corresponding class within that hyperclass. `OBJECTS WITH HYPERCLASSES` selects corresponding hyperclasses. |
| `DISSOC $source FROM $target;` or `DISSOC $source FROM ALL;` | Remove the specified association or all eligible associations of that source. Both endpoints keep their identities. Remove propagated facts only after accounting for their other independent origins. |

The upstream store documents retaining pairs and identifies association retrieval as a gap. Chapter 10.7 p. 27 supplies the fourteen directional functors. OpenBEXI’s current catalog and storage role table also require an extension for these facts. Record them explicitly, including provenance for propagation. [Rust association parser][assoc-parser] · [Upstream HBDS notes][upstream-hbds] · [Chapter 10.7, pp. 20–27][associations] · [All fourteen signatures](../prompts/hbds_tad_query_language_bnf_antlr_prompt.md#chapter-107-associations)

## Applying an edit

The parse tree records the requested kind, target and fields. The binder must check that each field is writable for that kind. For example, an object link can change a compatible endpoint through `linkTarget`. Domain payload belongs to the related objects or to a modeled event with its own attributes. A group uses ordered component references, an embryon can retain an origin, and an O-structure needs one kernel object and one containing structure occurrence. Validate these constraints against the final graph of the packet so mutually dependent records can be created together. [Typed representation and validation](../doc/HBDS_TYPED_STORAGE.md#validation-and-value-preservation)

An Edit request operates on one selected model and expected revision. References resolve in statement order against its staged data. A rename retains the identity, and deletion with surviving required references reports the dependent TADs. Publish one complete revision after validation. Query and Tests can reuse the same parser with a read-only statement policy. The compiler, virtual machine, simulation, and rule languages in Embryo Systems are outside this grammar’s scope. [Snapshot writer](../hbds_database.py) · [Implementation and verification prompt](../prompts/hbds_tad_query_language_bnf_antlr_prompt.md)

[entry]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs#L206-L249
[statements]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs#L1026-L1037
[assoc-parser]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs#L1382-L1408
[designations]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs#L1474-L1544
[expressions]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs#L1675-L1776
[calls]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/parser.rs#L1832-L1850
[lexer]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/src/lexer.rs
[schema]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/crates/adt81/tests/corpus/run/store/schema.adt
[upstream-hbds]: https://github.com/nrdufour/embryo-systems/blob/b4759faa8f07d7a12fe4d9fb50e48fd4d6e22949/docs/hbds.md#the-model
[associations]: ../doc/10_7_-_Mecanismes_associatifs_entre_TAD.pdf
[anreq]: ../doc/11_1_-_L_analyseur_de_requetes.pdf
[mfct]: ../doc/11_5_-_Le_moteur_de_foncteurs.pdf
