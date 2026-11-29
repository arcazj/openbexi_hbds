# Factory structure corrections for HBDS 2.7

Four schema-only factory structures had confirmed chapter 10.12 findings. The review used the selected embedded declarations, their effective inheritance and the population counts. Each save checked the prior revision, preserved class identities and was read back through DatabaseStore. All four had zero stored objects, object links and typed associations. [Modeling method](<10_11 - Methodologie de modelisation.pdf>) ? [Twelve checks](<10_12 - Les erreurs a eviter.pdf>) ? [Database qualification](../tests_and_integration/scripts/database_test.py)

The populated Human And Car Links and Hyperclass Mail Carrier With Links have separate audits. [Human and Car and Mail history](HBDS_HUMAN_CAR_AND_MAIL_AUDIT.md) ? [Populated Mail structure](../HBDS/hyperclass_mail_Carrier_with_links/README.md)

## complex_hyperclass_mail_Carrier_with_links

Previous generation `g00000003-2f7451eb`. Saved generation `g00000004-f3f54394`. [Registered manifest](../HBDS/complex_hyperclass_mail_Carrier_with_links/manifest.json)

| Chapter 10.12 check and PDF pages | Before | After | Evidence at the saved revision |
| --- | --- | --- | --- |
| Duplicate information (6–7) | Finding | Pass | Carrier Assignment now points to one Person using held by. Personal names and phone number occur on Person. |
| Owner of an occurrence attribute (8–9) | Finding | Pass | Employee ID, shift and certification describe an assignment. Delivery Attempt keeps the facts of an individual visit. |
| Level of an attribute (10) | Finding | Pass | Fleet Operations Summary owns fleet counts. Tracking Summary, Postal Operations Summary and Facility Network own the corresponding aggregate declarations. |
| Attribute representing an entity (11) | Finding | Pass | The office hosts the assignment, the vehicle and route have assignment links, and a separate Person can supervise the assignment. |
| Applicability to every member (12–13) | Finding | Pass | A Mail Registration and an Express Service Commitment can independently apply to the same letter or package. |
| Link representing an occurrence (14) | Pass | Pass | Delivery Attempt and Proof of Delivery are identifiable occurrences with different lifecycles. |
| Justification of a grouping (15) | Unverified | Pass | The four thematic groupings retain their member types and a possible covers link. Aggregate attributes moved to identifiable contexts. |
| Individual identity (16) | Unverified | Unverified | Schema-only declarations give no source population identity contract. |
| An individual used as a class (17) | Pass | Pass | Post Office and Delivery Vehicle are reusable types. |
| Class versus hyperclass (18) | Finding | Pass | Mail groups Letter and Package. Independently applicable postal services have ordinary record classes and an applies to edge. |
| Whole versus a family of parts (19) | Finding | Pass | A separately identifiable summary or network covers each relevant group. |
| Compatibility of multiple inheritance (20) | Not applicable | Not applicable | No node has two direct classification parents. |

Retired unpopulated declarations include `complex_hyperclass_mail_carrier_with_links_1_attr_001`, `complex_hyperclass_mail_carrier_with_links_1_attr_002`, `complex_hyperclass_mail_carrier_with_links_1_attr_006`, `complex_hyperclass_mail_carrier_with_links_1_attr_004`, `complex_hyperclass_mail_carrier_with_links_1_attr_005`, `complex_hyperclass_mail_carrier_with_links_1_attr_009`, `complex_hyperclass_mail_carrier_with_links_1_attr_010`, `complex_hyperclass_mail_carrier_with_links_9_attr_007`, `complex_hyperclass_mail_carrier_with_links_18_attr_008`, `complex_hyperclass_mail_carrier_with_links_19_attr_003`, `complex_hyperclass_mail_carrier_with_links_19_attr_004`.

New ordinary classes include `complex_hyperclass_mail_carrier_with_links_fleet_operations_summary`, `complex_hyperclass_mail_carrier_with_links_postal_operations_summary`, `complex_hyperclass_mail_carrier_with_links_facility_network`, `complex_hyperclass_mail_carrier_with_links_tracking_summary`.

Existing attributes transferred to a new owner kept their declaration IDs. The prior generation retains the original declarations and relationship endpoints.

## hyperclasse_link_human_and_car

Previous generation `g00000003-d9f72bbb`. Saved generation `g00000004-823b0cc9`. [Registered manifest](../HBDS/hyperclasse_link_human_and_car/manifest.json)

| Chapter 10.12 check and PDF pages | Before | After | Evidence at the saved revision |
| --- | --- | --- | --- |
| Duplicate information (6–7) | Finding | Pass | Only the Owns link stores human-to-car ownership. Car has no scalar owner declaration. |
| Owner of an occurrence attribute (8–9) | Unverified | Unverified | No brief establishes repeatable agreements or their dates. |
| Level of an attribute (10) | Pass | Pass | Vehicle model and VIN describe Car. Names and date of birth describe Human. |
| Attribute representing an entity (11) | Finding | Pass | The owning person is reachable by reversing the Owns link. |
| Applicability to every member (12–13) | Finding | Pass | Personal preferences and measurements have one Human declaration available to each member. Spouse and sibling roles have Human at both endpoints. |
| Link representing an occurrence (14) | Pass | Pass | The sample models current kinship, ownership and driving without agreement terms. |
| Justification of a grouping (15) | Pass | Pass | The member classes admit Human's shared personal attributes and link roles. |
| Individual identity (16) | Unverified | Unverified | Schema-only declarations give no source population identity contract. |
| An individual used as a class (17) | Pass | Pass | The class names are population categories. |
| Class versus hyperclass (18) | Pass | Pass | Human is a hyperclass. Its member objects inherit possible ownership and driving. |
| Whole versus a family of parts (19) | Unverified | Unverified | A conceptual interpretation beyond the indicated visual containment is unspecified. |
| Compatibility of multiple inheritance (20) | Not applicable | Not applicable | A single membership parent supplies these roles to both ordinary classes. |

Retired unpopulated declarations include `hyperclasse_link_human_and_car_3_attr_011`.

Existing attributes transferred to a new owner kept their declaration IDs. The prior generation retains the original declarations and relationship endpoints.

## multimodal_transportation_diagram

Previous generation `g00000003-93db3431`. Saved generation `g00000004-2b744b0f`. [Registered manifest](../HBDS/multimodal_transportation_diagram/manifest.json)

| Chapter 10.12 check and PDF pages | Before | After | Evidence at the saved revision |
| --- | --- | --- | --- |
| Duplicate information (6–7) | Unverified | Unverified | No independent domain identity matching rule is supplied. |
| Owner of an occurrence attribute (8–9) | Unverified | Unverified | No brief establishes repeatable agreements or their dates. |
| Level of an attribute (10) | Finding | Pass | Rail Network owns station count and system properties. Comparable mode-specific operating contexts have their own owners. |
| Attribute representing an entity (11) | Unverified | Unverified | There is no supplied entity reference register against which to interpret every scalar. |
| Applicability to every member (12–13) | Finding | Pass | A vehicle has an operates on or participates in relationship. Its attributes no longer include infrastructure measurements. |
| Link representing an occurrence (14) | Pass | Pass | Transfer possibilities are schema relationships. No timetabled trip or ticket population is encoded. |
| Justification of a grouping (15) | Pass | Pass | Vehicle classes have a documented common transport mode. |
| Individual identity (16) | Unverified | Unverified | Schema-only declarations give no source population identity contract. |
| An individual used as a class (17) | Pass | Pass | Members such as Train, Bus and Airplane represent kinds of vehicle. |
| Class versus hyperclass (18) | Pass | Pass | Vehicle types are ordinary members of mode hyperclasses. |
| Whole versus a family of parts (19) | Finding | Pass | Each mode classification and its operating context have separate class IDs. The relationship is declared between them. |
| Compatibility of multiple inheritance (20) | Not applicable | Not applicable | No node has two direct classification parents. |

New ordinary classes include `multimodal_transportation_diagram_road_network`, `multimodal_transportation_diagram_rail_network`, `multimodal_transportation_diagram_air_network`, `multimodal_transportation_diagram_waterway_network`, `multimodal_transportation_diagram_active_mobility_network`, `multimodal_transportation_diagram_space_mission`.

Existing attributes transferred to a new owner kept their declaration IDs. The prior generation retains the original declarations and relationship endpoints.

## transportation_links

Previous generation `g00000003-09d8eaf5`. Saved generation `g00000004-7aa30cf5`. [Registered manifest](../HBDS/transportation_links/manifest.json)

| Chapter 10.12 check and PDF pages | Before | After | Evidence at the saved revision |
| --- | --- | --- | --- |
| Duplicate information (6–7) | Unverified | Unverified | No independent domain identity matching rule is supplied. |
| Owner of an occurrence attribute (8–9) | Unverified | Unverified | No brief establishes repeatable agreements or their dates. |
| Level of an attribute (10) | Finding | Pass | Rail Network owns station count and system properties. Comparable mode-specific operating contexts have their own owners. |
| Attribute representing an entity (11) | Unverified | Unverified | There is no supplied entity reference register against which to interpret every scalar. |
| Applicability to every member (12–13) | Finding | Pass | A vehicle has an operates on or participates in relationship. Its attributes no longer include infrastructure measurements. |
| Link representing an occurrence (14) | Pass | Pass | Transfer possibilities are schema relationships. No timetabled trip or ticket population is encoded. |
| Justification of a grouping (15) | Pass | Pass | Vehicle classes have a documented common transport mode. |
| Individual identity (16) | Unverified | Unverified | Schema-only declarations give no source population identity contract. |
| An individual used as a class (17) | Pass | Pass | Members such as Train, Bus and Airplane represent kinds of vehicle. |
| Class versus hyperclass (18) | Pass | Pass | Vehicle types are ordinary members of mode hyperclasses. |
| Whole versus a family of parts (19) | Finding | Pass | Each mode classification and its operating context have separate class IDs. The relationship is declared between them. |
| Compatibility of multiple inheritance (20) | Not applicable | Not applicable | No node has two direct classification parents. |

New ordinary classes include `transportation_links_road_network`, `transportation_links_rail_network`, `transportation_links_air_network`, `transportation_links_waterway_network`, `transportation_links_active_mobility_network`, `transportation_links_space_mission`.

Existing attributes transferred to a new owner kept their declaration IDs. The prior generation retains the original declarations and relationship endpoints.
