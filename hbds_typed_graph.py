"""Validated storage for the HBDS concepts outside the executable query subset.

The normalized model owns base TADs and canonical objects. This sidecar stores
advanced TADs, typed associations, and explicitly marked annotations of existing
identities; it never creates a second authoritative object collection.
"""
from __future__ import annotations

import base64
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json
import math
import re

BASE_TYPES = frozenset(("class", "classAttribute", "classLink", "object", "objectAttribute", "objectLink",
                       "hyperclass", "hyperattribute", "hyperlink", "mixedLink"))
EMBRYON_TYPES = frozenset(("classEmbryon", "attributeEmbryon", "linkEmbryon",
                          "hyperclassEmbryon", "hyperattributeEmbryon", "hyperlinkEmbryon"))
CONCEPT_TYPES = frozenset(("relation", "property", "set"))
TAD_TYPES = (BASE_TYPES - {"mixedLink"}) | EMBRYON_TYPES | {"prototype", "structure", "oStructure"}
ENTITY_TYPES = TAD_TYPES | CONCEPT_TYPES | {"mixedLink"}
ATTRIBUTE_TYPES = frozenset(("classAttribute", "hyperattribute", "objectAttribute", "attributeEmbryon", "hyperattributeEmbryon"))
LINK_TYPES = frozenset(("classLink", "hyperlink", "objectLink", "mixedLink", "linkEmbryon", "hyperlinkEmbryon"))
FEATURES = frozenset(("group-attributes", "multilinks", "embryon-provenance", "prototype-structure",
                      "o-structures", "concept-mappings", "typed-values", "class-inclusion", "inherited-correspondence",
                      "tad-associations-v1"))
TAD_ASSOCIATIONS = (
    ("classAttribute", "class", "AC_ASS", "CA_ASS"),
    ("classLink", "class", "LC_ASS", "CL_ASS"),
    ("objectAttribute", "object", "aO_ASS", "Oa_ASS"),
    ("objectLink", "object", "lO_ASS", "Ol_ASS"),
    ("object", "class", "OC_ASS", "CO_ASS"),
    ("object", "hyperclass", "OHC_ASS", "HCO_ASS"),
    ("class", "hyperclass", "CHC_ASS", "HCC_ASS"),
)
ORIGINS = {"classEmbryon":"class", "attributeEmbryon":"classAttribute", "linkEmbryon":"classLink",
           "hyperclassEmbryon":"hyperclass", "hyperattributeEmbryon":"hyperattribute", "hyperlinkEmbryon":"hyperlink"}
OWNERS = {"classAttribute":"class", "hyperattribute":"hyperclass", "attributeEmbryon":"classEmbryon",
          "hyperattributeEmbryon":"hyperclassEmbryon"}
ENDPOINTS = {"classLink":{"class"}, "hyperlink":{"hyperclass"}, "mixedLink":{"class","hyperclass"},
             "objectLink":{"object"}, "linkEmbryon":{"classEmbryon"}, "hyperlinkEmbryon":{"hyperclassEmbryon"}}
ROLE_PAIRS = {
    "tadAssociation": {(source, target) for source, target, _, _ in TAD_ASSOCIATIONS},
    "attributeOwner": set(OWNERS.items()),
    "objectClass": {("object", "class")},
    "objectAttributeOwner": {("objectAttribute", "object")},
    "attributeDefinition": {("objectAttribute", "classAttribute")},
    "linkSource": {(a,b) for a,bs in ENDPOINTS.items() for b in bs},
    "linkTarget": {(a,b) for a,bs in ENDPOINTS.items() for b in bs},
    "objectLinkDefinition": {("objectLink", b) for b in ("classLink","hyperlink","mixedLink")},
    "attributeComponent": {(a,a) for a in ATTRIBUTE_TYPES},
    "linkComponent": {(a,a) for a in ("classLink","hyperlink","linkEmbryon","hyperlinkEmbryon")},
    "inclusion": {(a,b) for a in ("class","hyperclass") for b in ("class","hyperclass")}
        | {(a,b) for a in ("classEmbryon","hyperclassEmbryon") for b in ("classEmbryon","hyperclassEmbryon")},
    "ordinaryInheritance": {("class","class")},
    "attributeCorrespondence": {("hyperattribute","classAttribute"),("hyperattributeEmbryon","attributeEmbryon")},
    "ordinaryAttributeOrigin": {("classAttribute","classAttribute")},
    "linkCorrespondence": {("hyperlink","classLink"),("hyperlinkEmbryon","linkEmbryon")},
    "embryonOrigin": set(ORIGINS.items()),
    "prototypeComponent": {("prototype","prototype")},
    "prototypeEmbryon": {("prototype",b) for b in ("classEmbryon","hyperclassEmbryon")},
    "prototypeStructure": {("prototype","structure")},
    "structureComponent": {("structure","structure")},
    "structureMember": {("structure",b) for b in ("class","hyperclass")},
    "structureOccurrence": {("structure","oStructure")},
    "oStructureComponent": {("oStructure","oStructure")},
    "kernel": {("oStructure","object")},
    "componentObject": {("oStructure","object")},
    "conceptMapping": {("relation",b) for b in ("classLink","hyperlink","linkEmbryon","hyperlinkEmbryon","mixedLink")}
        | {("property",b) for b in ("classAttribute","hyperattribute","attributeEmbryon","hyperattributeEmbryon")}
        | {("set",b) for b in ("class","hyperclass","classEmbryon","hyperclassEmbryon")},
    "inverseRelation": {(a,a) for a in LINK_TYPES},
}
ACYCLIC_ROLES = frozenset(("inclusion", "ordinaryInheritance", "attributeComponent", "linkComponent",
                           "prototypeComponent", "structureComponent", "oStructureComponent"))
INTEGER = re.compile(r"(?:0|-[1-9][0-9]*|[1-9][0-9]*)\Z")
DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z")


def fail(code, message):
    # Imported at invocation, after hbds_database has initialized its API.
    from hbds_database import DatabaseError
    raise DatabaseError(code, message)


def virtual_id(prefix, *parts):
    return prefix + base64.urlsafe_b64encode(json.dumps(parts, ensure_ascii=False,
        separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")


def _keys(value, allowed, required, context):
    if not isinstance(value, dict) or not required <= value.keys() or set(value)-set(allowed):
        fail("invalid_typed_fields", context)


def _json(value, depth=0, resolve=None):
    if depth > 64:
        fail("typed_value_limit", "Value nesting exceeds 64")
    if value is None or isinstance(value, (str, bool)):
        return
    if isinstance(value, int):
        if abs(value) > 9007199254740991:
            fail("unsafe_integer_encoding", "Use a lexical hbds-value-v1 integer for values beyond JavaScript's exact range")
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            fail("invalid_typed_value", "Non-finite JSON number")
        return
    if isinstance(value, list):
        for item in value: _json(item, depth+1, resolve)
        return
    if isinstance(value, dict) and all(isinstance(k,str) for k in value):
        if value.get("encoding") == "hbds-value-v1":
            validate_typed_value(value, resolve, depth=depth+1)
        else:
            for item in value.values(): _json(item, depth+1, resolve)
        return
    fail("invalid_typed_value", "Value is not finite JSON")


def _number(value, integer=False):
    if not isinstance(value,str) or len(value)>10000 or not (INTEGER if integer else DECIMAL).fullmatch(value):
        fail("invalid_numeric_encoding", "Exact numeric components require finite lexical strings")
    try:
        if not Decimal(value).is_finite(): raise InvalidOperation
    except InvalidOperation:
        fail("invalid_numeric_encoding", value)


def validate_typed_value(value, resolve=None, depth=0):
    if depth>64: fail("typed_value_limit", "Value nesting exceeds 64")
    if not isinstance(value,dict) or value.get("encoding")!="hbds-value-v1":
        fail("invalid_typed_value", "Expected hbds-value-v1")
    domain=value.get("domain")
    fields={"null":{"value"},"boolean":{"value"},"string":{"value"},"integer":{"value"},"float":{"value"},
        "rational":{"numerator","denominator"},"complex":{"real","imaginary"},"gaussianComplex":{"real","imaginary"},
        "quaternion":{"components"},"octonion":{"components"},"vector":{"shape","components"},
        "matrix":{"shape","components"},"tensor":{"shape","components"},"list":{"items"},
        "group":{"members"},"fuzzy":{"encodingId","payload"}}
    if not isinstance(domain,str) or domain not in fields: fail("unsupported_value_domain",str(domain))
    required={"encoding","domain"}|fields[domain]
    _keys(value,required|{"unit"},required,"Value "+domain)
    if "unit" in value and (not isinstance(value["unit"],str) or not value["unit"].strip()):
        fail("invalid_unit_reference","Unit identifier must be nonempty")
    if domain=="null" and value["value"] is not None: fail("invalid_typed_value","Known null requires null")
    elif domain=="boolean" and not isinstance(value["value"],bool): fail("invalid_typed_value","Boolean required")
    elif domain=="string" and not isinstance(value["value"],str): fail("invalid_typed_value","String required")
    elif domain in ("integer","float"): _number(value["value"],domain=="integer")
    elif domain=="rational":
        _number(value["numerator"],True);_number(value["denominator"],True)
        n,d=int(value["numerator"]),int(value["denominator"])
        if d<=0 or math.gcd(n,d)!=1: fail("invalid_rational","Require reduced numerator and positive nonzero denominator")
    elif domain in ("complex","gaussianComplex"):
        _number(value["real"],domain=="gaussianComplex");_number(value["imaginary"],domain=="gaussianComplex")
    elif domain in ("quaternion","octonion"):
        parts=value["components"]
        if not isinstance(parts,list) or len(parts)!=(4 if domain=="quaternion" else 8): fail("invalid_components",domain)
        for part in parts: _number(part)
    elif domain in ("vector","matrix","tensor"):
        shape=value["shape"];parts=value["components"]
        if not isinstance(shape,list) or not shape or any(type(n) is not int or n<0 for n in shape): fail("invalid_dimensions",domain)
        if (domain=="vector" and len(shape)!=1) or (domain=="matrix" and len(shape)!=2): fail("invalid_dimensions",domain)
        if not isinstance(parts,list) or math.prod(shape)!=len(parts): fail("invalid_dimensions","Row-major component count")
        for part in parts: validate_typed_value(part,resolve,depth+1)
    elif domain=="list":
        if not isinstance(value["items"],list): fail("invalid_typed_value","Ordered list required")
        for item in value["items"]: validate_typed_value(item,resolve,depth+1)
    elif domain=="group":
        if not isinstance(value["members"],list): fail("invalid_typed_value","Group members required")
        seen=set()
        for member in value["members"]:
            _keys(member,{"attribute","value"},{"attribute","value"},"Group member")
            ref=member["attribute"]
            if not isinstance(ref,dict) or not isinstance(ref.get("type"),str) or ref["type"] not in ATTRIBUTE_TYPES: fail("invalid_group_member","Attribute reference required")
            if not isinstance(ref.get("id"),str) or not ref["id"].strip(): fail("invalid_group_member","Attribute identity required")
            key=(ref.get("type"),ref["id"])
            if key in seen: fail("duplicate_group_member",str(key))
            seen.add(key)
            if resolve: resolve(ref)
            validate_typed_value(member["value"],resolve,depth+1)
    elif domain=="fuzzy":
        if not isinstance(value["encodingId"],str) or not value["encodingId"].strip(): fail("invalid_fuzzy_encoding","Declared encodingId required")
        _json(value["payload"],depth+1,resolve)


def native_index(model, closure=None, typed_graph=None):
    """Deterministic identity/association projection shared with query recipes."""
    from hbds_database import classification
    graph=model["hypergraph"]; entities={}; edges=[]
    annotations = (typed_graph or {}).get("entities", [])
    kinds = {(r["type"], r["id"]): r["kind"] for r in annotations
             if isinstance(r, dict) and r.get("native") is True
             and all(isinstance(r.get(field), str) for field in ("type", "id", "kind"))}
    def add(entity_type, identity, **fields):
        key=(entity_type,identity)
        if key in entities: fail("duplicate_native_identity",str(key))
        if key in kinds:
            fields["kind"] = kinds[key]
        entities[key]={"type":entity_type,"id":identity,**fields}
        return key
    def edge(role,source,target): edges.append((role,source,target))
    nodes={n["id"]:n for n in graph.get("class",[])}
    node_refs={i:add("hyperclass" if n.get("type")=="hyperclass" else "class",i) for i,n in nodes.items()}
    attrs={};owners={}
    for identity,node in nodes.items():
        for attr in node.get("attributes",[]):
            kind="hyperattribute" if node_refs[identity][0]=="hyperclass" else "classAttribute"
            key=add(kind,attr["id"],kind=attr.get("kind",attr.get("genre","scalar")))
            attrs[attr["id"]]=key;owners[attr["id"]]=identity
            edge("attributeOwner",key,node_refs[identity])
    links={}
    for link in graph.get("link",[]):
        source,target=node_refs[link["sourceClassId"]],node_refs[link["targetClassId"]]
        kind="hyperlink" if source[0]==target[0]=="hyperclass" else "classLink" if source[0]==target[0]=="class" else "mixedLink"
        key=add(kind,link["id"],kind=link.get("kind","binary"));links[link["id"]]=key
        edge("linkSource",key,source);edge("linkTarget",key,target)
    for member in graph.get("membership",[]): edge("inclusion",node_refs[member["hyperclassId"]],node_refs[member["classId"]])
    for inherited in graph.get("inheritance",[]): edge("ordinaryInheritance",node_refs[inherited["subClassId"]],node_refs[inherited["superClassId"]])
    if closure is None: closure=classification(model,typed_graph)
    effective=defaultdict(dict)
    for cls in (i for i,n in nodes.items() if n.get("type")!="hyperclass"):
        for attr,owner in owners.items():
            if owner not in closure[cls]: continue
            actual=attrs[attr]
            projected=actual if owner==cls else add("classAttribute",virtual_id("ca:",cls,attr),kind=entities[actual]["kind"])
            effective[cls][attr]=projected
            if projected!=actual:
                edge("attributeOwner",projected,node_refs[cls])
                edge("attributeCorrespondence" if actual[0]=="hyperattribute" else "ordinaryAttributeOrigin",actual,projected)
    concrete=defaultdict(list)
    for identity,ref in node_refs.items():
        if ref[0]=="class":
            for ancestor in closure[identity]:
                concrete[ancestor].append(identity)
    for link in graph.get("link",[]):
        origin=links[link["id"]]
        for source in concrete[link["sourceClassId"]]:
            for target in concrete[link["targetClassId"]]:
                if (source,target)==(link["sourceClassId"],link["targetClassId"]):
                    continue
                projected=add("classLink",virtual_id("cl:",link["id"],source,target),kind=entities[origin]["kind"])
                edge("linkSource",projected,node_refs[source]);edge("linkTarget",projected,node_refs[target])
                if origin[0]=="hyperlink":
                    edge("linkCorrespondence",origin,projected)
    objects={o["id"]:o for o in graph.get("object",[])}
    for obj in objects.values():
        ref=add("object",obj["id"]);edge("objectClass",ref,node_refs[obj["classId"]])
        values={v["attributeId"]:v["value"] for v in obj.get("attributeValues",[])}
        for attr,definition in effective[obj["classId"]].items():
            value_ref=add("objectAttribute",virtual_id("oa:",obj["id"],attr),kind=entities[definition]["kind"],
                state="known" if attr in values else "missing",**({"value":values[attr]} if attr in values else {}))
            edge("objectAttributeOwner",value_ref,ref);edge("attributeDefinition",value_ref,definition)
    for link in graph.get("objectLink",[]):
        ref=add("objectLink",link["id"],kind="binary")
        edge("objectLinkDefinition",ref,links[link["classLinkId"]])
        edge("linkSource",ref,("object",link["sourceObjectId"]));edge("linkTarget",ref,("object",link["targetObjectId"]))
    return entities,edges


def validate_typed_graph(graph, normalized_model, structure_id=None):
    _keys(graph,{"formatVersion","structureId","requiredFeatures","entities","associations"},
          {"formatVersion","entities","associations"},"typedGraph")
    if graph["formatVersion"]!=1 or type(graph["formatVersion"]) is not int: fail("unsupported_typed_graph","Expected formatVersion 1")
    if structure_id is not None and graph.get("structureId",structure_id)!=structure_id: fail("cross_structure_reference","Wrong graph structureId")
    scope=graph.get("structureId",structure_id)
    if scope is not None and (not isinstance(scope,str) or not scope.strip()): fail("invalid_structure_identity",str(scope))
    required=graph.get("requiredFeatures",[])
    if not isinstance(required,list) or any(not isinstance(v,str) or v not in FEATURES for v in required): fail("unsupported_semantic_feature",str(required))
    if len(set(required))!=len(required): fail("unsupported_semantic_feature","Duplicate required feature")
    if not isinstance(graph["entities"],list) or not isinstance(graph["associations"],list): fail("invalid_typed_graph","Entity and association arrays required")
    entities,implicit=native_index(normalized_model,typed_graph=graph)
    native=set(entities);seen=set()
    for entity in graph["entities"]:
        _keys(entity,{"type","id","native","name","kind"},{"type","id"},"Entity")
        kind,identity=entity["type"],entity["id"]
        if not isinstance(kind,str) or kind not in ENTITY_TYPES or not isinstance(identity,str) or not identity.strip(): fail("invalid_typed_identity",str(entity))
        key=(kind,identity)
        if key in seen: fail("duplicate_typed_identity",str(key))
        seen.add(key)
        if "name" in entity and not isinstance(entity["name"],str): fail("invalid_typed_name",str(key))
        if "native" in entity and type(entity["native"]) is not bool: fail("invalid_typed_fields","native must be boolean")
        if key in native:
            if entity.get("native") is not True: fail("duplicate_native_identity",str(key))
            entities[key]={**entities[key],**entity}
        else:
            if kind in BASE_TYPES or entity.get("native"): fail("noncanonical_base_entity",str(key))
            entities[key]=entity
        if "kind" in entity:
            allowed={"scalar","group"} if kind in ATTRIBUTE_TYPES else {"binary","multilink"} if kind in LINK_TYPES-{"objectLink"} else set()
            if not isinstance(entity["kind"],str) or entity["kind"] not in allowed: fail("invalid_composite_kind",str(key))

    def resolve(ref):
        _keys(ref,{"type","id","structureId","direction"},{"type","id"},"Typed reference")
        if ref.get("structureId",scope)!=scope: fail("cross_structure_reference",str(ref))
        if not isinstance(ref["type"],str) or not isinstance(ref["id"],str) or not ref["id"].strip(): fail("invalid_typed_identity",str(ref))
        key=(ref["type"],ref["id"])
        if key not in entities: fail("unknown_typed_reference",str(ref))
        direction=ref.get("direction","forward")
        if direction not in ("forward","reverse") or ("direction" in ref and key[0] not in LINK_TYPES): fail("invalid_link_view",str(ref))
        return key

    edges=set(implicit);explicit=set();association_ids=set();positions=defaultdict(set)
    for association in graph["associations"]:
        _keys(association,{"id","role","source","target","position"},{"id","role","source","target"},"Association")
        identity=association["id"];role=association["role"]
        if not isinstance(identity,str) or not identity.strip() or identity in association_ids: fail("duplicate_association_id",str(identity))
        association_ids.add(identity)
        source,target=resolve(association["source"]),resolve(association["target"])
        if not isinstance(role,str) or role not in ROLE_PAIRS or (source[0],target[0]) not in ROLE_PAIRS[role]: fail("association_type_mismatch",str(association))
        if role == "tadAssociation" and "tad-associations-v1" not in required:
            fail("unsupported_semantic_feature", "tadAssociation requires tad-associations-v1")
        if association["source"].get("direction","forward")!="forward": fail("invalid_link_view","Association source uses stored orientation")
        if association["target"].get("direction","forward")!="forward" and role!="linkComponent":
            fail("invalid_link_view","Reverse views are only permitted on link component references")
        fact=(role,source,target)
        oriented_fact=(*fact,association["target"].get("direction","forward"))
        if oriented_fact in explicit: fail("duplicate_association",str(fact))
        explicit.add(oriented_fact);edges.add(fact)
        if role in ("attributeComponent","linkComponent"):
            expected="group" if role=="attributeComponent" else "multilink"
            if entities[source].get("kind")!=expected: fail("noncomposite_parent",str(source))
            position=association.get("position")
            if type(position) is not int or position<0 or position in positions[(role,source)]: fail("invalid_component_order",str(source))
            positions[(role,source)].add(position)
        elif "position" in association: fail("invalid_component_order","Position applies only to attribute/link components")

    outgoing=defaultdict(set);incoming=defaultdict(set)
    for role,source,target in edges:
        outgoing[(role,source)].add(target);incoming[(role,target)].add(source)
    def exactly(role,key,inverse=False):
        targets=(incoming if inverse else outgoing)[(role,key)]
        if len(targets)!=1: fail("invalid_typed_cardinality",f"{key}: {role} requires exactly one reference")
        return next(iter(targets))
    for key,entity in entities.items():
        if key[0] in OWNERS: exactly("attributeOwner",key)
        if key[0] in LINK_TYPES:
            source=exactly("linkSource",key);target=exactly("linkTarget",key)
            if key[0]=="mixedLink" and source[0]==target[0]: fail("invalid_mixed_link",str(key))
        if key[0]=="object": exactly("objectClass",key)
        if key[0]=="objectAttribute":
            exactly("objectAttributeOwner",key);exactly("attributeDefinition",key)
            if entity.get("state")=="known":
                _json(entity["value"],resolve=resolve)
        if key[0]=="objectLink": exactly("objectLinkDefinition",key)
        if key[0]=="oStructure":
            kernel=exactly("kernel",key);exactly("structureOccurrence",key,inverse=True)
            if kernel in outgoing[("componentObject",key)]: fail("kernel_component_overlap",str(key))

    for role in ACYCLIC_ROLES:
        visiting=set();visited=set()
        def visit(node):
            if node in visiting: fail("typed_composition_cycle",role+": "+str(node))
            if node in visited: return
            visiting.add(node)
            for child in outgoing[(role,node)]: visit(child)
            visiting.remove(node);visited.add(node)
        for node in list(entities): visit(node)

    def contains(container,member):
        pending=[container];visited=set()
        while pending:
            current=pending.pop()
            if current in visited: continue
            visited.add(current)
            if current==member: return True
            pending.extend(outgoing[("inclusion",current)])
            # Effective inheritance eligibility is broader than direct CONT;
            # its persisted ordinary-inheritance edges remain separate.
            pending.extend(incoming[("ordinaryInheritance",current)])
        return False
    for role,source,target in edges:
        if role == "tadAssociation" and source[0] in ("objectAttribute", "objectLink"):
            if source[0] == "objectAttribute":
                declaration = exactly("attributeDefinition",source)
                definitions = {declaration} | incoming[("ordinaryAttributeOrigin",declaration)]
            else:
                declaration = exactly("objectLinkDefinition",source)
                left = exactly("objectClass",exactly("linkSource",source))[1]
                right = exactly("objectClass",exactly("linkTarget",source))[1]
                definitions = {declaration, ("classLink",virtual_id("cl:",declaration[1],left,right))}
            target_class = exactly("objectClass",target)
            if not any(("tadAssociation",d,target_class) in edges for d in definitions):
                fail("missing_association_declaration",f"{source} requires a declaration associated with {target_class}")
        if role=="embryonOrigin":
            incidence=("attributeOwner",) if source[0] in ("attributeEmbryon","hyperattributeEmbryon") else (
                "linkSource","linkTarget") if source[0] in ("linkEmbryon","hyperlinkEmbryon") else ()
            for relation in incidence:
                declared_origins=outgoing[("embryonOrigin",exactly(relation,source))]
                if declared_origins and exactly(relation,target) not in declared_origins:
                    fail("embryon_origin_mismatch",str((source,target)))
        if role=="attributeCorrespondence":
            if not contains(exactly("attributeOwner",source),exactly("attributeOwner",target)):
                fail("invalid_inherited_origin",str((source,target)))
        if role=="linkCorrespondence":
            if any(not contains(exactly(end,source),exactly(end,target)) for end in ("linkSource","linkTarget")):
                fail("invalid_inherited_origin",str((source,target)))
        if role=="inverseRelation":
            if exactly("linkSource",source)!=exactly("linkTarget",target) or exactly("linkTarget",source)!=exactly("linkSource",target):
                fail("invalid_inverse_relation",str((source,target)))
        if role=="attributeComponent" and source[0]!="objectAttribute":
            if exactly("attributeOwner",source)!=exactly("attributeOwner",target): fail("component_owner_mismatch",str((source,target)))
        if role=="attributeComponent" and source[0]=="objectAttribute":
            if exactly("objectAttributeOwner",source)!=exactly("objectAttributeOwner",target): fail("component_owner_mismatch",str((source,target)))
            definitions=(exactly("attributeDefinition",source),exactly("attributeDefinition",target))
            def origin(ref):
                origins=incoming[("attributeCorrespondence",ref)]|incoming[("ordinaryAttributeOrigin",ref)]
                return next(iter(origins)) if len(origins)==1 else ref
            if ("attributeComponent",origin(definitions[0]),origin(definitions[1])) not in edges:
                fail("object_component_mismatch",str((source,target)))
    for association in graph["associations"]:
        if association["role"]!="linkComponent": continue
        source,target=resolve(association["source"]),resolve(association["target"])
        target_ends=(exactly("linkSource",target),exactly("linkTarget",target))
        if association["target"].get("direction")=="reverse": target_ends=target_ends[::-1]
        if (exactly("linkSource",source),exactly("linkTarget",source))!=target_ends:
            fail("component_endpoint_mismatch",str((source,target)))
    return None
