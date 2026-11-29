# Chapter 10.4 disposable fixture audit

The CREATE cases in `workspace.chapter_10_4_encodings` derive temporary snapshots from the full catalog fixture. Their domain is an abstract containment graph. They answer whether two encodings of a fact give the same owners, directed pairs and group members. The registered Mail population supplies the postal-domain acceptance cases. [Structure review procedure](../../../../prompts/hbds_structure_creation_and_audit_prompt.md)

| Chapter 10.12 check | Outcome and evidence |
|---|---|
| 1. Duplicate information, pp. 6–7 | Pass. `ON` has one object ID. Two inclusion paths produce the same projected attribute ID. |
| 2. Attribute owner, pp. 8–9 | Pass. `h_leaf` belongs to `H`. Its value for `ON` belongs to that object. |
| 3. Attribute level, p. 10 | Pass. The concrete class and the declaration owner are independently recoverable. |
| 4. Attribute standing for a class, p. 11 | Pass. The target of `ONtoD` is an object reference. |
| 5. Applicability, pp. 12–13 | Pass. Membership makes the shared attribute applicable to `C` and `N`. |
| 6. Link standing for a class, p. 14 | Not applicable. The fixture has directed incidence and carries no event-specific fields. |
| 7. Unjustified grouping, p. 15 | Pass within the fixture. `H` supplies shared attribute and link declarations to the chosen members. |
| 8. Individualization, p. 16 | Pass. The lookup for `ON` returns that individual from the `N` collection. |
| 9. Individual as class, p. 17 | Pass. `N` is the type and `ON` is its sample object. |
| 10. Class and hyperclass, p. 18 | Pass. The object belongs to `N`. The queries distinguish direct classes, hyperclasses and nested classes. |
| 11. Whole and parts, p. 19 | Pass. Attribute and multilink composition have their own associations, distinct from class membership. |
| 12. Multiple inheritance, p. 20 | Pass. The homonymous attributes retain separate IDs. Compatible paths to one declaration deduplicate. |

The acceptance checks reopen each saved snapshot, compare both correspondence directions, verify a reverse-oriented link component and exercise the named collection lookup. `workspace.legacy_typed_collections` additionally checks a generation with the earlier physical layout and its subsequent save.
