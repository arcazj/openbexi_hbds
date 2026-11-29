# HBDS structure audit and corrections

## Residential reference populations

The November 28 review followed the structure creation and audit procedure on each registered generation before writing. Human's previous population assigned six people with the same first name and different surnames to every car. It supplied no evidence for sharing. Mail used numbered role labels as names for 116 directory entries and 21 assignment holders. The revised teaching data describe fictional households and a fictional postal district. [Audit procedure](../prompts/hbds_structure_creation_and_audit_prompt.md)

| Structure | Previous generation and revision | Current generation and revision |
| --- | --- | --- |
| Human And Car Links | `g00000005-c989f2c6` · `4827b9d64e9e2c04967c38937a3c914d6c5557269f8efba3d79b5f173feeb346` | `g00000006-8917ffb0` · `e78ea70cb3c6e86dc9e3f444f6b2859ee8a858c4860a61ce2be6d09dae06c7de` |
| Hyperclass Mail Carrier With Links | `g00000010-8bab238f` · `6ac1d25818ac0af9e2dc0798a1ddc51d5d94633d4b9651e03d78350fb45f1a11` | `g00000011-abe40cb9` · `901e3fa9571be58f4a98c6bcb5538f91bd84f9211091fc45743f6d99d12508b2` |

Human retains all 100 person IDs, their ages and occupations, the 10 VINs and all 10 ownership links. Nineteen original driving links keep their IDs and endpoints. The other 41 driving links were retired. Each of the 37 new households has a distinct ID and address. One hundred membership links place every person in exactly one household on the reference date. The 81 residents without a driving link may have travel arrangements beyond the ten vehicles in this sample.

Mail retains all 470 object IDs, all 584 link IDs and endpoints, and all 4,022 assigned fields. Each of the 144 people has a given name and a surname. Twenty-four holders retain unassigned addresses and email fields. Updated printed addresses, directory contacts, office names and the school-workbook parcel are tracked against the historical expansion. The stored postal events, dates, weights and tracking codes retain their original values. [Residential directory evidence](../tests_and_integration/fixtures/hbds_json/hyperclass_mail_Carrier_with_links/residential_directory.json)

| Chapter 10.12 case and PDF pages | Review of both revised populations |
| --- | --- |
| 1. Duplicate information, 6–7 | **Pass.** Gus Chen has one Human ID for both driver and owner. Nora Bennett has one Person ID, reached from assignment EMP-007 through `held by`. |
| 2. Unclear attribute owner, 8–9 | **Pass.** Household.Address describes the residence. A letter's printed destination remains on the letter and an actual receipt is a separate link. |
| 3. Wrong attribute level, 10 | **Pass.** Age is recorded on each person, VIN on each vehicle, and Weight on the original Mail declaration. |
| 4. Attribute represents a class, 11 | **Pass.** Household has its own identity. Residents link to it directly. Carrier holders and postal offices remain linked objects. |
| 5. Partially applicable attributes, 12–13 | **Pass.** Children can belong to households without driving. A missing personal contact field stays unassigned. Format belongs to Letter and Dimensions to Package. |
| 6. Link represents a class, 14 | **Pass.** Driving, owning and residing describe facts on the reference date. The original Carrier Assignment object identifies a role with an employee ID and route. |
| 7. Unjustified grouping, 15 | **Pass.** Each driver's private-car access is supported by explicit membership in the owner's household. The Postal Party memberships retain their shared addressing roles. |
| 8. Individualization, 16 | **Pass.** User-facing names and addresses are editable facts. The UUID of Elena Morales and the VIN of the Ford Focus identify the same objects across both revisions. |
| 9. Individual as class, 17 | **Pass.** The Chen household and the two named post offices are ordinary objects. |
| 10. Class vs. hyperclass, 18 | **Pass.** Household is an ordinary class populated by 37 households. Mail remains a hyperclass whose Letter and Package members supply its objects. |
| 11. Whole vs. classification, 19 | **Pass.** `Household → has member → Human` represents a particular household and its residents without classifying people as kinds of households. |
| 12. Incompatible inheritance, 20 | **Pass.** The household link adds no inheritance. Original Mail and Postal Party declarations and their effective roles keep their identities. |
| Ch. 10 and 10.1, identity and hypercomponents | **Pass.** The 147 mobility objects and 470 postal objects are independently identifiable. The authoritative snapshots and readable collections resolve to the same records. |
| Ch. 10.2 pp. 13–17, 33–39 and 10.4 pp. 8–12, functors | **Pass.** Inverse driving links from the Ford Focus reach Gus and Lena. A second inverse traversal reaches one Chen household. Under `OBJ(Letter)`, TR-L170 has a receipt to Elena Morales and a dispatch from EMP-007, held by Nora Bennett. |
| Ch. 10.11 pp. 5–23 and 10.8 pp. 5–14, method and units | **Pass.** The model answers who lives together, owns, drives, dispatches and receives. Age is in completed years on November 26, 2026. Postal units and the previously documented limitations remain applicable. |

Both populations pass the twelve checks within this teaching scope. DatabaseStore reopened both proposed snapshots in isolation before publishing with the previous revision as a write precondition. The earlier audits below document earlier generations. [Human model and queries](../HBDS/human_and_car_links/README.md) · [Mail model and queries](../HBDS/hyperclass_mail_Carrier_with_links/README.md)

## Earlier model corrections

This report records the generations in the table below. The subsequent Mail revision
moves personal details to Person and identifies each assignment and post office.
Its audit and examples accompany the registered diagram. [Current Mail model](../HBDS/hyperclass_mail_Carrier_with_links/README.md)

The audit used the registered databases, their declared memberships and their stored object links. Corrections were published through `DatabaseStore` with the audited revision as a write precondition. The two previous generations remain available for comparison. [Audit prompt](../prompts/hbds_structure_creation_and_audit_prompt.md)

| Structure | Audited generation and revision | Corrected generation and revision |
| --- | --- | --- |
| [Human And Car Links](../HBDS/human_and_car_links/manifest.json) | `g00000004-5d926d7b` · `9e26220cec1028ea0e8a111111d20c04b3c0656db47c0157c8088f3a68bc7e74` | `g00000005-c989f2c6` · `4827b9d64e9e2c04967c38937a3c914d6c5557269f8efba3d79b5f173feeb346` |
| [Hyperclass Mail Carrier With Links](../HBDS/hyperclass_mail_Carrier_with_links/manifest.json) | `g00000004-be1263dc` · `026e41f5a3d88b19f5ca21477158d377b59a5b7588005f06fbe8e06970fadc54` | `g00000005-ac0ae3d8` · `d99d59950314b2cef9ff62da811e2f97c41cb30846f71e0952b65ba6043b14a2` |

Both structures use the legacy diagram, embedded semantic declarations, named attribute bindings, the typed graph and the saved query workspace. Mail also uses minimal UUIDv4 collections. The mail fixture supplies an independent record of every object, value and relationship. Its specification gives the original link directions and measurement conventions. [Storage contract](HBDS_JSON_DATABASE.md) · [Mail specification, appendix A](../prompts/hbds2json.md#appendix-a-optional-worked-example-the-corrected-mail-structure) · [Independent fixture](../tests_and_integration/fixtures/hbds_json/hyperclass_mail_Carrier_with_links/expanded.json)

## Findings and corrections

| Finding | Correction | Verification |
| --- | --- | --- |
| All ten `Car.Owner` strings repeated the name of the person at the source of the car's incoming `own` link. A transfer or a change of name could leave the copies stale. | Matched all ten before retiring declaration `human_and_car_links_2_attr_004`, its binding and its values. From a car, use `ONSCR(own) → OINI`. | All ten results matched their original owner. Transferring one link and renaming the new owner in memory returned that person's new name. All 110 object IDs and all 70 original edges were preserved. |
| All 110 Human and Car display names repeated stored attributes. Age had no declared type or observation date. | Derive names from first and last name or make and model. Age is an integer in completed years on November 26, 2026, the audited fixture's commit date. Occupation is the primary activity on that date, including study. | Compared all 110 display names. A string age was rejected. All 24 children have the value Student and zero driving links. The revised collection has 430 assigned values. |
| The four structural relationships across the two models depended on editable captions for their names. Mail's legacy `receives` caption could be read backwards. | Gave `drive`, `own`, `sends` and `receives` explicit semantic names. Documented both readings of each mail relation on the original declaration. From the mail item, `receives` reads “is received by.” | Verified both mail relation-concept mappings, the original endpoints, and all 536 explicit links. The Human worked queries still resolve when captions are edited. |
| Mail's 26 declarations omitted value types. Weight and Dimensions omitted units specified by the fixture. A reader could mistake zero, false or a null date for missing information. | Declared the primitive domains on their original owners, including `string|null` for the two dates and Tracking code. Declared kg on Mail.Weight and cm on Package.Dimensions. The inspector exposes the declaring field's description for each object value. | Checked all 2,100 inherited values and their declaration IDs. Both member classes reject a string weight. The nine mail collections retain their original immutable data references and all 4,044 values match the fixture. |

## Queries against the corrected revisions

| Start | Query | Observed result |
| --- | --- | --- |
| Human, with Car as target | `COUPLE(Human, Car)` | Two directed definitions, `drive` and `own`. Swapping the classes returns zero. |
| Dev Diaz, then Ben Alder | `OPSCR(drive) → OFIN` | Dev drives the Volvo XC40. Ben is six and has zero recorded driving links. Across the sample, 60 adults drive and 40 people have no driving link. |
| Volvo XC40 | `ONSCR(own) → OINI` | Dev Diaz, object `09e4f39c-7140-540a-8be2-ae2f0f16605e`. The ten cars have ten ownership links. |
| Mail | `CONT → OBJ → CARD` and `HATT → IATT` | 300 concrete objects. Seven Mail declarations yield fourteen inherited class-attribute references across Letter and Package. |
| Letter, then Package | `OBJ → OATTN(Mail.Weight) → VAL` | 180 letter weights and 120 package weights. Letter `M-L001` weighs 0.02 kg and package `M-P001` weighs 1.2 kg. Both reference `hyperclass_mail_carrier_with_links_3_attr_005`. |
| Letter `M-L002` | `ONSCR(sends) → OINI` and `OPSCR(receives) → OFIN` | Avery North and Morgan South sent the letter. Alex Reed and Sam Lake received it. Draft `M-L003` returns an empty set in both directions. |
| Package | `OBJ → OATTN(Received date, January 2026 range) → OATTOF → OPSCR(receives) → OFIN` | 30 distinct people in the inclusive January 1–31 interval. A January 1, 2030 query returns zero. |

For each of the 300 mail items, the audit checked its senders and recipients against the independent fixture, for 600 directional traversals. It also checked all 120 dimension triples, the date ordering and the assignments for each recorded state. There are 282 dispatch links and 254 receipt links. Thirteen items have two carriers and fifteen have two recipients. The stored Received date applies to the item as a whole. Individual handoff times would require additional evidence.

Both repository validators passed (`py -B tools/validate_models.py` and `py -B tools/validate_manifests.py`). The saved workspace cases passed with `py -B tests_and_integration/scripts/saved_workspace_test.py`. The Volvo, delivered letter and draft letter examples were also executed with `scripts/query_hbds.py --model <name> --query-file <request.json>`, using `workspace: execute` and the corrected revision for each database.

## Chapter 10.12 coverage after correction

Page numbers are one-based PDF pages. The inventory on page 4 leads to the twelve cases below. [Chapter 10.12, *Les erreurs à éviter*](<10_12 - Les erreurs a eviter.pdf>)

| Case and pages | Human And Car Links | Hyperclass Mail Carrier With Links |
| --- | --- | --- |
| 1. Duplicate information, 6–7 | **Pass.** Ownership and display names each have one source. The same person can own and drive a car under one ID. | **Pass** for this directory. The 24 carriers and 120 recipients have disjoint recorded full names and phone numbers. No evidence identifies a person across those directories. A later cross-role match would need a shared personal identity. |
| 2. Attribute with no clear owner, 8–9 | **Pass.** Age belongs to Human and VIN belongs to Car. The fixture records no ownership transaction or trip date. | **Pass.** Sent and Received dates describe the item. Letter's destination address can already exist on a draft with zero recipients. |
| 3. Attribute at the wrong level, 10 | **Pass.** VIN identifies one of ten vehicles, including when six people drive it. | **Pass.** Weight applies to each item and Dimensions to each package. Multiple recipients do not imply multiple receipt timestamps. |
| 4. Attribute representing a class, 11 | **Pass after correction.** Each owner is reached as a Human object via `own`. | **Pass** in this scope. Recipients and carriers are linked participants. Route and Post office are directory labels with no independently modeled network or office behavior in the brief. |
| 5. Attributes apply to only some objects, 12–13 | **Pass.** Occupation includes education. Driving is an optional link. | **Pass.** Seven properties apply to every mail item. Letter and Package each add four properties. A draft's tracking code is explicitly null. |
| 6. Link representing a class, 14 | **Pass.** The sample records who drives and owns each car. It includes no separately identified trips or contracts. | **Pass.** The fixture describes participation. All 536 links have distinct definition/source/target triples. A delivery event or signed receipt would need its own facts and identity. |
| 7. Unjustified grouping, 15 | **Pass.** Make, Model and VIN apply to every Car. | **Pass.** Both Mail members support the same seven properties and two potential link roles. |
| 8. Individualization, 16 | **Pass.** Each person has a stable object ID and each vehicle a distinct VIN. | **Pass.** There are 300 distinct Mail IDs including the drafts, 24 distinct employee IDs and permanent object IDs for directory entries. |
| 9. Individual modeled as a class, 17 | **Pass.** Volvo XC40 is a Car instance. | **Pass.** `M-L001` and `M-P001` are individual objects of Letter and Package. |
| 10. Class vs. hyperclass, 18 | **Pass.** Human and Car are ordinary classes with separate populations. | **Pass.** Mail has two explicit member classes. The 300 IDs in its view are references to existing objects. |
| 11. Whole vs. hyperclass of parts, 19 | **Not applicable.** The structure declares no hyperclass or composition. | **Pass.** A letter or a package is a kind of mail item. The Mail view creates no extra shipment object. |
| 12. Incompatible multiple inheritance, 20 | **Not applicable.** There are no inheritance or membership edges. | **Not applicable.** Each member has a single hyperclass and no ordinary superclass. Both membership paths preserve the original seven field IDs. |

## Other applicable guidance

| Guidance and pages | Result |
| --- | --- |
| Ch. 10 pp. 6–7 and 10.1 pp. 13–20, 30–36, identity and hypercomponents | **Pass.** Explicit possible relationships, object links and membership views retain their separate identities. Letter and Package values point to the original Mail declarations. |
| Ch. 10.2 pp. 13–17, 33–39 and 10.4 pp. 8–12, functors | **Pass.** Verified directed class pairs, forward and inverse object traversals, attribute values, direct membership and inherited projections. |
| Ch. 10.11 pp. 5–23, modeling method | **Pass.** Followed each domain question through its operands and checked a counterexample. The mail object's printed address and an actual recipient are distinguishable even before dispatch. |
| Ch. 10.8 pp. 5–14, quantities and units | **Pass** for completed years, kg and cm. **Unverified** for the Insurance currency and the axis names or order of Dimensions. The fixture supplies a numeric amount and three ordered lengths. A postal data dictionary or domain owner is needed to assign a currency or label the axes. |
| Ch. 10.7 pp. 5–6, dependencies | **Pass** for the recorded states. All 239 delivered, 30 in-transit and 31 draft records have consistent dates and participations. This is an audit of stored facts. Automatic workflow transitions are outside this sample. |
| Ch. 10.3, 10.5, 10.6 and 10.9, p. 4 of each, prototypes, networks and fuzzy information | **Not applicable.** Neither brief defines reusable prototypes, a route topology, a relationship between networks or a graded membership. |

The registered structures pass the reviewed modeling and integrity checks within their sample scopes. The primitive domains are enforced on database writes. Calendar formatting, dimension shape and status consistency were checked against the committed mail records. The independent fixture supplies no basis for currency conversion, axis-specific dimensional queries or per-recipient receipt times. [Modeling method](<10_11 - Methodologie de modelisation.pdf>) · [Quantities and units](<10_8_-_La_manipulation_des_grandeurs_et_unites.pdf>) · [Profile capabilities](HBDS_SUPPORT_MATRIX.md)
