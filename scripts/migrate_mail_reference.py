"""Upgrade the registered Mail reference example from its audited generation.

Run without --apply to rehearse in a temporary database. New UUIDs are allocated
once in mail_reference_ids.json, so a retry retains the identities from rehearsal.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hbds_database import DatabaseStore, MAIL
from hbds_typed_graph import virtual_id

SOURCE_REVISION = "d99d59950314b2cef9ff62da811e2f97c41cb30846f71e0952b65ba6043b14a2"
PREFIX = "hyperclass_mail_carrier_with_links_"
ASSIGNMENT, PERSON, MAIL_KIND, LETTER, PACKAGE, PARTY, ORG, OFFICE = [
    PREFIX + str(i) for i in range(1, 9)]
OFFICE_NAME = OFFICE + "_attr_001"
DATES = MAIL_KIND + "_attr_008"
SENT = MAIL_KIND + "_attr_002"
RECEIVED = MAIL_KIND + "_attr_003"
EXPECTED = dict(objects=470, objectLinks=584, attributeValues=4022)


def position(x, y):
    return dict(x=x, y=y, z=0)


def arrange_classes(raw):
    nodes = {n["id"]: n for n in raw["hypergraph"]["class"]}
    for node, x, y, w, h in [(MAIL_KIND, -6.3, 1.3, 7.3, 7.1), (LETTER, -7.55, 2.65, 2.55, 2.65),
                              (PACKAGE, -7.55, -.45, 2.55, 2.65), (PARTY, 6.1, 1.3, 7.9, 7.1),
                              (PERSON, 5.4, 2.85, 3.2, 2.55), (ORG, 6.1, -.45, 6.1, 3.45),
                              (OFFICE, 5.95, -.65, 2.8, 2.45), (ASSIGNMENT, -.3, -5.35, 3.8, 2.55)]:
        nodes[node].update(position=position(x, y), size=dict(width=w, height=h))


def revise_metamodel(raw):
    graph = raw["hypergraph"]
    nodes = {n["id"]: n for n in graph["class"]}
    assignment = nodes[ASSIGNMENT]
    assignment.update(name="Carrier Assignment", description="An employment assignment identified by Employee ID in this sample.")
    assignment["attributes"] = [a for a in assignment["attributes"] if a["name"] in ("Employee ID", "Delivery route")]
    nodes[PERSON]["description"] = "A person who can hold a carrier assignment, send correspondence or receive mail."
    nodes[MAIL_KIND]["attributes"].append(dict(id=DATES, name="Transit dates", kind="group",
        description="The ordered pair of item-level Sent date and Received date declarations. Read each component for its value."))

    def add_node(identity, label, description, template, attrs):
        node = dict(id=identity, name=label, description=description,
                    type=template["type"], rendering=copy.deepcopy(template["rendering"]), attributes=attrs)
        graph["class"].append(node)
        nodes[identity] = node

    add_node(PARTY, "Postal Party", "A natural person or an organizational unit that can originate or be addressed on mail.",
             nodes[MAIL_KIND], [])
    add_node(ORG, "Organization", "An organization or unit acting in the postal correspondence network.",
             nodes[MAIL_KIND], [])
    add_node(OFFICE, "Post Office", "A local postal office. Each office in the sample has a distinct directory name.",
             nodes[PERSON], [dict(id=OFFICE_NAME, name="Name", type="string", description="The office name in the source directory.")])
    for parent, children in [(PARTY, [PERSON, ORG]), (ORG, [OFFICE])]:
        nodes[parent]["children"] = children
        for child in children:
            nodes[child]["parentClassId"] = parent
            graph["membership"].append(dict(id=f"membership:{parent}:{child}", classId=child, hyperclassId=parent))
    arrange_classes(raw)
    for owner in (PARTY, ORG):
        render = nodes[owner]["rendering"]
        render["class"].update(color="#dcfce7", metallicColor="#a7f3d0", borderColor="#047857", opacity=.16)
        render["textColor"] = "#064e3b"
    raw["metadata"].update(preserveLayout=True, purpose=(
        "Trace dispatch and receipt, carrier assignments and their offices. Explore the correspondence parties, "
        "grouped declarations and reusable dispatch and addressing structures."))
    raw["metadata"]["layout"].pop("fit", None)  # Fit the new eight-node drawing on load.
    sends, receipt = graph["link"]
    sends["description"] = "A carrier assignment dispatches an item. The inverse gives its dispatching assignments."
    receipt["rendering"].update(labelText="is received by", labelPositionAlongPath=.74)
    for name, label, src, dst, desc, lane, fraction in [
            ("held-by", "held by", ASSIGNMENT, PERSON, "The person holding the assignment. Read backwards to find that person's assignments.", -.55, .37),
            ("based-at", "based at", ASSIGNMENT, OFFICE, "The assigned office. Read backwards to list assignments at the office.", .55, .68),
            ("addressing", "addressing", MAIL_KIND, PARTY, "The ordered addressing roles of an item, originator and addressee.", 0, .50),
            ("originator", "originator", MAIL_KIND, PARTY, "The author or originating party. Read backwards to find items originating with the party.", 1.1, .27),
            ("addressee", "addressee", MAIL_KIND, PARTY, "The intended recipient. Actual receipt is recorded independently.", -1.1, .72)]:
        rendering = copy.deepcopy(receipt["rendering"])
        rendering.update(labelText=label, lineColor="#475569", labelColor="#1e293b",
                         labelBackgroundColor="#f8fafc", curveOffset=lane, labelPositionAlongPath=fraction)
        link = dict(id="link:"+name, name=label, sourceClassId=src, targetClassId=dst,
                    description=desc, rendering=rendering)
        if name == "addressing":
            link["kind"] = "multilink"
            rendering["lineStyle"] = "dashed"
        graph["link"].append(link)


def revise_instances(objects, edges, ids):
    new_objects = []
    old_fields = {ASSIGNMENT + f"_attr_{i:03d}": PERSON + f"_attr_{j:03d}" for i,j in [(1,1),(2,2),(6,4)]}
    directory = {(a["attributeId"], a["value"]) for o in objects if o["classId"] == PERSON for a in o["attributeValues"]}
    for obj in objects:
        if obj["classId"] != ASSIGNMENT:
            continue
        keys = ids["assignments"][obj["id"]]
        fields = {a["attributeId"]: a["value"] for a in obj["attributeValues"]}
        office = fields.pop(ASSIGNMENT+"_attr_005")
        person_values = [dict(attributeId=target, value=fields.pop(original)) for original,target in old_fields.items()]
        phone = next(a for a in person_values if a["attributeId"] == PERSON+"_attr_004")
        if (phone["attributeId"],phone["value"]) in directory:
            raise ValueError("Carrier phone already present in the recipient directory")
        new_objects.append(dict(id=keys["person"], classId=PERSON, attributeValues=person_values))
        obj["attributeValues"] = [dict(attributeId=i,value=v) for i,v in fields.items()]
        for key, role, target in [("holderLink","held-by",keys["person"]),("officeLink","based-at",ids["offices"][office])]:
            edges.append(dict(id=keys[key], classLinkId="link:"+role, sourceObjectId=obj["id"], targetObjectId=target))
    objects.extend(new_objects)
    for name, identity in ids["offices"].items():
        objects.append(dict(id=identity, classId=OFFICE, attributeValues=[dict(attributeId=OFFICE_NAME,value=name)]))


def revise_typed(typed, objects, edges):
    """Use the stored declaration or its precise concrete projection for each origin."""
    def entity(entity_type, identity, name, **fields):
        typed["entities"].append(dict(type=entity_type, id=identity, name=name, **fields))
        return (entity_type, identity)

    def associate(role, source, target, **fields):
        typed["associations"].append(dict(id=f"{role}/{source[1]}/{target[1]}", role=role,
            source=dict(type=source[0], id=source[1]), target=dict(type=target[0], id=target[1]), **fields))

    typed["requiredFeatures"] = ["group-attributes", "multilinks", "embryon-provenance", "prototype-structure",
                                 "o-structures", "concept-mappings", "inherited-correspondence"]
    kinds = {}
    embryons = {}
    for key, label, kind, identity in [
            ("mail","Mail","hyperclass",MAIL_KIND), ("letter","Letter","class",LETTER), ("package","Package","class",PACKAGE),
            ("party","Postal Party","hyperclass",PARTY), ("organization","Organization","hyperclass",ORG),
            ("person","Person","class",PERSON), ("post-office","Post Office","class",OFFICE)]:
        kinds[key] = kind, identity
        embryons[key] = entity(kind+"Embryon", "embryon:"+key, label+" template")
        associate("embryonOrigin", embryons[key], kinds[key])
    for parent, child in [("mail","letter"),("mail","package"),("party","person"),("party","organization"),("organization","post-office")]:
        associate("inclusion", embryons[parent], embryons[child])

    for label, attr, composite in [("dates",DATES,True),("sent",SENT,False),("received",RECEIVED,False)]:
        hk, ck = "mail-"+label, "letter-"+label
        kinds[hk] = ("hyperattribute",attr)
        kinds[ck] = ("classAttribute",virtual_id("ca:",LETTER,attr))
        attr_name = {"dates":"Transit dates","sent":"Sent date","received":"Received date"}[label]
        for key, owner, typ in [(hk,"mail","hyperattributeEmbryon"),(ck,"letter","attributeEmbryon")]:
            embryons[key] = entity(typ, "embryon:"+key, owner.title()+" "+attr_name, kind="group" if composite else "scalar")
            associate("attributeOwner",embryons[key],embryons[owner])
            associate("embryonOrigin",embryons[key],kinds[key])
        associate("attributeCorrespondence",embryons[hk],embryons[ck])
    for label in ["addressing","originator","addressee"]:
        hk, ck = "mail-"+label, "letter-"+label
        kinds[hk] = ("hyperlink","link:"+label)
        kinds[ck] = ("classLink",virtual_id("cl:","link:"+label,LETTER,PERSON))
        for key, src, dst, typ in [(hk,"mail","party","hyperlinkEmbryon"),(ck,"letter","person","linkEmbryon")]:
            embryons[key] = entity(typ, "embryon:"+key, src.title()+" "+label, kind="multilink" if label=="addressing" else "binary")
            associate("linkSource",embryons[key],embryons[src])
            associate("linkTarget",embryons[key],embryons[dst])
            associate("embryonOrigin",embryons[key],kinds[key])
        associate("linkCorrespondence",embryons[hk],embryons[ck])
    for role, group, leaves in [("attributeComponent","dates",["sent","received"]),("linkComponent","addressing",["originator","addressee"])]:
        for index, component in enumerate(leaves):
            for target, owner in [(kinds,"mail"),(embryons,"mail"),(embryons,"letter")]:
                associate(role,target[owner+"-"+group],target[owner+"-"+component],position=index)

    for kind, identity, name, targets in [
            ("set","set:mail","Mail items",["mail","letter","package"]),
            ("property","property:sent-date","Date of dispatch",["mail-sent","letter-sent"]),
            ("relation","relation:originator","Originating party",["mail-originator","letter-originator"])]:
        concept = entity(kind,identity,name)
        for key in targets:
            associate("conceptMapping",concept,kinds[key])
            associate("conceptMapping",concept,embryons[key])
        if kind=="property":
            associate("conceptMapping",concept,("classAttribute",virtual_id("ca:",PACKAGE,SENT)))
    for key, name in [("based-at","based at"),("held-by","held by")]:
        relation = entity("relation","relation:"+key,name)
        associate("conceptMapping",relation,("classLink","link:"+key))

    prototype, structure, occurrence = {}, {}, {}
    for key, title in [("dispatch","Postal dispatch"),("addressing","Correspondence addressing")]:
        prototype[key] = entity("prototype","prototype:"+key,title+" template")
        structure[key] = entity("structure","structure:"+key,title)
        occurrence[key] = entity("oStructure","occurrence:"+key,title+" for M-L001")
        associate("prototypeStructure",prototype[key],structure[key])
        associate("structureOccurrence",structure[key],occurrence[key])
    for role, items in [("prototypeComponent",prototype),("structureComponent",structure),("oStructureComponent",occurrence)]:
        associate(role,items["dispatch"],items["addressing"])
    for key in ["mail","letter","package"]:
        associate("prototypeEmbryon",prototype["dispatch"],embryons[key])
        associate("structureMember",structure["dispatch"],kinds[key])
    associate("structureMember",structure["dispatch"],("class",ASSIGNMENT))
    for key in ["party","person","organization","post-office"]:
        associate("prototypeEmbryon",prototype["addressing"],embryons[key])
        associate("structureMember",structure["addressing"],kinds[key])

    letter = next(o["id"] for o in objects if any(a["attributeId"]==MAIL_KIND+"_attr_001" and a["value"]=="M-L001" for a in o["attributeValues"]))
    recipient, = [e["targetObjectId"] for e in edges if e["sourceObjectId"]==letter and e["classLinkId"]==PREFIX+"link_3_to_2_002"]
    dispatcher, = [e["sourceObjectId"] for e in edges if e["targetObjectId"]==letter and e["classLinkId"]==PREFIX+"link_1_to_3_001"]
    # This worked addressing example uses the one confirmed recipient whose
    # directory address also matches the address printed on the letter.
    fields = {o["id"]: {a["attributeId"]: a["value"] for a in o["attributeValues"]} for o in objects}
    if fields[recipient][PERSON+"_attr_003"] != fields[letter][LETTER+"_attr_004"]:
        raise ValueError("The letter and participant no longer match the addressing example")
    associate("kernel",occurrence["dispatch"],("object",letter))
    associate("componentObject",occurrence["dispatch"],("object",dispatcher))
    associate("kernel",occurrence["addressing"],("object",recipient))


def migrate(root, apply):
    store = DatabaseStore(root)
    snapshot = store.load_snapshot(MAIL)
    revision = snapshot["metadata"]["revision"]
    if revision == "b6d5f16a3501ae8fd2ad6899eda98ee8b895dcc14e4e722ede1d53bd9611a032":
        # The first expanded drawing needs more room for the five-row class pagers.
        raw = snapshot["rawModel"]
        arrange_classes(raw)
        if apply:
            store.save_model(MAIL,raw,expected_revision=revision)
            result = store.load_snapshot(MAIL)
            print(result["manifest"]["generation"],result["metadata"]["revision"],result["manifest"]["counts"])
        return
    if revision != SOURCE_REVISION:
        if any(e["id"] == "prototype:dispatch" for e in snapshot["typedGraph"]["entities"]):
            print("The dispatch reference model is already installed at", revision)
            return
        raise ValueError("Expected the audited Mail source revision "+SOURCE_REVISION)
    raw, typed = snapshot["rawModel"], snapshot["typedGraph"]
    graph = snapshot["model"]["hypergraph"]
    objects, edges = graph["object"], graph["objectLink"]
    original_edges = copy.deepcopy(edges)
    ids = json.loads(Path(__file__).with_name("mail_reference_ids.json").read_text(encoding="utf-8"))
    revise_metamodel(raw)
    revise_instances(objects,edges,ids)
    revise_typed(typed,objects,edges)

    def verify(snap):
        saved = snap["model"]["hypergraph"]
        if snap["manifest"]["counts"] != EXPECTED:
            raise RuntimeError(f"Unexpected counts {snap['manifest']['counts']}")
        by_id = {e["id"]:e for e in saved["objectLink"]}
        if any(by_id[e["id"]]!=e for e in original_edges):
            raise RuntimeError("Existing receipt or dispatch edge changed")
        print(snap["manifest"]["generation"],snap["metadata"]["revision"],EXPECTED)

    with tempfile.TemporaryDirectory(prefix="hbds-mail-rehearsal-") as folder:
        rehearsal = DatabaseStore(folder)
        rehearsal.save_snapshot(MAIL,raw,objects,edges,typed_graph=typed,minimal_collections=True)
        verify(rehearsal.load_snapshot(MAIL))
    if apply:
        store.save_snapshot(MAIL,raw,objects,edges,expected_revision=revision,typed_graph=typed)
        verify(store.load_snapshot(MAIL))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    migrate(args.root,args.apply)
