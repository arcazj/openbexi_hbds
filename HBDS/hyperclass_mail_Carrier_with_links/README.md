# Hyperclass Mail Carrier With Links

Use this registered example to navigate from a mail item to its dispatching assignment, the person holding that assignment and the people who received the item. The same diagram also supplies a positive example for each of the 141 canonical HBDS functors.

The directory contains 144 fictional people with ordinary given names and surnames. Select letter **TR-L170** to see its dispatch from **EMP-007**, held by **Nora Bennett**, and its receipt by **Elena Morales**. Its printed destination is 12 Garden Avenue, Alderbrook. The carrier and recipient are separate Person objects with permanent identities.

## Read the diagram

**Mail** contains **Letter** and **Package**. Each inherits seven scalar declarations and the **Transit dates** group. The group's ordered components are the existing Sent date and Received date declarations. Select a concrete class to browse its objects inside the legacy shape. Select an object to inspect its local and inherited attributes.

**Postal Party** contains **Person** and the **Organization** hyperclass. Organization contains **Post Office**. An individual or an office can originate correspondence or be its intended addressee. The **addressing** multilink groups these two roles. Actual receipt has its own declaration, shown as **is received by** and retained under the query name `receives`. The sample supplies dispatch and receipt records. The addressing declarations illustrate potential relationships.

**Carrier Assignment** holds Employee ID and Delivery route. Follow **held by** to the Person or **based at** to the Post Office. The separate identities let a person receive correspondence while holding an assignment. The 24 original carrier object IDs now identify assignments and retain their dispatch links. The personal details moved to 24 Person records because the original carrier and recipient directories had disjoint recorded full names and phone numbers. The two office names come directly from the original assignments.

| Stored population | Count |
| --- | ---: |
| Letter / Package | 180 / 120 |
| Person / Carrier Assignment / Post Office | 144 / 24 / 2 |
| Objects | 470 |
| Dispatch / receipt links | 282 / 254 |
| Assignment holder / office links | 24 / 24 |
| Assigned attribute values | 4,022 |

The original 536 dispatch and receipt edges keep their IDs and endpoints. Each office name is stored once. The 300 items include 239 delivered, 30 in transit and 31 drafts. A missing contact field on a newly migrated person remains unassigned. Draft `M-L003` has an explicitly null Received date. [Historical object and link evidence](../../tests_and_integration/fixtures/hbds_json/hyperclass_mail_Carrier_with_links/expanded.json) · [New identity mappings](../../scripts/mail_reference_ids.json)

## Try a query

In Query mode, select a hyperclass to run `CONT` or a class to run `OBJ`. Use the Meta Query Builder for declarations and the Instance Query Builder for objects and assigned values. The saved workspace also offers typed starting elements such as prototypes, occurrences and concepts. Exact typed operands for every example are available through the exercise command below.

| Start | Steps and operands | Expected answer |
| --- | --- | --- |
| Carrier Assignment | `COUPLE` with target Letter, then `EFF` | One inherited `sends` declaration, then 170 actual dispatch edges. Swapping the class operands yields zero declarations. |
| Letter `M-L002` | `ONSCR(sends) → OINI → OPSCR(held by) → OFIN` | Avery North and Morgan South. The intermediate results identify their assignments. |
| Letter `M-L002` | `OPSCR(receives) → OFIN` | Alex Reed and Sam Lake. Draft `M-L003` yields zero recipients. |
| Postal Party | `CONT`, `HCONT` or `CONTN` | Direct ordinary member Person, direct hyperclass member Organization, or both ordinary descendants Person and Post Office. |
| Mail's Transit dates | `HACOMP` | Sent date and Received date. `ACOMP` works on Letter's effective group and `OACOMP` works on an individual item's group. |
| Mail's addressing hyperlink | `HMLCOMP` | Originator and addressee. From the Letter-to-Person addressing projection, use `MLCOMP → ILINKOF` to locate both original hyperlinks. |
| Postal dispatch template | `STRUCT → OSTRUCT → OSKER` | Letter `M-L001`, the kernel object of the worked dispatch. `OSCOMPOBJ` on that occurrence returns its dispatching assignment. |
| Weight of `M-L001` and `M-P001` | `VAL → SIGMA` | 1.22 kg, the sum of 0.02 and 1.2 kg. |
| Package | `OBJ → OATTN(Received date, 2026-01-01 through 2026-01-31) → OATTOF → OPSCR(receives) → OFIN` | 30 distinct people. |

To see all recipes, print one as a revision-pinned request, or execute it, run these commands from the repository root.

```powershell
py -B tests_and_integration/scripts/mail_functor_test.py --list
py -B tests_and_integration/scripts/mail_functor_test.py --show EHLG
py -B tests_and_integration/scripts/mail_functor_test.py --show COUPLE | py -B scripts/query_hbds.py --model hyperclass_mail_Carrier_with_links
py -B tests_and_integration/scripts/mail_functor_test.py
```

The last command checks a specific typed result or scalar for each canonical functor and each of the 14 application extensions. The exact-chain control checks compound relationships, groups and realizations. A temporary copy verifies that a historical dispatcher's existing Person ID can receive mail without creating a second person. [Runnable examples and expected identities](../../tests_and_integration/scripts/mail_functor_test.py)

## Modeling audit

**Scope.** CREATE for the revision and AUDIT for its read-back. The example models correspondence, assignment and office directories, and an illustrative reusable dispatch template with an addressing component. Its sources are the earlier registered directory and item records plus the explicitly constructed teaching examples. The typed graph stores templates, structures, occurrences, ordered components and concept mappings. The legacy drawing shows their physical class, attribute and link declarations. The manifest selects the committed metamodel and data. Existing file aliases such as `mail_Carrier.json` still resolve through that manifest. [Registered manifest](manifest.json) · [Audit procedure](../../prompts/hbds_structure_creation_and_audit_prompt.md)

**Reviewed revision.** `g00000011-abe40cb9` / `901e3fa9571be58f4a98c6bcb5538f91bd84f9211091fc45743f6d99d12508b2`. The directory revision retains all 470 object IDs, 584 directed links and 4,022 assigned attribute values. The audit tracks the renamed people and offices and the printed address changes. [Population audit](../../doc/HBDS_HUMAN_CAR_AND_MAIL_AUDIT.md#residential-reference-populations)

| Chapter 10.12 case and PDF pages | Status and evidence |
| --- | --- |
| 1. Duplicate information, 6–7 | **Pass.** Name and phone belong to one Person. Each assignment has one recorded `held by` edge. The disposable overlapping-role test uses one Person ID for both receipt and employment. |
| 2. Attribute ownership, 8–9 | **Pass.** Employee ID and route describe an assignment. Sent and Received date describe the item lifecycle. Individual handoff dates would require their own occurrences. |
| 3. Wrong level, 10 | **Pass.** Each item owns its Weight. Each package owns its three Dimensions. The `Transit dates` group references both original fields. |
| 4. Attribute representing a class, 11 | **Pass.** Alderbrook Main Post Office and Pinehaven Branch Post Office are individual records. `based at` identifies the office of an assignment. Delivery route is an administrative label at this scope. |
| 5. Partially applicable properties, 12–13 | **Pass.** Package owns Dimensions, Contents, Fragile and Insurance. Letter owns Format, Stamp and printed addresses. Both support all Mail declarations. |
| 6. Link representing a class, 14 | **Pass.** An assignment has a permanent identity and employment properties. Its holder and office are explicit directed links. Dispatch and receipt identify participation at the item level. |
| 7. Unjustified grouping, 15 | **Pass.** Both Postal Party branches can occupy the originator or addressee role. The addressing multilink groups these two distinct declarations. |
| 8. Non-individualized objects, 16 | **Pass.** All 300 Mail IDs identify individual items. Assignment IDs and the two distinct directory names identify the worked employment and office records. |
| 9. Individual represented as class, 17 | **Pass.** Alderbrook Main Post Office and Pinehaven Branch Post Office instantiate Post Office. Avery North instantiates Person. |
| 10. Class versus hyperclass, 18 | **Pass.** Postal Party and Organization group types. The two offices and 144 people inhabit ordinary classes. |
| 11. Whole versus family of parts, 19 | **Pass.** A Post Office is a kind of Organization. The worked dispatch is an O-structure with its own kernel, component object and addressing occurrence. |
| 12. Incompatible inheritance, 20 | **Pass.** Post Office inherits Postal Party's potential link roles through Organization. `INTERS` verifies the shared ordinary descendant. No conflicting declarations occur in the membership chain. |

| Additional guidance and PDF pages | Status and evidence |
| --- | --- |
| 10.1, pp. 30–36 and 10.2, pp. 33–39 | **Pass.** One declaration for dispatch projects onto Letter and Package. `EFFOF` identifies the concrete definition of an actual dispatch, and `EFF` recovers the edges for that endpoint pair. |
| 10.3, pp. 6–17, 10.4, pp. 8–21 and 10.5, pp. 5–8 | **Pass.** Reusable dispatch and addressing templates have separately identified embryons, skeletons and occurrences. Navigation from template to structure to occurrence reaches the named item. |
| 10.8, pp. 6–13 | **Pass.** Weight declares kilograms and Dimensions declares centimetres. Insurance has a numeric value. The source supplies no currency, so currency totals have no defined interpretation. |
| 10.11, pp. 5–23 | **Pass.** Questions about dispatch, receipt, office identity, inheritance and composition have explicit witnesses and counterexamples. The model is synthetic and describes this sample directory. |
| 10.6 / 10.7 / 10.9 | **Not applicable.** The sample contains no network superposition, automatic event-driven updates or fuzzy measurements. |

Page numbers refer to the locally supplied French chapters. [Source inventory](../../doc/README.md) · [Modeling errors, chapter 10.12](<../../doc/10_12 - Les erreurs a eviter.pdf>)
