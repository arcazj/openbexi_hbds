# HBDS Graphic Simulator

Build a Hypergraph-Based Data Structure (HBDS) in your browser. Explore classes, objects and their links in 2-D or 3-D.

**[Live demo · Query Hyperclass Mail Carrier With Links][mail-query-demo]** · [Run locally](#quick-start) · [v2.7.1 Notes](doc/releases/v2.7.1.md#notes) · [Downloads](doc/releases/v2.7.1.md#downloads)

## Query the Mail model

**[Open the Mail Query demo][mail-query-demo]** and click **Person**. The **Instance Query Builder** runs `OBJ` and lists 144 people. Select **Arjun Rao** on the first page. His five attribute values appear beside **Person**, and the yellow banner explains the active query.

![Hyperclass Mail Carrier With Links showing Arjun Rao selected in Person, with three blue arrows from two letters and a package and their tracking codes in the Connections list](pictures/query/arjun-receives.png)

Arjun received letters **TR-L052** and **TR-L151** and package **TR-P073**. The blue arrows point from each item to him. **Connections** shows three incoming links and zero outgoing links. Choose **Reveal** beside a tracking code to locate that item in the diagram.

In the local application, paste `QUERY "Letter"'OBJ'CARD;` into **Run a HBDS query** and select **Run query** to count all 180 letters. You can also search 103 worked Mail examples. The results section below the three query controls shows the active query’s answer or explains an error against the selected model. The static demo lets you browse and copy the examples. [Query language and examples](BNF/README.md)

<details>
<summary>Explore mail types, query chains and inherited attributes</summary>

### Find the kinds of mail

Click the **Mail** hyperclass. The **Meta Query Builder** runs `CONT` to find its direct member classes. **Letter** and **Package** appear in Meta results and light up in the diagram.

![Meta results and diagram highlights for the two direct members of Mail, Letter and Package](pictures/query/mail-cont.png)

### Follow Arjun’s incoming links

Click **Person**, select **Arjun Rao**, then choose **Continue query from this object**. Use **+ Add step** to add `ONSC` for his incoming links. Add a second step, `OINI`, for the mail item at each link’s source. **Instance results** lists the same three tracking codes.

![Instance Query Builder showing ONSC followed by OINI and returning TR-L052, TR-L151 and TR-P073](pictures/query/arjun-incoming-mail.png)

### Read an inherited value

Click **Letter**, select **TR-L170**, and expand **Attributes (12)**. **Letter** declares **Format**, whose value here is **C5**. It inherits **Tracking code** from **Mail**. On this letter, the tracking code is **TR-L170**.

![Letter TR-L170 displaying its own Format value C5 and the Tracking code inherited from Mail](pictures/query/letter-inherited-values.png)

</details>

[mail-query-demo]: https://arcazj.github.io/openbexi_hbds/index.html?model=hyperclass_mail_Carrier_with_links#query

## Quick start

**On Windows**, choose x64 for an Intel or AMD PC, or ARM64 for a Windows on Arm PC. [Windows downloads](doc/releases/v2.7.1.md#downloads) · [Installation guide](doc/WINDOWS_INSTALLATION.md)

**From source**, use Python 3.9 or later. On Windows, replace `python3` with `py`.

```sh
git clone https://github.com/arcazj/openbexi_hbds.git
cd openbexi_hbds
python3 -m pip install .
python3 server.py --port 8010
```

Open [the local simulator](http://127.0.0.1:8010/) in your browser.

## Features

- Browse examples in **Models**. In **Edit**, arrange classes by hand or use an automatic layout, then export JSON or a diagram image.
- Run visual scenarios in **Tests**. In **Query**, combine operations called *functors* to follow relationships and highlight results. [Mail walkthrough](#query-the-mail-model) · [Functor reference](doc/HBDS_SUPPORT_MATRIX.md#functor-inputs-and-source-review)
- Share drafts, merge edits and review AI-assisted changes with the local server. [Server and AI setup](doc/SERVER_AND_AI.md)
- Query saved HBDS structures from Python or HTTP with the embeddable HBDServlet. [Install and run a query](BNF/HBDServlet.md)

## Examples

- Explore space objects and their orbital records. [Satellite World Simple Structure](doc/SATELLITE_MODEL_SOURCES.md)
- Follow connections across transport networks. [Transportation Links model](HBDS/transportation_links/transportation_links.json)
- Browse earthquake and volcano data. [OpenBEXI GEO diagrams](doc/geo/README.md) · [Model JSON](HBDS/openbexi_geo/openbexi_geo.json)
- See how users, filters and data sources fit together. [Archived OpenBEXI Timeline model](doc/OPENBEXI_TIMELINE_MODEL.md)

<details>
<summary>View the Satellite and Transportation diagrams</summary>

![Satellite World Simple Structure HBDS diagram](pictures/satellite_world_simple_structure.png)

![Transportation Links HBDS diagram](pictures/transportation_links.png)

</details>

## Documentation

- [Modeling tutorial](doc/HBDS_MODELING_TUTORIAL.md) and [HBDS glossary](doc/HBDS_GLOSSARY.md)
- [Layout and optimization](doc/LAYOUT_OPTIMIZATION.md)
- [OpenBEXI Timeline model](doc/OPENBEXI_TIMELINE_MODEL.md) and [recreation prompt](prompts/openbexi_timeline_prompt.MD)
- [Diagram contract](doc/HBDS_STRUCTURAL_DIAGRAM_PROFILE_V1.md) and [JSON schemas](schemas/README.md)
- [Documentation catalog](doc/README.md) and [proposed functor API](openapi_docs/README.md)
- [Testing and integration](Test_and_Integration.md), [roadmap](Roadmap.md), and [open issues](https://github.com/arcazj/openbexi_hbds/issues)

## Development

From the project root, install the test dependencies and run the quick checks with Python 3.9+ and Node.js 18+.

```sh
python3 -m pip install -r tests_and_integration/requirements.txt
python3 -B tests_and_integration/scripts/run.py --profile quick
```

For browser tests and release checks, see the [qualification guide](tests_and_integration/README.md).

## License

**Personal noncommercial use, student and educator activities, academic and
other noncommercial research, and qualifying charities and nonprofits are free.**
Business use requires a paid commercial agreement unless it qualifies for an
exemption under the **Commercial and Exempt Use License**.

See [LICENSE.txt](LICENSE.txt) and [commercial licensing](COMMERCIAL_LICENSE.md).
Licensing contact: [openbexi@gmail.com](mailto:openbexi@gmail.com).
Earlier MIT permissions and third-party terms remain in effect for their
respective material: [MIT notice](LICENSES/MIT-legacy.txt), [third-party notices](THIRD_PARTY_NOTICES.md).

## References

François Bouillé invented HBDS (Hypergraph-Based Data Structure) and published the model in 1977. [Original paper](https://link.springer.com/chapter/10.1007/978-3-642-48908-2_3) · [Bouillé’s ENSG course (PDF)](https://cours-fad-public.ensg.eu/pluginfile.php/1270/mod_imscp/content/1/res/10_-_La_structuration__le_modele_HBDS.pdf)

If ENSG opens its course index on your first visit, follow the PDF link here again.

- François Bouillé, Auto-Carto London (1986). [Interfacing Cartographic Knowledge Structures and Robotics (PDF)](https://cartogis.org/docs/proceedings/archive/auto-carto-london-vol-1/pdf/interfacing-cartographic-knowledge-structures.pdf)
- François Salgé and Marie Noëlle Sclafer, Auto-Carto IX (1989). [A Geographic Data Model Based on HBDS Concepts: The IGN Cartographic Data Base Model (PDF)](https://cartogis.org/docs/proceedings/archive/auto-carto-9/pdf/a-geographic-data-model-based-on-hbds-concepts-the-ign-cartographic-data-base-model.pdf)
