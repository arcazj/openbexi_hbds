"""Read-only, revision-pinned navigation over the registered HBDS typed graph."""
from collections import Counter, defaultdict, OrderedDict
from decimal import Decimal, localcontext
from fractions import Fraction
from functools import cached_property, lru_cache
import json
from pathlib import Path
from threading import RLock

from hbds_database import DatabaseError, classification, typed_class_edges
from hbds_queries import _in_range, _ordered_domain, _parts, _sum_values, _typed_equal
from hbds_typed_graph import ATTRIBUTE_TYPES, ENTITY_TYPES, LINK_TYPES, native_index, virtual_id


def invalid(message, code="invalid_workspace_query"):
    raise DatabaseError(code, message, 422)


# Each column navigates the same stored association in opposite directions.
# The catalog's output kind selects the correct typed branch of a shared role.
ROLE_RULES = (
    ("attributeOwner", "ATTOF HATTOF EATTOF EHATTOF", "ATT HATT EATT EHATT"),
    ("objectClass", "OBJOF", "OBJ"),
    ("objectAttributeOwner", "OATTOF", "OATT"),
    ("attributeDefinition", "VATTOF", "VATT"),
    ("linkSource", "INI HINI EINI EHINI OINI", "PSC HPSC EPSC EHPSC OPSC"),
    ("linkTarget", "FIN HFIN EFIN EHFIN OFIN", "NSC HNSC ENSC EHNSC ONSC"),
    ("inclusion", "CONT HCONT ECONT EHCONT", "CONTOF HCONTOF ECONTOF EHCONTOF"),
    ("attributeComponent", "ACOMP HACOMP OACOMP EACOMP EHACOMP", "ACOMPOF HACOMPOF OACOMPOF EACOMPOF EHACOMPOF"),
    ("linkComponent", "MLCOMP HMLCOMP EMLCOMP EHMLCOMP", "MLCOMPOF HMLCOMPOF EMLCOMPOF EHMLCOMPOF"),
    ("attributeCorrespondence", "IATT EIATT", "IATTOF EIATTOF"),
    ("linkCorrespondence", "ILINK EILINK", "ILINKOF EILINKOF"),
    ("embryonOrigin", "EAG ECG ELG EHAG EHCG EHLG", "EAGOF ECGOF ELGOF EHAGOF EHCGOF EHLGOF"),
    ("prototypeComponent", "PCOMP", "PCOMPOF"),
    ("prototypeEmbryon", "PCOMPEC PCOMPEHC", "PCOMPECOF PCOMPEHCOF"),
    ("prototypeStructure", "STRUCT", "PROTO"),
    ("structureComponent", "SCOMP", "SCOMPOF"),
    ("structureMember", "SCOMPC SCOMPHC", "SCOMPCOF SCOMPHCOF"),
    ("structureOccurrence", "OSTRUCT", "OSTRUCTOF"),
    ("oStructureComponent", "OSCOMP", "OSCOMPOF"),
    ("kernel", "OSKER", "OSKEROF"),
    ("componentObject", "OSCOMPOBJ", "OSCOMPOBJOF"),
    ("conceptMapping", "LREL HLREL ELREL EHLREL APROP HAPROP EAPROP EHAPROP CENS HCENS ECENS EHCENS", ""),
    ("linkSource", "app.sourceClass app.sourceHyperclass", "app.outgoingMixed"),
    ("linkTarget", "app.targetClass app.targetHyperclass", "app.incomingMixed"),
    ("objectLinkDefinition", "app.mixedDefinition", "app.mixedRealizations"),
)
RULES = {name: (role, inverse) for role, direct, reverse in ROLE_RULES
         for inverse, names in ((False, direct), (True, reverse)) for name in names.split()}
EFFECTIVE_METADATA = {
    "app.effectiveClassAttributes": ("classAttribute", "Effective attribute declarations on ordinary classes"),
    "app.effectiveHyperattributes": ("hyperattribute", "Effective attribute declarations on hyperclasses"),
    "app.effectiveClassLinks": ("classLink", "Applicable relationships between ordinary classes"),
    "app.effectiveHyperlinks": ("hyperlink", "Applicable relationships between hyperclasses"),
    "app.effectiveMixedLinks": ("mixedLink", "Applicable relationships between a class and a hyperclass"),
}
EXTRAS = {
    **{name: (["class", "hyperclass"], output, description) for name, (output, description) in EFFECTIVE_METADATA.items()},
    "app.outgoingMixed": (["class", "hyperclass"], "mixedLink", "Outgoing class–hyperclass relationships"),
    "app.incomingMixed": (["class", "hyperclass"], "mixedLink", "Incoming class–hyperclass relationships"),
    "app.sourceClass": (["mixedLink"], "class", "Source class of a mixed link"),
    "app.sourceHyperclass": (["mixedLink"], "hyperclass", "Source hyperclass of a mixed link"),
    "app.targetClass": (["mixedLink"], "class", "Target class of a mixed link"),
    "app.targetHyperclass": (["mixedLink"], "hyperclass", "Target hyperclass of a mixed link"),
    "app.mixedDefinition": (["objectLink"], "mixedLink", "Declaring mixed relationship"),
    "app.mixedRealizations": (["mixedLink"], "objectLink", "Object links realizing this mixed relationship"),
    "app.withoutOutgoingRelation": (["object"], "object", "Objects with no outgoing link for the selected relationship"),
}
FILTER_LINKS = {"COUPLE", "OCOUPLE", "PSCR", "NSCR", "OPSCR", "ONSCR",
                "OPSCC", "ONSCC", "OPSCRC", "ONSCRC"}
RECURSIVE = {"CONTN", "ECONTN", "INTERS", "HINTERS", "EINTERS", "EHINTERS"}
INVERSIONS = {"INV", "OINV", "HINV", "EINV", "EHINV"}
CLOSURE = set("ACOMP HACOMP OACOMP EACOMP EHACOMP MLCOMP HMLCOMP EMLCOMP EHMLCOMP HCONT EHCONT PCOMP SCOMP OSCOMP".split())
SPECIAL = FILTER_LINKS | RECURSIVE | INVERSIONS | {"EFF", "EFFOF", "OATTN", "VAL", "CARD", "SIGMA"}


@lru_cache(maxsize=1)
def catalog():
    path = Path(__file__).with_name("js") / "hbds_functor_catalog.json"
    if not path.is_file():
        from importlib.resources import files
        path = files("hbdservlet").joinpath("catalog_data", "hbds_functor_catalog.json")
    entries = {e["name"]: e for e in json.loads(path.read_text(encoding="utf-8"))["functors"]}
    if set(entries) != (set(RULES) - EXTRAS.keys()) | SPECIAL:
        raise RuntimeError("Workspace evaluator and HBDS catalog disagree")
    for name, (inputs, output, description) in EXTRAS.items():
        entries[name] = dict(name=name, inputTypes=inputs, outputType=output, description=description,
                             group="OpenBEXI extensions", sources=[])
    return entries


def pair(ref):
    return ref["type"], ref["id"]


def reference(item):
    kind, identity, reverse = item
    return dict(type=kind, id=identity, **({"direction": "reverse"} if reverse else {}))


def page_bounds(request):
    offset, size = request.get("offset", 0), request.get("size", 25)
    if type(offset) is not int or offset < 0 or type(size) is not int or not 1 <= size <= 200:
        invalid("Expected a positive page size up to 200 and a nonnegative offset")
    return offset, size


def sum_entries(entries, params):
    values = [e["value"] for e in entries if e["state"] == "known"]
    if len(values) != len(entries) and params.get("missingPolicy", "error") != "omit":
        invalid("SIGMA encountered an unassigned attribute", "missing_value")
    if not values and "emptyType" not in params:
        return "0"
    if values and all(type(v) in (float, int) for v in values):
        return _sum_values([{"state": "known", "value": v} for v in values])
    domains = {v.get("domain") if isinstance(v, dict) and v.get("encoding") == "hbds-value-v1" else None for v in values}
    if len(domains) > 1:
        invalid("SIGMA requires compatible numeric domains")
    domain = next(iter(domains), params.get("emptyType", "integer"))
    units = {v.get("unit") for v in values if isinstance(v, dict)}
    if len(units) > 1:
        invalid("SIGMA requires matching units")
    result = {"encoding": "hbds-value-v1", "domain": domain}
    if units and next(iter(units)) is not None:
        result["unit"] = next(iter(units))
    def total(parts):
        numbers = [Decimal(part) for part in parts]
        if not numbers:
            return "0"
        digits = max(n.adjusted() for n in numbers) - min(n.as_tuple().exponent for n in numbers) + len(str(len(numbers))) + 2
        if digits > 10000:
            invalid("Exact result exceeds the numeric digit budget", "evaluation_limit")
        with localcontext() as context:
            context.prec = max(1, digits)
            return str(sum(numbers, Decimal(0)))
    if domain in ("integer", "float"):
        result["value"] = total(v["value"] for v in values)
    elif domain == "rational":
        value = sum((Fraction(int(v["numerator"]), int(v["denominator"])) for v in values), Fraction(0))
        result.update(numerator=str(value.numerator), denominator=str(value.denominator))
    elif domain in ("complex", "gaussianComplex"):
        result.update({k: total(v[k] for v in values) for k in ("real", "imaginary")})
    elif domain in ("quaternion", "octonion"):
        result["components"] = [total(v["components"][i] for v in values) for i in range(4 if domain == "quaternion" else 8)]
    else:
        invalid("SIGMA requires a supported numeric domain", "unsupported_numeric_domain")
    return result


class SavedWorkspace:
    def __init__(self, snapshot):
        self.revision = snapshot["metadata"]["revision"]
        self.scope = snapshot["manifest"]["structureId"]
        graph = snapshot["model"]["hypergraph"]
        typed = snapshot.get("typedGraph") or {}
        self.classification = classification(snapshot["model"], typed)
        self.entities, edges = native_index(snapshot["model"], self.classification, typed)
        class_edges = set(typed_class_edges(typed))
        self.additional_inclusions = sorted({(s,t) for role,s,t in class_edges if role=="inclusion"}
            - {(m["hyperclassId"], m["classId"]) for m in graph.get("membership", [])})
        self.additional_inheritance = sorted({(s,t) for role,s,t in class_edges if role=="ordinaryInheritance"}
            - {(m["subClassId"], m["superClassId"]) for m in graph.get("inheritance", [])})
        self.forward, self.backward = defaultdict(set), defaultdict(set)
        for role, source, target in edges:
            self.add(role, source, target)
        for entity in typed.get("entities", []):
            self.entities.setdefault(pair(entity), {}).update(entity)
        for a in typed.get("associations", []):
            self.add(a["role"], pair(a["source"]), pair(a["target"]), a["target"].get("direction") == "reverse")
        self.nodes = {n["id"]: n for n in graph["class"]}
        self.attrs = {a["id"]: (n, a) for n in graph["class"] for a in n.get("attributes", [])}
        self.links = {l["id"]: l for l in graph.get("link", [])}
        self.link_types = {identity:kind for kind,identity in self.entities
                           if kind in ("classLink","mixedLink","hyperlink") and identity in self.links}
        self.objects = {o["id"]: o for o in graph.get("object", [])}
        self.edges = {e["id"]: e for e in graph.get("objectLink", [])}
        self.by_type = defaultdict(list)
        for key in self.entities:
            self.by_type[key[0]].append((*key, False))
        self._project_components()
        self._project_realizations()
        self.labels = {key: self.label(key) for key in self.entities}
        self.class_objects = defaultdict(list)
        for item in self.by_type["object"]:
            self.class_objects[self.objects[item[1]]["classId"]].append(item)
        for rows in [*self.by_type.values(), *self.class_objects.values()]:
            rows.sort(key=self.order)

    def add(self, role, source, target, reverse=False):
        self.forward[role, source].add((*target, reverse))
        self.backward[role, target].add((*source, reverse))

    def _project_components(self):
        for kind, identity, _ in self.by_type["classAttribute"]:
            if identity in self.attrs:
                continue
            cls, parent = _parts("ca:", identity)
            origin_kind = "hyperattribute" if self.attrs[parent][0].get("type") == "hyperclass" else "classAttribute"
            for _, child, _ in self.forward.get(("attributeComponent", (origin_kind, parent)), ()):
                target = ("classAttribute", virtual_id("ca:", cls, child))
                if target in self.entities:
                    self.add("attributeComponent", (kind, identity), target)
        for kind, identity, _ in self.by_type["classLink"]:
            if identity in self.links:
                continue
            parent, source, target = _parts_projection(identity)
            origin = (self.link_types[parent],parent)
            for concept_kind, concept, _ in self.backward.get(("conceptMapping", origin), ()):
                self.add("conceptMapping", (concept_kind, concept), (kind, identity))
            for _, child, reverse in self.forward.get(("linkComponent", origin), ()):
                endpoints = (target, source) if reverse else (source, target)
                component = ("classLink", virtual_id("cl:", child, *endpoints))
                if component in self.entities:
                    self.add("linkComponent", (kind, identity), component, reverse)
        for kind, oid, _ in self.by_type["objectAttribute"]:
            obj, attr = _parts("oa:", oid)
            original = self.attrs[attr][0]
            attr_type = "hyperattribute" if original.get("type") == "hyperclass" else "classAttribute"
            for _, child, _ in self.forward.get(("attributeComponent", (attr_type, attr)), ()):
                target = ("objectAttribute", virtual_id("oa:", obj, child))
                if target in self.entities:
                    self.add("attributeComponent", (kind, oid), target)

    def _project_realizations(self):
        for edge in self.edges.values():
            definition = edge["classLinkId"]
            source = self.objects[edge["sourceObjectId"]]["classId"]
            target = self.objects[edge["targetObjectId"]]["classId"]
            link = self.links[definition]
            identity = definition if (source,target)==(link["sourceClassId"],link["targetClassId"]) else virtual_id("cl:",definition,source,target)
            self.add("effectiveObjectLinkDefinition", ("objectLink",edge["id"]), ("classLink",identity))

    def link_declaration(self, kind, identity):
        definition = self.edges[identity]["classLinkId"] if kind == "objectLink" else identity
        if definition.startswith("cl:") and definition not in self.links:
            definition = _parts_projection(definition)[0]
        return self.links.get(definition, {})

    def label(self, key):
        kind, identity = key
        if kind in ("class", "hyperclass"):
            return self.nodes[identity].get("name") or identity
        if kind in ("classLink", "hyperlink", "mixedLink", "objectLink"):
            row = self.link_declaration(kind, identity)
            return row.get("name") or row.get("rendering", {}).get("labelText") or identity
        if kind in ("classAttribute", "hyperattribute", "objectAttribute"):
            attr = identity if identity in self.attrs else _parts(identity[:3], identity)[1]
            return self.attrs[attr][1]["name"]
        if kind == "object":
            obj = self.objects[identity]
            if obj.get("name"):
                return obj["name"]
            values = {self.attrs[v["attributeId"]][1]["name"]: v["value"] for v in obj.get("attributeValues", [])}
            readable = [str(values[k]) for k in ("First name", "Last name", "Make", "Model") if values.get(k)]
            identifier = next((v for k, v in values.items() if k.endswith(" ID") and v), identity)
            return " ".join(readable) or str(values.get("Name") or values.get("Tracking code") or identifier)
        return self.entities[key].get("name") or identity

    def order(self, item):
        return self.labels[item[:2]].casefold(), item

    @cached_property
    def named_items(self):
        """Resolve exact labels without merging identities that have the same name."""
        index = defaultdict(list)
        for (kind, identity), label in self.labels.items():
            index[kind, label].append((kind, identity, False))
        return index

    def verify(self, ref):
        if not isinstance(ref, dict) or not isinstance(ref.get("type"), str) or not isinstance(ref.get("id"), str):
            invalid("Select a typed element")
        key = pair(ref)
        if key not in self.entities or ref.get("structureId", self.scope) != self.scope:
            invalid(f"Unknown {key[0]} reference {key[1]}", "unknown_reference")
        direction = ref.get("direction", "forward")
        if direction not in ("forward", "reverse") or direction == "reverse" and key[0] not in LINK_TYPES:
            invalid("Invalid orientation")
        return (*key, direction == "reverse")

    def hop(self, item, role, inverse=False):
        if item[2] and role in ("linkSource", "linkTarget") and not inverse:
            role = "linkTarget" if role == "linkSource" else "linkSource"
        rows = (self.backward if inverse else self.forward).get((role, item[:2]), ())
        for kind, identity, reverse in rows:
            oriented = reverse ^ item[2] if kind in LINK_TYPES and item[0] in LINK_TYPES else reverse
            yield kind, identity, oriented

    def describe(self, item, detail=False):
        kind, identity, _ = item
        row = dict(reference(item), name=self.labels[item[:2]])
        if kind == "object":
            row["classId"] = self.objects[identity]["classId"]
            if detail:
                attrs = sorted(self.hop(item, "objectAttributeOwner", True), key=self.order)
                row["attributes"] = [self.describe(a) for a in attrs]
        elif kind in ("objectAttribute", "classAttribute", "hyperattribute"):
            obj, attr = _parts("oa:", identity) if kind == "objectAttribute" else (None, identity)
            concrete = None
            if attr not in self.attrs:
                concrete, attr = _parts("ca:", attr)
            owner, declaration = self.attrs[attr]
            row.update(declarationId=attr, ownerName=owner["name"], declaringClassId=owner["id"])
            if concrete is not None:
                class_name = self.nodes[concrete]["name"]
                row.update(classId=concrete, className=class_name, qualifiedName=f'{class_name}.{row["name"]}',
                           declaredAttribute=f'{owner["name"]}.{row["name"]}')
            for field in ("description", "unit"):
                if field in declaration:
                    row[field] = declaration[field]
            if obj:
                entity = self.entities[item[:2]]
                row.update(objectId=obj, classId=self.objects[obj]["classId"], state=entity["state"])
                if "value" in entity:
                    row["value"] = entity["value"]
        elif kind in LINK_TYPES:
            source = next(self.hop(item, "linkSource"))
            target = next(self.hop(item, "linkTarget"))
            row.update(source=reference(source), target=reference(target),
                       ownerName=f"{self.labels[source[:2]]} → {self.labels[target[:2]]}")
            if kind == "objectLink":
                row["definitionId"] = self.edges[identity]["classLinkId"]
            if kind in ("classLink", "hyperlink", "mixedLink", "objectLink"):
                declaration = self.link_declaration(kind, identity)
                if kind=="classLink" and declaration and declaration["id"]!=identity:
                    ends = [self.nodes[declaration[key]] for key in ("sourceClassId","targetClassId")]
                    row.update(declarationId=declaration["id"], declaredEndpoints=" → ".join(n.get("name") or n["id"] for n in ends))
                description = declaration.get("description")
                if description:
                    row["description"] = description
        if detail and kind != "object":
            row["data"] = self.nodes.get(identity) or self.links.get(identity) or self.entities[item[:2]]
        if detail:
            row["locations"] = self.diagram_locations([item])
        return row

    def diagram_locations(self, rows):
        """Resolve result identities to the existing diagram elements that represent them."""
        roles = {
            "relation": ("conceptMapping",), "property": ("conceptMapping",), "set": ("conceptMapping",),
            "prototype": ("prototypeEmbryon", "prototypeStructure", "prototypeComponent"),
            "structure": ("structureMember", "structureComponent"),
            "oStructure": ("kernel", "componentObject", "oStructureComponent"),
        }
        pending = list(rows)
        visited, locations = set(), set()
        while pending:
            item = pending.pop()
            kind, identity = item[:2]
            if (kind, identity) in visited:
                continue
            visited.add((kind, identity))
            if kind == "object":
                locations.add(self.objects[identity]["classId"])
            elif kind == "objectLink":
                locations.add(self.edges[identity]["classLinkId"])
            elif kind == "objectAttribute":
                locations.add(_parts("oa:", identity)[1])
            elif kind in ("class", "hyperclass"):
                locations.add(identity)
            elif kind in ("classAttribute", "hyperattribute"):
                if identity in self.attrs:
                    locations.add(identity)
                else:
                    locations.update(_parts("ca:", identity))
            elif kind in ("classLink", "mixedLink", "hyperlink"):
                locations.add(self.link_declaration(kind, identity)["id"])
                if kind == "classLink" and identity not in self.links:
                    _, source, target = _parts_projection(identity)
                    locations.update((source, target))
            else:
                for role in roles.get(kind, ("embryonOrigin",)):
                    pending.extend(self.hop(item, role))
        return sorted(locations)

    def contains(self, item, output):
        todo = list(self.hop(item, "inclusion"))
        seen = set()
        while todo:
            child = todo.pop()
            if child not in seen:
                seen.add(child)
                todo.extend(self.hop(child, "inclusion"))
        return {c for c in seen if c[0] == output}

    def validate(self, kind, steps):
        if not isinstance(steps, list) or len(steps) > 32:
            invalid("A query supports up to 32 typed steps")
        plan = []
        for number, step in enumerate(steps, 1):
            name = step.get("functor") if isinstance(step, dict) else None
            entry = catalog().get(name) if isinstance(name, str) else None
            if not entry or kind == "scalar" or not ("*" in entry["inputTypes"] or kind in entry["inputTypes"]):
                invalid(f"Step {number}: {name} cannot accept {kind}", "incompatible_step")
            params = step.get("params", {})
            if not isinstance(params, dict):
                invalid(f"Step {number}: invalid parameters")
            params = dict(params)
            try:
                self.validate_params(name, params)
            except DatabaseError as exc:
                invalid(f"Step {number} ({name}): {exc}", exc.code)
            kind = entry["outputType"]
            plan.append((name, params, kind))
        return plan

    def validate_params(self, name, p):
        allowed = set()
        if name == "app.withoutOutgoingRelation":
            allowed.add("relation")
            if self.verify(p.get("relation"))[0] not in ("relation","classLink","hyperlink","mixedLink"):
                invalid("Select a relationship")
        if name in CLOSURE:
            allowed.add("closure")
            if type(p.get("closure", False)) is not bool:
                invalid("Closure must be true or false")
        if name in FILTER_LINKS:
            if name.endswith(("SCR", "SCRC")):
                allowed.add("relation")
                ref = self.verify(p.get("relation"))
                if ref[0] not in ("relation", "classLink", "mixedLink", "hyperlink"):
                    invalid("Select a relationship definition or relation concept")
            if name.endswith(("SCC", "SCRC")) or name in ("COUPLE", "OCOUPLE"):
                allowed.add("endpoint")
                kind = "object" if name == "OCOUPLE" else "class"
                endpoint = p.get("endpoint")
                if isinstance(endpoint, dict) and "all" in endpoint:
                    if set(endpoint) != {"type", "all"} or endpoint.get("type") != kind or endpoint["all"] is not True:
                        invalid(f"Choose one {kind} or all elements of that type")
                elif self.verify(endpoint)[0] != kind:
                    invalid("Select a compatible endpoint")
        if name == "OATTN":
            allowed.update(("attribute", "equals", "range"))
            if self.verify(p.get("attribute"))[0] not in ("classAttribute", "hyperattribute"):
                invalid("Select an attribute declaration")
            if "range" in p:
                bounds = p["range"]
                if "equals" in p or not isinstance(bounds, dict) or not bounds or set(bounds) - {"min", "max"}:
                    invalid("Choose equality or an inclusive range")
                domains = {_ordered_domain(v) for v in bounds.values()}
                if None in domains or len(domains) != 1 or ("min" in bounds and "max" in bounds and bounds["min"] > bounds["max"]):
                    invalid("Range bounds must be ordered numbers or strings of the same type")
        if name in ("VAL", "SIGMA"):
            allowed.add("missingPolicy")
            if p.get("missingPolicy", "error") not in (("include","omit","error") if name == "VAL" else ("omit","error")):
                invalid("Invalid missing value policy")
        if name == "SIGMA":
            allowed.add("emptyType")
            if p.get("emptyType", "integer") not in ("integer","float","rational","complex","gaussianComplex","quaternion","octonion"):
                invalid("Invalid empty sum domain")
        if set(p) - allowed:
            invalid("Unexpected parameter for " + name)

    def filtered_links(self, item, name, p):
        outgoing = name in ("COUPLE", "OCOUPLE") or "PSC" in name
        relation = p.get("relation")
        permitted = None
        if relation:
            ref = self.verify(relation)
            permitted = {v[:2] for v in self.hop(ref, "conceptMapping")} if ref[0] == "relation" else {ref[:2]}
        output = catalog()[name]["outputType"]
        for link in self.hop(item, "linkSource" if outgoing else "linkTarget", True):
            if link[0] != output:
                continue
            if permitted is not None:
                if link[0]=="objectLink":
                    definitions={v[:2] for role in ("objectLinkDefinition","effectiveObjectLinkDefinition") for v in self.hop(link,role)}
                else:
                    original=self.link_declaration(*link[:2])["id"]
                    definitions={link[:2],(self.link_types[original],original)}
                if permitted.isdisjoint(definitions):
                    continue
            if "endpoint" in p and not p["endpoint"].get("all"):
                other = next(self.hop(link, "linkTarget" if outgoing else "linkSource"))
                if other[0] == "object" and name != "OCOUPLE":
                    other = next(self.hop(other, "objectClass"))
                if other[:2] != pair(p["endpoint"]):
                    continue
            yield link

    def navigate(self, item, name, p, output):
        if name in EFFECTIVE_METADATA:
            attributes = output in ("classAttribute", "hyperattribute")
            declarations = self.attrs if attributes else self.links
            roles = ("attributeOwner",) if attributes else ("linkSource", "linkTarget")
            rows = set()
            for owner in self.classification[item[1]]:
                kind = "hyperclass" if self.nodes[owner].get("type") == "hyperclass" else "class"
                for role in roles:
                    rows.update(row for row in self.hop((kind, owner, False), role, True)
                                if row[0] == output and row[1] in declarations)
            return rows
        if name == "app.withoutOutgoingRelation":
            return [] if next(self.filtered_links(item, "OPSCR", p), None) else [item]
        if name in RULES:
            role, inverse = RULES[name]
            if role in ("linkComponent","attributeComponent") and not inverse:
                if self.entities[item[:2]].get("kind") != ("group" if role == "attributeComponent" else "multilink"):
                    invalid(f"{name} requires a grouped attribute or multilink")
            rows = {v for v in self.hop(item, role, inverse) if v[0] == output}
            if name in ("APROP", "LREL"):
                parent_kind, correspondence = (("hyperattribute", "attributeCorrespondence") if name == "APROP"
                                               else ("hyperlink", "linkCorrespondence"))
                for parent in self.hop(item, "conceptMapping"):
                    if parent[0] == parent_kind:
                        rows.update(self.hop(parent, correspondence))
            if name == "VATT":
                for effective in self.hop(item, "ordinaryAttributeOrigin"):
                    rows.update(self.hop(effective, "attributeDefinition", True))
            if p.get("closure"):
                pending = list(rows)
                while pending:
                    child = pending.pop()
                    for other in self.hop(child, role):
                        if other[0] == output and other not in rows:
                            rows.add(other)
                            pending.append(other)
            return rows
        if name in INVERSIONS:
            return [(*item[:2], not item[2])]
        if name in FILTER_LINKS:
            return self.filtered_links(item, name, p)
        if name in RECURSIVE:
            base = "classEmbryon" if name.startswith("E") else "class"
            members = self.contains(item, base)
            if name.endswith("CONTN"):
                return members
            related = [(other, self.contains(other, base)) for other in self.by_type[item[0]] if other != item]
            if output == item[0]:
                return [other for other, group in related if members & group]
            return {member for _, group in related for member in members & group}
        if name in ("EFF", "EFFOF"):
            return [v for v in self.hop(item, "effectiveObjectLinkDefinition", name == "EFF") if v[0] == output]
        if name == "OATTN":
            selected = pair(p["attribute"])
            result = []
            for attr in self.hop(item, "objectAttributeOwner", True):
                definition = next(self.hop(attr, "attributeDefinition"))
                originals = {v[:2] for role in ("attributeCorrespondence","ordinaryAttributeOrigin") for v in self.hop(definition, role, True)}
                if selected != definition[:2] and selected not in originals:
                    continue
                entity = self.entities[attr[:2]]
                if "equals" in p and (entity["state"] == "missing" or not _typed_equal(entity["value"], p["equals"])):
                    continue
                if "range" in p and not _in_range(entity.get("value"), p["range"]):
                    continue
                result.append(attr)
            return result
        raise RuntimeError("Unmapped functor " + name)

    def selection(self, prefix):
        if not isinstance(prefix, dict) or not isinstance(prefix.get("type"), str) or prefix["type"] not in ENTITY_TYPES:
            invalid("Choose a starting element type")
        kind = prefix["type"]
        if prefix.get("all") is True and "items" not in prefix:
            return kind, self.restrict_kind(kind, self.by_type.get(kind, []), prefix.get("kind"))
        items = prefix.get("items")
        if not isinstance(items, list) or len(items) > 100000 or "all" in prefix:
            invalid("Choose a typed selection or all elements")
        rows = {self.verify(ref) for ref in items}
        if any(v[0] != kind for v in rows):
            invalid("Selections must contain one element type")
        return kind, sorted(rows)

    def restrict_kind(self, element_type, rows, kind):
        if kind is None:
            return rows
        if not (kind == "group" and element_type in ATTRIBUTE_TYPES or
                kind == "multilink" and element_type in ("classLink", "hyperlink", "linkEmbryon", "hyperlinkEmbryon")):
            invalid("Incompatible composition kind for " + element_type)
        return [row for row in rows if self.entities[row[:2]].get("kind") == kind]

    def apply_step(self, items, name, params, output):
        if name == "CARD":
            return len(items)
        if name == "SIGMA":
            return sum_entries(items, params)
        if name == "VAL":
            values = []
            for item in items:
                entity = self.entities[item[:2]]
                if entity["state"] == "missing":
                    if params.get("missingPolicy") == "omit":
                        continue
                    if params.get("missingPolicy") == "error":
                        invalid("Unassigned attribute", "missing_value")
                value = dict(source=reference(item), state=entity["state"])
                if "value" in entity:
                    value["value"] = entity["value"]
                values.append(value)
            return values
        result = set()
        for item in items:
            result.update(self.navigate(item, name, params, output))
            if len(result) > 100000:
                invalid(f"{name} exceeds the complete result budget", "evaluation_limit")
        return sorted(result)

    def evaluate(self, request):
        kind, items = self.selection(request.get("input"))
        plan = self.validate(kind, request.get("steps", []))
        stage = request.get("stage", len(plan))
        if type(stage) is not int or not 0 <= stage <= len(plan):
            invalid("Unknown query step")
        trace = [dict(type=kind, count=len(items))]
        displayed = (kind, items)
        for number, (name, params, output) in enumerate(plan, 1):
            items = self.apply_step(items, name, params, output)
            kind = output
            trace.append(dict(type=kind, count=1 if kind == "scalar" else len(items), **({"value":items} if kind == "scalar" else {})))
            if number == stage:
                displayed = kind, items
        return (*displayed, trace)

    def page(self, rows, request, kind):
        offset, size = page_bounds(request)
        search = request.get("search", "")
        if not isinstance(search, str): invalid("Search text required")
        total = len(rows)
        within = request.get("withinSearch", "")
        if not isinstance(within, str): invalid("Search text required")
        needles = [term.casefold() for term in (within, search) if term]
        if needles:
            def matches(item):
                if kind == "values":
                    text = json.dumps(item, ensure_ascii=False)
                elif kind in ("classAttribute", "classLink"):
                    row = self.describe(item)
                    text = " ".join(row.get(k, "") for k in ("id","name","qualifiedName","declaredAttribute","ownerName","declaredEndpoints"))
                else:
                    text = self.labels[item[:2]] + " " + item[1]
                text = text.casefold()
                return all(needle in text for needle in needles)
            rows = [r for r in rows if matches(r)]
        page = rows[offset:offset+size]
        result = dict(total=len(rows), unfilteredTotal=total, offset=offset,
                      items=page if kind == "values" else [self.describe(r) for r in page])
        if request.get("includeLocations") is True:
            sources = (self.verify(v["source"]) for v in rows) if kind == "values" else rows
            result["locations"] = self.diagram_locations(sources)
        if needles and kind == "object" and request.get("includeClassCounts") is True:
            result["matchingClassCounts"] = dict(Counter(self.objects[r[1]]["classId"] for r in rows))
        return result

    def connections(self, request):
        obj = self.verify({"type":"object", "id":request.get("objectId")})
        peer_id = request.get("peerId")
        if peer_id is not None:
            self.verify({"type":"object", "id":peer_id})
        groups = defaultdict(int)
        neighbors, incoming, outgoing = set(), set(), set()
        links = {}
        for direction, role, bucket in (("out","linkSource",outgoing),("in","linkTarget",incoming)):
            for link in self.hop(obj, role, True):
                if link[0] != "objectLink": continue
                peer = next(self.hop(link, "linkTarget" if direction == "out" else "linkSource"))
                if peer_id is not None and peer[1] != peer_id: continue
                definition = self.edges[link[1]]["classLinkId"]
                groups[direction, definition] += 1
                bucket.add(link); neighbors.add(peer)
                if request.get("direction") in (None, "", direction) and request.get("definitionId") in (None,"",definition):
                    links[link] = peer
        rows = sorted(links, key=lambda v:(self.labels[links[v][:2]].casefold(), v))
        offset, size = page_bounds(request)
        items = [dict(self.describe(v), peer=self.describe(links[v])) for v in rows[offset:offset+size]]
        return dict(total=len(rows), incoming=len(incoming), outgoing=len(outgoing), distinctNeighbors=len(neighbors),
                    links=len(incoming | outgoing), items=items, groups=[dict(direction=d,definitionId=i,count=n)
                    for (d,i),n in sorted(groups.items())])

    def examples(self):
        """Bind worked questions to unique declarations on the actual snapshot."""
        examples = []
        def find(kind, name):
            matches = [row for row in self.by_type[kind] if self.labels[row[:2]] == name]
            return self.describe(matches[0]) if len(matches) == 1 else None
        def call(name, **params):
            return dict(functor=name, params=params)
        def add(label, start, *steps):
            examples.append(dict(label=label, query=dict(input=dict(type=start["type"], items=[start]), steps=list(steps))))
        human, car, drive = find("class","Human"), find("class","Car"), find("classLink","drive")
        if human and car and drive:
            add("Humans who drive", car, call("OBJ"), call("ONSCRC", relation=drive, endpoint=human), call("OINI"))
            add("Humans with no recorded drive link", human, call("OBJ"), call("app.withoutOutgoingRelation", relation=drive))
            add("Distinct cars driven", human, call("OBJ"), call("OPSCR", relation=drive), call("OFIN"), call("CARD"))
            age = find("classAttribute", "Age")
            if age:
                add("Children and their recorded driving links", human, call("OBJ"), call("OATTN", attribute=age, range={"max":17}),
                    call("OATTOF"), call("OPSCR", relation=drive))
            focus, member = find("object", "Ford Focus"), find("classLink", "has member")
            if focus and member:
                add("Household of the Ford Focus drivers", focus, call("ONSCR", relation=drive), call("OINI"),
                    call("ONSCR", relation=member), call("OINI"))
        mail, package = find("hyperclass","Mail"), find("class","Package")
        received, receives = find("hyperattribute","Received date"), find("mixedLink","receives")
        if mail:
            add("Count objects in Mail", mail, call("CONT"), call("OBJ"), call("CARD"))
        if package and received and receives:
            add("January 2026 package recipients", package, call("OBJ"), call("OATTN", attribute=received,
                range={"min":"2026-01-01","max":"2026-01-31"}), call("OATTOF"), call("OPSCR",relation=receives), call("OFIN"))
        assignment, letter = find("class", "Carrier Assignment"), find("class", "Letter")
        holder = find("classLink", "held by")
        if assignment and letter and holder:
            add("People who dispatched letters", assignment, call("COUPLE", endpoint=letter), call("EFF"),
                call("OINI"), call("OPSCR", relation=holder), call("OFIN"))
        dates = find("hyperattribute", "Transit dates")
        if dates:
            add("Components of the inherited transit dates", dates, call("IATT"), call("ACOMP"))
        dispatch = find("prototype", "Postal dispatch template")
        if dispatch:
            add("Mail items at the kernel of a dispatch", dispatch, call("STRUCT"), call("OSTRUCT"), call("OSKER"))
        city, river, dam = (find("class",n) for n in ("VILLE","RIVIERE","BARRAGE"))
        crosses, feeds, capacity = find("classLink","traverse"),find("classLink","alimente"),find("classAttribute","VMax")
        if all((city,river,dam,crosses,feeds,capacity)) and self.class_objects[city["id"]]:
            start = self.describe(self.class_objects[city["id"]][0])
            add("Dam capacity upstream of "+start["name"], start, call("ONSCRC",relation=crosses,endpoint=river),
                call("OINI"), call("ONSCRC",relation=feeds,endpoint=dam), call("OINI"), call("OATTN",attribute=capacity),
                call("VAL"), call("SIGMA"))
        return examples

    def respond(self, request):
        action = request["workspace"]
        if action == "info":
            return dict(types={k:len(self.by_type.get(k,())) for k in sorted(ENTITY_TYPES)},
                        classes=[dict(self.describe(row), count=len(self.class_objects[row[1]])) for row in self.by_type["class"]],
                        containers=[self.describe(r) for r in self.by_type["hyperclass"]],
                        structureLinks=[self.describe(r) for kind in ("classLink","hyperlink","mixedLink")
                                        for r in self.by_type[kind] if r[1] in self.links],
                        additionalInclusions=self.additional_inclusions, additionalInheritance=self.additional_inheritance,
                        examples=self.examples(), functors=list(catalog()),
                        extensions=[catalog()[n] for n in EXTRAS], closure=sorted(CLOSURE))
        if action == "detail":
            return self.describe(self.verify(request.get("ref")), True)
        if action == "connections":
            return self.connections(request)
        if action == "browse":
            kind = request.get("type")
            if not isinstance(kind,str) or kind not in ENTITY_TYPES: invalid("Unknown element type")
            class_id = request.get("classId")
            if class_id is not None:
                self.verify({"type":"class","id":class_id})
                if kind != "object": invalid("Class paging expects objects")
            rows = self.class_objects.get(class_id, ()) if class_id else self.by_type.get(kind, ())
            owner = request.get("declarationsFor")
            if owner is not None:
                self.verify({"type":"class","id":owner})
                if kind not in ("classAttribute", "hyperattribute"):
                    invalid("Class declarations require an attribute type")
                owners = self.classification[owner]
                rows = [r for r in rows if r[1] in self.attrs and self.attrs[r[1]][0]["id"] in owners]
            return self.page(self.restrict_kind(kind, rows, request.get("kind")), request, kind)
        if action == "execute":
            kind, items, trace = self.evaluate(request)
            if kind == "scalar": return dict(type=kind, value=items, trace=trace)
            class_id = request.get("classId")
            if class_id is not None:
                self.verify({"type":"class","id":class_id})
                if kind != "object": invalid("Class result filtering requires an object-producing step")
                items = [v for v in items if self.objects[v[1]]["classId"] == class_id]
            result = dict(type=kind, trace=trace, **self.page(items, request, kind))
            if kind == "object" and request.get("includeClassCounts") is True:
                result["classCounts"] = dict(Counter(self.objects[v[1]]["classId"] for v in items))
            return result
        invalid("Unknown workspace action")


def _parts_projection(identity):
    import base64
    return json.loads(base64.urlsafe_b64decode(identity[3:] + "=" * (-len(identity[3:]) % 4)))


_CACHE = OrderedDict()
_LOCK = RLock()


def workspace_query(store, name, request):
    revision = store.metadata(name)["revision"]
    if request.get("expectedRevision") not in (None, revision):
        raise DatabaseError("revision_conflict", "Saved data changed. Refresh the workspace.", 409)
    key = str(store.root), name, revision
    with _LOCK:
        workspace = _CACHE.get(key)
        if workspace is None:
            workspace = SavedWorkspace(store.load_snapshot(name))
            if workspace.revision != revision:
                raise DatabaseError("revision_conflict", "Saved data changed during loading. Refresh.", 409)
            _CACHE[key] = workspace
            if len(_CACHE) > 3: _CACHE.popitem(last=False)
        _CACHE.move_to_end(key)
    return dict(revision=revision, **workspace.respond(request))
