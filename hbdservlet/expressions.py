"""Bind HBDS designations and functors to a selected saved workspace."""

import math
from difflib import get_close_matches

from hbds_database import primitive_types, value_primitive
from hbds_typed_graph import ENTITY_TYPES, TAD_ASSOCIATIONS
from hbds_workspace import CLOSURE, catalog, reference

from .generated.HBDSQueryParser import HBDSQueryParser as P
from .generated.HBDSQueryVisitor import HBDSQueryVisitor
from .language import Plan, fail, fixed, key, located, unquote

KINDS = {kind.casefold(): kind for kind in ENTITY_TYPES}
INSTANCE_KINDS = {"object", "objectAttribute", "objectLink", "oStructure"}
ASSOCIATIONS = {}
for source, target, forward, inverse in TAD_ASSOCIATIONS:
    ASSOCIATIONS[forward] = (source, target, False)
    ASSOCIATIONS[inverse] = (target, source, True)
ATTRIBUTE_KINDS = ("classAttribute", "hyperattribute")
RELATION_KINDS = ("relation", "classLink", "mixedLink", "hyperlink")
OPERANDS = {
    "COUPLE": ("endpoint",),
    "OCOUPLE": ("endpoint",),
    "PSCR": ("relation",),
    "NSCR": ("relation",),
    "OPSCR": ("relation",),
    "ONSCR": ("relation",),
    "OPSCC": ("endpoint",),
    "ONSCC": ("endpoint",),
    "OPSCRC": ("relation", "endpoint"),
    "ONSCRC": ("relation", "endpoint"),
    "OATTN": ("attribute",),
    "app.withoutOutgoingRelation": ("relation",),
}


def capabilities(snapshot):
    chapter = "tad-associations-v1" in (snapshot.get("typedGraph") or {}).get("requiredFeatures", [])
    offered = snapshot.get("capabilities", {})
    if not isinstance(offered, dict) or set(offered) - {"instanceData", "functors"}:
        raise ValueError("Invalid provider capabilities")
    graph = snapshot["model"]["hypergraph"]
    has_instances = "object" in graph and "objectLink" in graph
    instances = offered.get("instanceData", has_instances)
    if type(instances) is not bool:
        raise ValueError("instanceData must be boolean")
    if instances and not has_instances:
        raise ValueError("instanceData requires both object and objectLink collections")
    signatures = {name: (entry["inputTypes"], entry["outputType"]) for name, entry in catalog().items()}
    if chapter:
        signatures.update({name: ([source], target) for name, (source, target, _) in ASSOCIATIONS.items()})
    available = {
        name
        for name, (inputs, output) in signatures.items()
        if instances or (output not in INSTANCE_KINDS and not set(inputs) <= INSTANCE_KINDS)
    }
    if "functors" in offered:
        names = offered["functors"]
        if not isinstance(names, list) or any(not isinstance(n, str) or n not in signatures for n in names):
            raise ValueError("Provider lists an unknown functor")
        available.intersection_update(names)
    return {"chapter107": chapter, "instanceData": instances, "functors": sorted(available)}


class Compiler(HBDSQueryVisitor):
    def __init__(self, workspace, params, supported):
        self.ws = workspace
        self.params = params
        self.available = set(supported["functors"])
        self.chapter107 = supported["chapter107"]
        self.instances = supported["instanceData"]
        self.bindings = {}
        self.operations = {name.casefold(): name for name in (*catalog(), *ASSOCIATIONS)}
        self.names = workspace.named_items

    def kind(self, ctx):
        name = KINDS.get(ctx.getText().casefold())
        if not name:
            fail(ctx, "Unknown TAD kind " + ctx.getText())
        self.require_kind(ctx, name)
        return name

    def require_kind(self, ctx, kind):
        if not self.instances and kind in INSTANCE_KINDS:
            fail(ctx, "Instance data is unavailable in this revision", "unsupported_capability")

    def variable(self, ctx):
        name = ctx.VAR().getText().casefold()
        if name not in self.bindings:
            fail(ctx, "Unknown or forward binding " + name, "unknown_binding")
        binding = self.bindings[name]
        return Plan(binding.kind, lambda row: row[name], binding.owners, endpoints=binding.endpoints)

    def atom(self, ctx):
        if ctx.COLON():
            name = ctx.word().getText().casefold()
            if name not in self.params:
                fail(ctx, "Missing query parameter :" + name, "missing_parameter")
            return self.params[name]
        if ctx.UINT() or ctx.NUMBER():
            s = ctx.getText()
            try:
                value = float(s) if "." in s or "e" in s.lower() else int(s)
            except ValueError:
                fail(ctx, "Numeric literal exceeds the parser limit", "evaluation_limit")
            if isinstance(value, float) and not math.isfinite(value):
                fail(ctx, "Numeric literal exceeds its finite range")
            return value
        return True if ctx.TRUE() else False if ctx.FALSE() else None

    def literal(self, ctx):
        return unquote(ctx.TEXT().symbol) if ctx.TEXT() else self.atom(ctx.atom())

    def visitReference(self, ctx):
        kind, value = self.kind(ctx.kind), unquote(ctx.key)
        if ctx.REF():
            rows = [located(ctx, self.ws.verify)({"type": kind, "id": value})]
        else:
            rows = sorted(self.names.get((kind, value), ()))
        return self.selection(kind, rows)

    def selection(self, kind, rows):
        owners = None
        if kind == "class":
            owners = frozenset(r[1] for r in rows)
        elif kind == "object" and rows:
            owners = frozenset(self.ws.objects[r[1]]["classId"] for r in rows)
        return fixed(kind, rows, owners)

    def unknown(self, token, kind, label, choices, scope=None):
        message = f'Unknown {kind} "{label}" in {scope or self.ws.scope}.'
        labels = sorted(set(choices))
        matches = get_close_matches(label, labels, n=3, cutoff=0.55)
        if matches:
            message += " Did you mean " + " or ".join(f'"{v}"' for v in matches) + "?"
        elif labels:
            message += " Available " + kind + " names include " + ", ".join(labels[:6]) + "."
        fail(token, message, "unknown_reference")

    def named_owner(self, token, kind):
        label = unquote(token)
        rows = sorted(self.names.get((kind, label), ()))
        if not rows:
            other = "hyperclass" if kind == "class" else "class"
            if (other, label) in self.names:
                prefix = "HYPER " if other == "hyperclass" else ""
                fail(token, f'"{label}" is a {other} in {self.ws.scope}. Use {prefix}"{label}".', "unknown_reference")
            self.unknown(token, kind, label, (n for k, n in self.names if k == kind))
        return rows

    def owner_names(self, owners):
        return ", ".join(sorted(self.ws.nodes[c]["name"] for c in owners)) if owners else self.ws.scope

    def attribute_declarations(self, token, name, owners):
        found = self.declarations(name, owners)
        if not found:
            declared = sorted({owner["name"] for owner, attr in self.ws.attrs.values() if attr["name"] == name})
            if owners and declared:
                fail(token, f'Attribute "{name}" is declared on {", ".join(declared)}. '
                     f'{self.owner_names(owners)} does not declare or inherit it.', "inapplicable_attribute")
            names = (a["name"] for owner, a in self.ws.attrs.values()
                     if not owners or any(owner["id"] in self.ws.classification[c] for c in owners))
            self.unknown(token, "attribute", name, names, self.owner_names(owners))
        return found

    def check_attribute_owner(self, token, aid, owners):
        owner, attr = self.ws.attrs[aid]
        if owners and not any(owner["id"] in self.ws.classification[c] for c in owners):
            fail(token, f'Attribute "{attr["name"]}" belongs to {owner["name"]}. '
                 f'{self.owner_names(owners)} does not declare or inherit it.', "inapplicable_attribute")

    def endpoint(self, ctx):
        label = unquote(ctx.name)
        if isinstance(ctx, P.HyperclassEndpointContext):
            kind = "hyperclass"
        elif ctx.owner is None:
            kind = "class"
        else:
            self.require_kind(ctx, "object")
            owners = {r[1] for r in self.named_owner(ctx.owner, "class")}
            rows = [
                r for r in self.names.get(("object", label), ()) if self.ws.objects[r[1]]["classId"] in owners
            ]
            return fixed("object", sorted(rows), owners)
        return self.selection(kind, self.named_owner(ctx.name, kind))

    def visitDesignation(self, ctx):
        start = self.endpoint(ctx.origin)
        left = start.read({})
        if ctx.attribute:
            role, kind = {
                "class": ("attributeOwner", "classAttribute"),
                "hyperclass": ("attributeOwner", "hyperattribute"),
                "object": ("objectAttributeOwner", "objectAttribute"),
            }[start.kind]
            name = unquote(ctx.attribute)
            rows = {
                attr
                for obj in left
                for attr in self.ws.hop(obj, role, True)
                if attr[0] == kind and self.ws.labels[attr[:2]] == name
            }
            if not rows:
                owners = start.owners if start.kind == "object" else {r[1] for r in left}
                self.attribute_declarations(ctx.attribute, name, owners)
            return fixed(kind, sorted(rows))
        if not ctx.relation:
            return start
        end = self.endpoint(ctx.destination)
        if (start.kind == "object") != (end.kind == "object"):
            fail(ctx, "A directed link needs two object endpoints or two metadata endpoints")
        kind = (
            "mixedLink"
            if start.kind != end.kind
            else {"class": "classLink", "hyperclass": "hyperlink", "object": "objectLink"}[start.kind]
        )
        right = set(end.read({}))
        name = unquote(ctx.relation)
        rows = {
            link
            for origin in left
            for link in self.ws.hop(origin, "linkSource", True)
            if link[0] == kind
            and self.ws.labels[link[:2]] == name
            and any(dest in right for dest in self.ws.hop(link, "linkTarget"))
        }
        if not rows:
            # A legal declaration can have no realized link between these two objects.
            origins = start.owners if start.kind == "object" else {r[1] for r in left}
            ends = end.owners if end.kind == "object" else {r[1] for r in right}
            if not any(link["name"] == name and any(link["sourceClassId"] in self.ws.classification[c] for c in origins)
                       and any(link["targetClassId"] in self.ws.classification[c] for c in ends)
                       for link in self.ws.links.values()):
                fail(ctx.relation, f'{self.ws.scope} has no directed relationship "{name}" from '
                     f'{self.owner_names(origins)} to {self.owner_names(ends)}. Check the endpoints and direction.',
                     "inapplicable_relationship")
        return fixed(kind, sorted(rows))

    def visitTarget(self, ctx):
        return self.variable(ctx) if ctx.VAR() else self.visit(ctx.getChild(0))

    def visitNamedSelection(self, ctx):
        return self.visit(ctx.designation())

    def visitReferenceSelection(self, ctx):
        return self.visit(ctx.reference())

    def visitAllSelection(self, ctx):
        kind = self.kind(ctx.kind)
        if kind == "object":
            return fixed(kind, list(self.ws.by_type[kind]), frozenset(r[1] for r in self.ws.by_type["class"]))
        return self.selection(kind, list(self.ws.by_type.get(kind, ())))

    def visitEmptySelection(self, ctx):
        return fixed(self.kind(ctx.kind), [])

    def visitBoundSelection(self, ctx):
        return self.variable(ctx)

    def visitGroupedSelection(self, ctx):
        return self.visit(ctx.expression())

    def set_plan(self, ctx, terms):
        plans = [self.visit(term) for term in terms]
        if len(plans) == 1:
            return plans[0]
        kind = plans[0].kind
        if kind == "scalar" or any(p.kind != kind for p in plans):
            fail(ctx, "Set operations require compatible selections or value lists")
        operators = [ctx.getChild(i).getText().upper() for i in range(1, ctx.getChildCount(), 2)]

        def read(row):
            result = {key(v): v for v in plans[0].read(row)}
            for op, plan in zip(operators, plans[1:]):
                rhs = {key(v): v for v in plan.read(row)}
                if op == "UNION":
                    result.update(rhs)
                elif op == "EXCEPT":
                    result = {k: v for k, v in result.items() if k not in rhs}
                else:
                    result = {k: v for k, v in result.items() if k in rhs}
            return [result[k] for k in sorted(result)]

        owners = (
            None if any(p.owners is None for p in plans) else frozenset().union(*(p.owners for p in plans))
        )
        endpoints = None if any(p.endpoints is None for p in plans) else frozenset().union(*(p.endpoints for p in plans))
        return Plan(kind, read, owners, all(p.constant for p in plans), endpoints)

    def visitExpression(self, ctx):
        return self.set_plan(ctx, ctx.intersection())

    def visitIntersection(self, ctx):
        return self.set_plan(ctx, ctx.chain())

    def declarations(self, name, owners=None):
        return [
            (("hyperattribute" if node.get("type") == "hyperclass" else "classAttribute"), aid, False)
            for aid, (node, attr) in self.ws.attrs.items()
            if attr["name"] == name
            and (not owners or any(node["id"] in self.ws.classification[c] for c in owners))
        ]

    def exactly(self, ctx, rows, label):
        if len(rows) != 1:
            fail(
                ctx,
                f"{label} requires one identity, found {len(rows)}",
                "ambiguous_reference" if rows else "unknown_reference",
            )
        return rows[0]

    def operand(self, ctx, field, name, owners):
        kinds = (
            ATTRIBUTE_KINDS
            if field == "attribute"
            else RELATION_KINDS
            if field == "relation"
            else ("object",)
            if name == "OCOUPLE"
            else ("class",)
        )
        if isinstance(ctx, P.WildcardArgumentContext):
            if field != "endpoint":
                fail(ctx, "Wildcard requires an endpoint operand")
            return fixed("argument", {"type": kinds[0], "all": True})
        if not isinstance(ctx, P.SelectionArgumentContext):
            fail(ctx, f"{name} requires a typed {field} operand")
        expr = ctx.expression()
        first, last = expr.start, expr.stop
        if first is last and first.type == P.TEXT:
            label = unquote(first)
            if field == "attribute":
                rows = self.attribute_declarations(first, label, owners)
            else:
                rows = [
                    r
                    for kind in kinds
                    for r in self.names.get((kind, label), ())
                    if field != "relation" or kind == "relation" or r[1] in self.ws.links
                ]
                if field == "relation":
                    concepts = [r for r in rows if r[0] == "relation"]
                    if len(concepts) == 1:
                        mapped = set(self.ws.hop(concepts[0], "conceptMapping"))
                        if all(r in mapped for r in rows if r[0] != "relation"):
                            rows = concepts
                if not rows:
                    self.unknown(first, field, label, (n for k, n in self.names if k in kinds))
            return fixed("argument", reference(self.exactly(ctx, rows, label)))
        plan = self.visit(expr)
        if plan.kind not in kinds:
            fail(ctx, f"{field} expects {' or '.join(kinds)}, got {plan.kind}")

        def resolve(row):
            return reference(self.exactly(ctx, plan.read(row), field))

        return fixed("argument", resolve({})) if plan.constant else Plan("argument", resolve)

    def data(self, ctx):
        if ctx.literal():
            return fixed("argument", self.literal(ctx.literal()))
        if ctx.collectionValue():
            collection = ctx.collectionValue()
            if isinstance(collection, P.ArrayValueContext):
                parts = [self.data(v) for v in collection.dataValue()]
                return Plan(
                    "argument",
                    lambda row: [v.read(row) for v in parts],
                    constant=all(p.constant for p in parts),
                )
            parts = {}
            for entry in collection.entry():
                name = field_name(entry.fieldName())
                if name in parts:
                    fail(entry, "Duplicate key " + name)
                parts[name] = self.data(entry.dataValue())
            return Plan(
                "argument",
                lambda row: {k: v.read(row) for k, v in parts.items()},
                constant=all(p.constant for p in parts.values()),
            )
        plan = self.variable(ctx) if ctx.VAR() else self.visit(ctx.reference())

        def read(row):
            value = plan.read(row)
            if plan.kind == "scalar":
                return value
            return reference(self.exactly(ctx, value, "Argument"))

        return Plan("argument", read, constant=plan.constant)

    def step(self, ctx, prefix):
        spelling = ctx.operation().getText()
        name = self.operations.get(spelling.casefold())
        if not name:
            fail(ctx, "Unknown functor " + spelling, "unknown_functor")
        if name not in self.available:
            reason = " This structure does not declare chapter 10.7 associations." if name in ASSOCIATIONS and not self.chapter107 else ""
            fail(ctx, f"{name} is unavailable on the saved revision of {self.ws.scope}." + reason, "unsupported_capability")
        if name in ASSOCIATIONS:
            source, output, inverse = ASSOCIATIONS[name]
            if ctx.argument() or source != prefix.kind:
                fail(ctx, f"{name} expects {source} with no additional operands")

            def follow(items, row):
                return sorted(
                    {
                        target
                        for item in items
                        for target in self.ws.hop(item, "tadAssociation", inverse)
                        if target[0] == output
                    }
                )

            return output, follow, None
        signature = catalog()[name]
        if prefix.kind == "scalar" or not (
            "*" in signature["inputTypes"] or prefix.kind in signature["inputTypes"]
        ):
            fail(ctx, f"{name} expects {' or '.join(signature['inputTypes'])}, got {prefix.kind}")
        fields = OPERANDS.get(name, ())
        positional = [a for a in ctx.argument() if not isinstance(a, P.NamedArgumentContext)]
        if len(positional) != len(fields):
            fail(ctx, f"{name} expects {len(fields)} positional operand(s)")
        parts = {f: self.operand(a, f, name, prefix.owners) for f, a in zip(fields, positional)}
        options = {}
        if name in CLOSURE:
            options["closure"] = "closure"
        if name in ("VAL", "SIGMA"):
            options["missingpolicy"] = "missingPolicy"
        if name == "SIGMA":
            options["emptytype"] = "emptyType"
        if name == "OATTN":
            options.update(min="min", max="max", equals="equals", range="range")
        for arg in ctx.argument():
            if isinstance(arg, P.NamedArgumentContext):
                opt = options.get(arg.word().getText().casefold())
                if not opt or opt in parts:
                    fail(arg, f"Unknown or duplicate argument {arg.word().getText()}")
                parts[opt] = self.data(arg.dataValue())
        if (
            "equals" in parts
            and parts.keys() & {"min", "max", "range"}
            or "range" in parts
            and parts.keys() & {"min", "max"}
        ):
            fail(ctx, "Choose equality or a single inclusive range")

        endpoints = None

        def arguments(row):
            nonlocal endpoints
            params = {k: v.read(row) for k, v in parts.items()}
            bounds = {k: params.pop(k) for k in ("min", "max") if k in params}
            if bounds:
                if "range" in params:
                    fail(ctx, "Duplicate range")
                params["range"] = bounds
            self.ws.validate_params(name, params)
            if "relation" in params and prefix.owners and name in ("OPSCR", "ONSCR", "OPSCRC", "ONSCRC", "PSCR", "NSCR"):
                endpoints = self.relation_endpoints(ctx, name, params, prefix.owners)
            if name == "OATTN":
                desc = self.ws.describe(self.ws.verify(params["attribute"]))
                self.check_attribute_owner(ctx, desc["declarationId"], prefix.owners)
                raw_type = self.ws.attrs[desc["declarationId"]][1].get("type", "")
                for value in [params["equals"]] if "equals" in params else params.get("range", {}).values():
                    check_declared(ctx, raw_type, value)
            return params

        static = located(ctx, arguments)({}) if all(p.constant for p in parts.values()) else None
        output = signature["outputType"]

        def apply(items, row):
            return self.ws.apply_step(items, name, static if static is not None else arguments(row), output)

        return output, located(ctx, apply), endpoints

    def relation_endpoints(self, ctx, name, params, owners):
        incoming = "NSC" in name
        direction = "incoming" if incoming else "outgoing"
        meta = "NSCR" if incoming else "PSCR"
        relation = {"relation": params["relation"]}
        pairs = set()
        for owner in owners:
            for link in self.ws.filtered_links(("class", owner, False), meta, relation):
                endpoint = params.get("endpoint", {})
                for other in self.ws.hop(link, "linkSource" if incoming else "linkTarget"):
                    if not endpoint or endpoint.get("all") or other[1] == endpoint["id"]:
                        pairs.add((other[1], owner) if incoming else (owner, other[1]))
        if pairs:
            return frozenset(pairs)
        label = self.ws.labels[self.ws.verify(params["relation"])[:2]]
        peer = params.get("endpoint", {}).get("id")
        other = f' with endpoint {self.ws.nodes[peer]["name"]}' if peer else ""
        inverse = "PSCR" if incoming else "NSCR"
        hint = "Check the declared direction and endpoint classes."
        if not peer and any(next(self.ws.filtered_links(("class", owner, False), inverse, relation), None) for owner in owners):
            inverse_op = name.replace("NSC", "PSC") if incoming else name.replace("PSC", "NSC")
            hint = f'Use {inverse_op} to follow this relationship in the opposite direction.'
        fail(ctx, f'{self.owner_names(owners)} has no {direction} relationship "{label}"{other} in '
             f'{self.ws.scope}. {hint}', "inapplicable_relationship")

    def visitChain(self, ctx):
        prefix = self.visit(ctx.primary())
        if not ctx.step():
            return prefix
        if len(ctx.step()) > 32:
            fail(ctx, "A chain supports up to 32 functor steps", "evaluation_limit")
        current = prefix
        steps = []
        for step in ctx.step():
            kind, apply, endpoints = self.step(step, current)
            steps.append(apply)
            op = step.operation().getText().upper()
            owners = current.owners if op in {"OBJ", "OATT", "OATTN", "OATTOF", "OBJOF"} else None
            if current.endpoints is not None:
                if op in {"OINV", "INV"}:
                    endpoints = frozenset((target, source) for source, target in current.endpoints)
                elif op in {"OFIN", "FIN"}:
                    owners = frozenset(target for _, target in current.endpoints)
                elif op in {"OINI", "INI"}:
                    owners = frozenset(source for source, _ in current.endpoints)
            current = Plan(kind, None, owners, endpoints=endpoints)

        def read(row):
            result = prefix.read(row)
            for apply in steps:
                result = apply(result, row)
            return result

        return Plan(current.kind, read, current.owners, endpoints=current.endpoints)


def field_name(ctx):
    return unquote(ctx.TEXT().symbol) if ctx.TEXT() else ctx.getText()


def check_declared(ctx, declared, value):
    expected = primitive_types(declared)
    if value is not None and expected is not None and value_primitive(value) not in expected:
        fail(ctx, f"Expected {declared} attribute value, got {value_primitive(value)}")
