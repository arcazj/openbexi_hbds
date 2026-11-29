# HBDS Graphic Simulator

Build and explore **Hypergraph-Based Data Structures (HBDS)** in your browser.
Model classes, nested hyperclasses, attributes, and relationships in 2-D or 3-D.

**[Live demo · Query Hyperclass Mail Carrier With Links][mail-query-demo]**

François Bouillé invented HBDS (Hypergraph-Based Data Structure) and published the model in 1977. [Original paper](https://link.springer.com/chapter/10.1007/978-3-642-48908-2_3) · [Bouillé’s ENSG course (PDF)](https://cours-fad-public.ensg.eu/pluginfile.php/1270/mod_imscp/content/1/res/10_-_La_structuration__le_modele_HBDS.pdf)

**Version 2.7.1** · [Downloads and release notes](https://github.com/arcazj/openbexi_hbds/releases/tag/v2.7.1)

## Query the Mail model

**[Open the live Mail Query demo][mail-query-demo]** to find out which mail items **Arjun Rao** received. The **Meta Query Builder** explores the classes, attributes and relationships declared in the diagram. The **Instance Query Builder** explores individual people and mail items, their recorded values and the links between them. Each functor is a query operation you can run on its own or use as a step in a longer query.

### 1. Find the kinds of mail

Click the **Mail** hyperclass title. The Meta Query Builder runs `CONT` and highlights its direct member classes. **Meta results** lists **Letter** and **Package**. Press **Escape** to return to the overview if you need to find another class.

![Mail selected in the Meta Query Builder, with Letter and Package highlighted and listed as its two direct member classes](pictures/query/mail-cont.png)

### 2. Find Arjun’s deliveries

Click **Person** to run `OBJ`. The pager inside the class browses all **144 people**. Select **Arjun Rao**. The yellow banner at the top right explains the active functor, and Arjun’s five attribute values appear beside their labels. Follow the blue arrows to Arjun from two letters, **TR-L052** and **TR-L151**, and one package, **TR-P073**.

![Arjun Rao selected inside Person, with five attribute values and three incoming receives links from two letters and a package](pictures/query/arjun-receives.png)

The **Connections** list shows three incoming links and zero outgoing links for Arjun. Choose **Reveal** beside an entry to locate that particular mail item in the diagram.

### 3. Return the three items as a query result

With Arjun selected, choose **Continue query from this object**. Choose **+ Add step** and select `ONSC` to get his incoming links. Add a second step and select `OINI` to get the object at the source of each link. **Instance results** now lists the same three tracking codes. Use **Inspect query step** to switch between the links and the mail items.

![Instance Query Builder following ONSC then OINI from Arjun, with TR-L052, TR-L151 and TR-P073 in Instance results](pictures/query/arjun-incoming-mail.png)

### 4. Read an inherited value

Click **Letter**, then select **TR-L170**. **Letter** declares **Format**, and this letter’s value is **C5**. **Mail** declares **Tracking code**, which Letter inherits. The selected letter supplies the value **TR-L170**. Expand **Attributes (12)** in the inspector to see the declaring class alongside inherited fields.

![Letter TR-L170 showing Format C5 on Letter and the inherited Tracking code TR-L170 on Mail](pictures/query/letter-inherited-values.png)

[mail-query-demo]: https://arcazj.github.io/openbexi_hbds/index.html?model=hyperclass_mail_Carrier_with_links#query

## Examples

Screenshots recorded in version 2.6.2 show compact attribute
columns and separated links. Viewer controls are hidden for clarity.

### OpenBEXI Timeline

The archived Timeline domain model connected users, filters, presentation models, sources,
records, namespaces, and shared rendering. [Model and source mapping](doc/OPENBEXI_TIMELINE_MODEL.md)
and [complete application recreation prompt](prompts/openbexi_timeline_prompt.MD).

The [GEO model](HBDS/openbexi_geo/openbexi_geo.json) covers earthquake and volcano data,
workspace configuration, filters, catalogs, users, and shared display settings.
See its [diagrams, source coverage, and validation](doc/geo/README.md).

### Satellite World Simple Structure

A source-audited view of space objects, historical decay records, orbital data,
and dataset provenance. [Model and source mapping](doc/SATELLITE_MODEL_SOURCES.md).

![Satellite World Simple Structure HBDS diagram](pictures/satellite_world_simple_structure.png)

### Transportation Links

Classes and relationships in a transportation network.
[Open the model JSON](HBDS/transportation_links/transportation_links.json).

![Transportation Links HBDS diagram](pictures/transportation_links.png)

## Features

- **Models, Edit, Tests, and Query:** browse examples, edit models, run visual scenarios, and query the entire current model.
- **Query** opens a Meta Query Builder for diagram and saved metadata, and an Instance Query Builder for saved objects and values. Choose **COUPLE** with a source class and a target class or **All classes**. Choose **OBJ** and a class to browse objects inside that class. Both builders offer compatible next steps. [Mail Query walkthrough](#query-the-mail-model) · [Functor inputs and worked examples](doc/HBDS_SUPPORT_MATRIX.md#functor-inputs-and-source-review)
- **Automatic layout:** Grid, Radial, and Hierarchy with nested groups, readable names, and routed links.
- **Link separation:** **Separates links** is on by default; turn it off to use legacy spacing.
- **Attribute columns:** one connector to the first attribute, larger text, and compact spacing adjustable in the 2D attribute inspector.
- **Editing and export:** search the model tree, drag nodes, copy/paste, edit attributes, and export JSON or diagram images.
- **AI support:** generate, validate, and improve models with reviewed changes, selective apply, and rollback. Includes a manual copy/paste workflow.
- **Local collaboration:** share live drafts, review differences, and merge compatible edits through the Python server.
- **Optional semantics:** object instances, inheritance, memberships, and functor queries.

## Quick start

**Windows 10 / 11:** download the [x64 installer](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-x64-setup.exe)
or [ARM64 installer](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-arm64-setup.exe).
Portable downloads are also available for [x64](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-x64-portable.zip) and [ARM64](https://github.com/arcazj/openbexi_hbds/releases/download/v2.7.1/openbexi-hbds-2.7.1-windows-arm64-portable.zip).
Python and browser libraries are included. The installers are unsigned.
See [installation, data storage, upgrades and removal](doc/WINDOWS_INSTALLATION.md).
Commercial use requires an agreement unless a documented free-use exemption applies.

**Run from source:**

Requires Python 3.9+ and a modern browser. On Windows, use `py` in place of `python3`.

```sh
git clone https://github.com/arcazj/openbexi_hbds.git
cd openbexi_hbds
python3 server.py --port 8010
```

Open **http://127.0.0.1:8010/**. Choose **Models** to browse, **Edit** to work with
registered `HBDS/` structures, or **Tests** for `test_models/`. Use **Fit Model**, the mouse wheel to
zoom, and right-click drag to pan. **Help** contains the full user guide.

**Query**, between Tests and Help, uses the selected diagram, including unsaved
edits. Choose a functor and its dynamic inputs; results update automatically.
Use **CONT** for a hyperclass's direct classes, **CONTN** for classes at every nesting
depth, **HCONT** for its direct hyperclasses, and **COUPLE** for directed links between
two classes. Use **Add step** to compose
compatible functors. Query opens in a compact 400-pixel sidebar beside the diagram,
or below it on small screens. The searchable model selector beside **Query** lists
the current session, Models, and Tests. Choosing another model opens a separate
diagram preview; returning to Edit or Tests restores the original session and its
unsaved edits. Compatible functors are retained, model-specific inputs reset, and
results refresh when the inputs are complete. Functor descriptions remain visible
below the selectors as well as in tooltips. Shared compact controls and soft section
colors keep Models, Edit, Tests, Query, and Help consistent. Results show Type, Name, and Locate,
with 25/50/100-row pages.
Query automatically highlights every matching Meta result in fluorescent yellow,
including matches on other pages. Filtering updates the highlights. Use **Locate**
on a row to highlight one element. Both actions preserve the diagram's pan and zoom.
Model changes refresh results automatically; Query preserves the editor and its undo history. The connection
indicator and square tree toggle sit together at the upper left.

The server saves production structures as revision-bound database snapshots under `HBDS/`, with recoverable immutable generations. `HBDS/structures_manifest.json` is the production catalog; `test_models/` remains independent. It binds
to localhost and is intended for a trusted workstation. For viewing and local
JSON downloads without API writes or collaboration, add `--static-only`.

See [server and AI setup](doc/SERVER_AND_AI.md) for credentials, configuration,
collaboration, and API access. Serve the app through `server.py`; opening HTML
files directly does not reliably support its modules and model loading.

## Documentation

- [Modeling tutorial](doc/HBDS_MODELING_TUTORIAL.md) and [HBDS glossary](doc/HBDS_GLOSSARY.md)
- [Layout and optimization](doc/LAYOUT_OPTIMIZATION.md)
- [OpenBEXI Timeline model](doc/OPENBEXI_TIMELINE_MODEL.md) and [recreation prompt](prompts/openbexi_timeline_prompt.MD)
- [Diagram contract](doc/HBDS_STRUCTURAL_DIAGRAM_PROFILE_V1.md) and [JSON schemas](schemas/README.md)
- [Documentation catalog](doc/README.md) and [proposed functor API](openapi_docs/README.md)
- [Testing and integration](Test_and_Integration.md), [roadmap](Roadmap.md), and [open issues](https://github.com/arcazj/openbexi_hbds/issues)

## Development

The browser app uses Three.js, plain JavaScript, HTML, and CSS; the server uses
Python's standard library. Run checks in an isolated copy with Node.js and
Edge or Chrome installed:

```sh
python3 -B scripts/check_project.py
```

This compatible command runs the central [qualification framework](tests_and_integration/README.md).
Use `py -B tests_and_integration/scripts/run.py --profile quick` for deterministic
source checks, or `--profile full` for server, browser, functor and three-user
collaboration qualification. Install schema test dependencies with
`py -m pip install -r tests_and_integration/requirements.txt`.

Reports and per-case evidence are saved under `tests_and_integration/reports/`.
`--skip-browser` runs a partial helper/server qualification. Browser dependencies
are bundled locally and AI provider tests use mocks. See the
[coverage matrix](tests_and_integration/qualification_matrix.md),
[operational prompts](tests_and_integration/prompts/), and
[testing guide](Test_and_Integration.md) for individual suites and native release gates.
Contributions are welcome through pull requests with relevant validation results.

## License

**Personal noncommercial use, student and educator activities, academic and
other noncommercial research, and qualifying charities and nonprofits are free.**
Business use requires a paid commercial agreement unless it qualifies for an
exemption under the **Commercial and Exempt Use License**.

See [LICENSE.txt](LICENSE.txt) and [commercial licensing](COMMERCIAL_LICENSE.md).
Licensing contact: [openbexi@gmail.com](mailto:openbexi@gmail.com).
Earlier MIT permissions and third-party terms remain in effect for their
respective material: [MIT notice](LICENSES/MIT-legacy.txt), [third-party notices](THIRD_PARTY_NOTICES.md).
