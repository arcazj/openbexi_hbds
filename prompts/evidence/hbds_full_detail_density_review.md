# Full-detail review of the existing HBDS diagrams

Measured on November 27, 2026 using the HBDS 2.7 working tree at commit `8e142b4bb25e`. Model links identify the active factory manifests or fixture files at the time of the review.

The two desktop fits support keeping member classes displayed across all 10 registered structures. Of these, 7 have members. At a minimum title size of 12 CSS pixels, there were zero measured overlaps between a member title and another class or hyperclass title. The fitted class bodies also had zero substantial overlaps outside declared containment. In 5 models, enlarging attribute and link text introduced crowding. Improve those labels first. [Registered structures](../../HBDS/structures_manifest.json)

In Satellite World Simple Structure the 11 members remained distinguishable by title at both desktop widths. OpenBEXI GEO had 43 members. Its smallest full-detail member title was 3.3 CSS pixels at the wider desktop fit. Increasing all text to at least 12 pixels produced 608 overlapping pairs there, including 503 pairs of attribute labels. Revisit the placement of GEO’s attribute columns first.

At 430 pixels wide, 5 registered models had overlapping member and class titles in the 12-pixel trial. The desktop layout, available label space and the minimap all affect the result. Preserve manual pan, zoom and explicit Locate on small screens.

## Method

The real browser opened all 10 registered structures and 35 Tests fixtures through their selectors and switched to Query. Each of the 135 fitted views used a temporary catalog copy, the normal 2D renderer and the current saved model. The measurement disabled only the progressive-visibility module in that temporary session. This reconstructs full visibility on the current geometry. An identified pre-update build or screenshot is still the reference for exact visual restoration.

The outer browser sizes were 1820 × 1000, 1500 × 900 and 430 × 900 CSS pixels. The diagram widths were 1420, 1100 and 430. Each view was measured after Fit, font loading and consecutive stable layout readings. The comparison used the same camera, positions and text identities throughout.

The browser first measured the original text. It then increased undersized class titles to 12 CSS pixels at their existing anchors and let the text use its natural width. A separate trial extended the same treatment to attribute and link labels. Twelve pixels was a diagnostic reading size for this comparison. A pair counted when its visible text rectangles intersected by at least two CSS pixels on each axis and at least 20% of the smaller rectangle. A member pair involves a member title and another class or hyperclass title. All-text pairs include every label type.

The registered-model shape check excluded ancestor–descendant containment. The minimap was measured separately. On the wider desktop it covered part of three GEO titles in the title trial. Route strokes, arrow crossings and user-customized 3D views require separate visual checks.

## Registered structures

| Structure | Classes and hyperclasses | Members | Smallest member title at 1420 px, before enlargement | Member pairs at 1420 / 1100 / 430 px | All-text pairs at 1420 / 1100 / 430 px |
| --- | ---: | ---: | ---: | --- | --- |
| [Bridge Road Links](../../HBDS/bridge_road_links/manifest.json) | 4 | 0 | — | 0 / 0 / 0 | 0 / 0 / 28 |
| [Class Human](../../HBDS/class_human/manifest.json) | 1 | 0 | — | 0 / 0 / 0 | 0 / 0 / 0 |
| [Complex Hyperclass Mail Carrier With Links](../../HBDS/complex_hyperclass_mail_Carrier_with_links/manifest.json) | 28 | 15 | 4.0 px | 0 / 0 / 13 | 294 / 314 / 1190 |
| [Human And Car Links](../../HBDS/human_and_car_links/manifest.json) | 2 | 0 | — | 0 / 0 / 0 | 0 / 0 / 5 |
| [Hyperclass Mail Carrier With Links](../../HBDS/hyperclass_mail_Carrier_with_links/manifest.json) | 8 | 5 | 20.6 px | 0 / 0 / 0 | 0 / 0 / 24 |
| [Hyperclasse Link Human And Car](../../HBDS/hyperclasse_link_human_and_car/manifest.json) | 4 | 2 | 13.3 px | 0 / 0 / 0 | 0 / 0 / 67 |
| [Multimodal Transportation Diagram](../../HBDS/multimodal_transportation_diagram/manifest.json) | 25 | 13 | 5.6 px | 0 / 0 / 6 | 89 / 159 / 564 |
| [OpenBEXI GEO](../../HBDS/openbexi_geo/manifest.json) | 49 | 43 | 3.3 px | 0 / 0 / 32 | 608 / 659 / 1877 |
| [Satellite World Simple Structure](../../HBDS/satellite_world_simple_structure/manifest.json) | 14 | 11 | 7.1 px | 0 / 0 / 2 | 74 / 74 / 416 |
| [Transportation Links](../../HBDS/transportation_links/manifest.json) | 25 | 13 | 5.1 px | 0 / 0 / 6 | 88 / 159 / 520 |

## Tests fixtures

0 of the 35 fixtures had a member-title pair on either desktop width. 5 had at least one all-text pair. These fixtures exercise specific rendering cases, including deliberate density and long names. [Tests manifest](../../test_models/test_models_manifest.json)

| Fixture | Members | Member pairs at 1420 / 1100 / 430 px | All-text pairs at 1420 / 1100 / 430 px |
| --- | ---: | --- | --- |
| [edge_020_defaults_empty_attributes](../../test_models/edge_020_defaults_empty_attributes.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [fit_026_saved_view_metadata](../../test_models/fit_026_saved_view_metadata.json) | 0 | 0 / 0 / 0 | 0 / 0 / 1 |
| [layout_001_single_class_few_attributes](../../test_models/layout_001_single_class_few_attributes.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [layout_002_single_class_many_attributes](../../test_models/layout_002_single_class_many_attributes.json) | 0 | 0 / 0 / 0 | 0 / 0 / 19 |
| [layout_003_two_classes_attributes](../../test_models/layout_003_two_classes_attributes.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [layout_004_many_classes_11](../../test_models/layout_004_many_classes_11.json) | 0 | 0 / 0 / 0 | 22 / 22 / 48 |
| [layout_005_hyperclass_two_children](../../test_models/layout_005_hyperclass_two_children.json) | 2 | 0 / 0 / 0 | 0 / 0 / 0 |
| [layout_006_hyperclass_many_children](../../test_models/layout_006_hyperclass_many_children.json) | 6 | 0 / 0 / 0 | 1 / 3 / 15 |
| [layout_007_nested_hyperclasses](../../test_models/layout_007_nested_hyperclasses.json) | 6 | 0 / 0 / 0 | 0 / 0 / 8 |
| [links_011_short_labels](../../test_models/links_011_short_labels.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_012_long_labels](../../test_models/links_012_long_labels.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_013_class_to_class](../../test_models/links_013_class_to_class.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_014_class_to_hyperclass](../../test_models/links_014_class_to_hyperclass.json) | 2 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_015_hyperclass_to_hyperclass](../../test_models/links_015_hyperclass_to_hyperclass.json) | 2 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_016_hub_fan_multiple_links](../../test_models/links_016_hub_fan_multiple_links.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_017_bidirectional_same_elements](../../test_models/links_017_bidirectional_same_elements.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [links_018_orthogonal_routing_avoidance](../../test_models/links_018_orthogonal_routing_avoidance.json) | 0 | 0 / 0 / 0 | 0 / 0 / 8 |
| [links_023_relationship_edge_ports_reference](../../test_models/links_023_relationship_edge_ports_reference.json) | 0 | 0 / 0 / 0 | 0 / 0 / 1 |
| [links_024_dense_relationship_edge_ports](../../test_models/links_024_dense_relationship_edge_ports.json) | 0 | 0 / 0 / 0 | 0 / 0 / 11 |
| [links_025_hyperclass_relationship_edge_ports_dense](../../test_models/links_025_hyperclass_relationship_edge_ports_dense.json) | 4 | 0 / 0 / 0 | 0 / 0 / 8 |
| [links_027_full_rendering_properties](../../test_models/links_027_full_rendering_properties.json) | 0 | 0 / 0 / 0 | 0 / 0 / 2 |
| [links_034_extended_arrow_types](../../test_models/links_034_extended_arrow_types.json) | 0 | 0 / 0 / 0 | 0 / 0 / 10 |
| [render_019_metallic_palette](../../test_models/render_019_metallic_palette.json) | 4 | 0 / 0 / 0 | 0 / 0 / 5 |
| [render_028_full_dense_rendering_properties](../../test_models/render_028_full_dense_rendering_properties.json) | 24 | 0 / 0 / 6 | 24 / 24 / 63 |
| [render_029_image_shape_class_bodies](../../test_models/render_029_image_shape_class_bodies.json) | 10 | 0 / 0 / 1 | 0 / 0 / 29 |
| [render_030_extended_shape_class_bodies](../../test_models/render_030_extended_shape_class_bodies.json) | 14 | 0 / 0 / 0 | 0 / 0 / 9 |
| [render_031_class_image_gallery](../../test_models/render_031_class_image_gallery.json) | 8 | 0 / 0 / 0 | 0 / 0 / 7 |
| [render_032_flowchart_shape_class_bodies](../../test_models/render_032_flowchart_shape_class_bodies.json) | 21 | 0 / 0 / 8 | 0 / 0 / 44 |
| [render_033_font_properties](../../test_models/render_033_font_properties.json) | 2 | 0 / 0 / 0 | 0 / 0 / 0 |
| [semantics_035_object_layer_functors_profiles](../../test_models/semantics_035_object_layer_functors_profiles.json) | 4 | 0 / 0 / 0 | 0 / 0 / 10 |
| [stress_021_dense_mixed_diagram](../../test_models/stress_021_dense_mixed_diagram.json) | 9 | 0 / 0 / 0 | 0 / 0 / 64 |
| [stress_022_large_performance](../../test_models/stress_022_large_performance.json) | 24 | 0 / 0 / 4 | 24 / 24 / 57 |
| [text_008_short_names](../../test_models/text_008_short_names.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| [text_009_long_names](../../test_models/text_009_long_names.json) | 2 | 0 / 0 / 1 | 0 / 1 / 10 |
| [text_010_short_and_long_attributes](../../test_models/text_010_short_and_long_attributes.json) | 0 | 0 / 0 / 0 | 0 / 0 / 0 |

## Satellite comparison for the proposed complex structure

The historical complete satellite diagram has 72 class or hyperclass nodes, 60 member nodes and 108 directed links. Opened as a separate temporary comparison, its title trial produced 6 / 7 / 79 member-title pairs at the three widths. At 1420 pixels, Power Subsystem overlapped Propulsion Subsystem, and Communication Channel overlapped Command Plan. The archive is outside the two catalog totals above. [Archived diagram](../../tests_and_integration/fixtures/legacy_models/satellite_world_complete_structure2.json)

For the new registered complex model, demonstrate a genuinely crowded, source-backed group at readable title size and verify that manual zoom reveals its members. Compare the same group before and after progressive rendering, keeping the query result identities and the saved positions stable. [Satellite source mappings](../../doc/SATELLITE_MODEL_SOURCES.md)
