#!/usr/bin/env python3
"""Build the GEO model from the companion Timeline HBDS tree (requires PyYAML).

Usage: python -B tools/build_geo_model.py --timeline-root ../openbexi_timeline
Publishes a schema revision through the HBDS database adapter; preserves active data.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "obgeo_"


def slug(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")


def kind(value):
    return {type(None): "null", bool: "boolean", int: "integer", float: "number",
            str: "string", list: "array", dict: "object"}[type(value)]


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class Builder:
    def __init__(self, timeline):
        self.timeline = timeline.resolve()
        self.hb = self.timeline / "HBDS"
        self.inputs, self.bindings, self.object_sources = {}, [], {}
        self.classes, self.objects, self.links = {}, {}, {}
        self.issues = []
        self.graph = {name: [] for name in ("class", "link", "membership", "inheritance", "object", "objectLink")}
        raw = self.read("users/index.json", optional=[])
        self.aliases = {}
        for row in raw:
            if row.get("id") not in ("admin", "guest"):
                self.aliases[row["id"]] = "local_user_" + str(len(self.aliases) + 1)
                if row.get("email"):
                    self.aliases[row["email"]] = self.aliases[row["id"]] + "@example.invalid"
                if row.get("name") and row["name"] != row["id"]:
                    self.aliases[row["name"]] = self.aliases[row["id"]]

    def clean(self, value):
        if isinstance(value, dict):
            return {self.clean(k): self.clean(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.clean(v) for v in value]
        if isinstance(value, str):
            for original, replacement in sorted(self.aliases.items(), key=lambda p: -len(p[0])):
                value = value.replace(original, replacement)
        return value

    def read(self, relative, optional=None):
        path = self.hb / relative
        if not path.exists() and optional is not None:
            return deepcopy(optional)
        text = path.read_text(encoding="utf-8-sig")
        data = yaml.safe_load(text) if path.suffix in (".yml", ".yaml") else json.loads(text)
        self.inputs[relative] = data
        return deepcopy(data)

    def binding(self, file, pointer="", evidence="observed"):
        return {"file": "HBDS/" + file, "pointer": pointer, "evidence": evidence}

    def group(self, key, name, color):
        node = {"id": PREFIX + key, "name": name, "type": "hyperclass", "attributes": [],
                "children": [], "rendering": {"class": {"color": color, "opacity": 0.18,
                "borderColor": color, "material": "flat"}, "titleColor": "#163047"},
                "extensions": {"geo": {"meaning": "Semantic inclusion; members inherit declared hyperattributes and relationship roles.", "sources": []}}}
        self.classes[key] = node
        self.graph["class"].append(node)

    def cls(self, key, name, group, rows, bindings, description, schema=None, fields=None):
        schema = deepcopy(schema or {})
        props = schema.get("properties", {})
        keys = list(dict.fromkeys([*(fields or []), *(k for r in rows for k in r), *props]))
        attrs = []
        for k in keys:
            observed = sorted({kind(row[k]) for row in rows if k in row})
            contract = props.get(k, {})
            declared = contract.get("type", observed or "unspecified")
            declared = " | ".join(declared) if isinstance(declared, list) else str(declared)
            sources = []
            for b in bindings:
                if b["evidence"] == "implementation":
                    lines = (self.timeline / b["file"]).read_text(encoding="utf-8").splitlines()
                    matches = [i + 1 for i, line in enumerate(lines) if '"' + k + '"' in line]
                    sources.append({key: value for key, value in {**b, "lineNumbers": matches[:8]}.items() if key != "pointer"})
                else:
                    sources.append({**b, "pointer": b["pointer"] + "/" + k.replace("~", "~0").replace("/", "~1")})
            attrs.append({"id": PREFIX + key + "_a_" + slug(k), "name": k, "type": declared,
                          "description": contract.get("description", k + " in the recorded source contract."),
                          "extensions": {"geo": {"sources": sources, "observedTypes": observed,
                          "requiredBySchema": k in schema.get("required", []), "jsonSchema": contract}}})
        node = {"id": PREFIX + key, "name": name, "type": "class", "description": description,
                "parentClassId": self.classes[group]["id"], "attributes": attrs,
                "size": {"width": max(2.8, len(name) * 0.12), "height": 1.8},
                "rendering": {"class": {"color": "#ffffff", "borderColor": "#7594aa", "material": "flat"},
                              "attributes": {"spacing": 0.02}, "textColor": "#243b53"},
                "extensions": {"geo": {"sources": bindings, "jsonSchema": schema}}}
        self.classes[key] = node
        self.graph["class"].append(node)
        self.classes[group]["children"].append(node["id"])
        self.graph["membership"].append({"id": PREFIX + "member_" + key,
            "classId": node["id"], "hyperclassId": self.classes[group]["id"]})
        self.bindings += [{**b, "classId": node["id"]} for b in bindings]

    def obj(self, key, cls, values, name, source=None):
        attrs = {a["name"]: a["id"] for a in self.classes[cls]["attributes"]}
        unknown = set(values) - set(attrs)
        if unknown:
            raise ValueError(f"Unmapped object fields for {cls}: {unknown}")
        obj = {"id": PREFIX + "obj_" + slug(key), "classId": self.classes[cls]["id"], "name": name,
               "attributeValues": [{"attributeId": attrs[k], "value": self.clean(v)} for k, v in values.items()]}
        if obj["id"] in {o["id"] for o in self.graph["object"]}:
            raise ValueError("Duplicate object " + key)
        self.objects[key] = obj
        self.graph["object"].append(obj)
        if source:
            self.object_sources[obj["id"]] = self.clean(source)
        return key

    def link(self, key, source, target, name, per_source="0..*", per_target="0..*", composition=False, note=""):
        link = {"id": PREFIX + "link_" + key, "name": name,
                "sourceClassId": self.classes[source]["id"], "targetClassId": self.classes[target]["id"],
                "description": note or f"{self.classes[source]['name']} {name} {self.classes[target]['name']}.",
                "rendering": {"lineColor": "#58748a", "lineWidth": 0.012, "arrowType": "triangle",
                              "arrowDirection": "source-to-target", "labelColor": "#243b53",
                              "labelBackgroundColor": "#f8fafc", "lineStyle": "solid"},
                "extensions": {"geo": {"relationshipKind": "composition" if composition else "association",
                    "cardinality": {"source": per_target, "target": per_source},
                    "sources": self.classes[source]["extensions"]["geo"]["sources"] +
                               self.classes[target]["extensions"]["geo"]["sources"]}}}
        self.graph["link"].append(link)
        self.links[key] = link

    def connect(self, link, source, target):
        a, b, l = self.objects[source], self.objects[target], self.links[link]
        assert a["classId"] == l["sourceClassId"] and b["classId"] == l["targetClassId"], link
        key = PREFIX + "ol_" + slug(link + "_" + source + "_" + target)
        if not any(o["id"] == key for o in self.graph["objectLink"]):
            self.graph["objectLink"].append({"id": key, "classLinkId": l["id"],
                "sourceObjectId": a["id"], "targetObjectId": b["id"]})

    def build(self):
        for args in [("configuration", "Configuration", "#2787b5"),
                     ("ingestion", "Acquisition", "#7c69bb"),
                     ("records", "GEO representation", "#d27c3d"),
                     ("presentation", "Presentation", "#238b7d"),
                     ("filtering", "Filter metadata", "#b45790"),
                     ("identity", "User metadata", "#61789c")]:
            self.group(*args)
        ws = self.read("GEO_Workspace.json")
        service_path = ws["service"]
        service = self.read(service_path)
        ns_files = ws["namespace_files"]
        namespaces = [(p, self.read(p)) for p in ns_files]
        assert {n["namespace"] for _, n in namespaces} == {"earthquake", "volcano"}
        namespace_schema = self.read("schema/namespace.schema.json")
        service_schema = self.read("schema/service.schema.json")
        configuration_schema = self.read("schema/configuration.schema.json")
        defs = configuration_schema["definitions"]
        B = self.binding
        C = self.cls
        C("workspace", "Workspace", "configuration", [ws], [B("GEO_Workspace.json")],
          "The live GEO workspace; selects namespace files and owns its tab state.", self.read("schema/workspace.schema.json"))
        C("namespace", "Namespace configuration", "configuration", [n for _, n in namespaces],
          [B(p) for p, _ in namespaces], "One authoritative namespace YAML; identity includes its file path.", namespace_schema)
        C("tab", "Timeline tab", "configuration", ws["tabs"], [B("GEO_Workspace.json", "/tabs/*")],
          "Ordered workspace tab selecting one namespace.", defs["tab"])
        C("service", "Service", "configuration", [service], [B(service_path)],
          "Shared service settings, plugin roots, listener definitions and collector state references.", service_schema)
        C("listener", "Listener", "configuration", service["connectors"], [B(service_path, "/connectors/*")],
          "A serving endpoint; separate from an ingestion plugin. Configuration does not imply a running process.",
          service_schema["properties"]["connectors"]["items"])
        C("namespace_filter", "Namespace filter settings", "configuration", [n.get("filter", {}) for _, n in namespaces],
          [B(p, "/filter") for p, _ in namespaces], "Inline defaults; distinct from named filters and personal selection.", defs["filter"])
        source_rows = [s for _, n in namespaces for s in n["sources"]]
        source_schema = namespace_schema["properties"]["sources"]["items"]
        C("source", "Source instance", "ingestion", source_rows, [B(p, "/sources/*") for p, _ in namespaces],
          "The source ID input is unique within its namespace; earthquake/input and volcano/input are distinct.", source_schema)
        C("execution", "Execution policy", "ingestion", [s.get("execution", {}) for s in source_rows],
          [B(p, "/sources/*/execution") for p, _ in namespaces], "GEO uses once with resume_on_restart false.", source_schema["properties"]["execution"])
        manifests = [(f"plugins/{n['namespace']}/plugin.json", self.read(f"plugins/{n['namespace']}/plugin.json")) for _, n in namespaces]
        C("plugin", "Plugin manifest", "ingestion", [m for _, m in manifests], [B(p) for p, _ in manifests],
          "Each GEO plugin supplies both roles. Java runtime uses a Python adapter entry point.", self.read("schema/plugin.schema.json"))
        options = self.read("plugins/earthquake/schemas/options.schema.json")
        self.read("plugins/volcano/schemas/options.schema.json")
        C("options", "Plugin options", "ingestion", [], [B(p.replace("plugin.json", "schemas/options.schema.json"), "", "schema") for p, _ in manifests],
          "Optional input_file/archive/timeout options. GEO currently omits options; no configured option instances are invented.", options)
        dataset_rows = [{"namespace": n["namespace"], "target_path": n["target_path"], "format": "timeline JSON", "contentsInspected": False} for _, n in namespaces]
        C("dataset", "Materialized dataset", "ingestion", dataset_rows, [B(p, "/target_path") for p, _ in namespaces],
          "Configured output partition pattern. Catalog observations do not establish full dataset contents or completeness.")

        eq_java = "plugins/earthquake/java/src/main/java/org/openbexi/earthquake/EarthquakeJsonConverter.java"
        vo_java = "plugins/volcano/java/src/main/java/org/openbexi/volcano/VolcanoJsonConverter.java"
        code_binding = lambda p, method: {"file": "HBDS/" + p, "symbol": method, "pointer": "", "evidence": "implementation"}
        envelope = {"id": "string", "start": "string", "end": "string", "namespace": "string", "data": "object", "render": "object"}
        C("record", "Timeline record", "records", [], [code_binding(eq_java, "createEvent"), code_binding(vo_java, "createEvent")],
          "Shared event envelope. Event UUID differs from upstream identifiers. GEO converters emit end as an empty string.",
          {"type": "object", "properties": {k: {"type": t} for k, t in envelope.items()}})
        catalogs = []
        for ns in ("earthquake", "volcano"):
            for p in sorted((self.hb / "filters" / ns).glob("catalog.*.GEO_Workspace.json")):
                rel = p.relative_to(self.hb).as_posix()
                catalogs.append((rel, self.read(rel)))
        eq_fields = "eventId description title mag place time updated tz url detail felt cdi mmi alert status tsunami sig net code ids sources types nst dmin rms gap magType type geometry".split()
        vo_fields = "description noticeIdentifier noticeType noticeCategory obs obsFullname volcanoes notice_data noticeHtml volcCds type synopsis colorCode alertLevel volcanoCd volcanoName vnum title".split()
        for key, name, fields, java, ns in [("earthquake", "Earthquake data", eq_fields, eq_java, "earthquake"),
                                           ("volcano", "Volcano notice", vo_fields, vo_java, "volcano")]:
            types = {}
            for path, cat in catalogs:
                if cat["namespace"] == ns:
                    types.update({a["field"]: sorted({kind(v) for v in a.get("values", [])}) for a in cat["attributes"]})
            props = {f: ({"type": types[f]} if f in types and types[f] else {}) for f in fields}
            C(key, name, "records", [], [code_binding(java, "createEvent / processJson")],
              "Observed catalog types are samples, not exhaustive domain constraints. Exact serialized names are preserved.",
              {"properties": props}, fields)
        eq_test = "plugins/earthquake/java/src/test/java/org/openbexi/earthquake/EarthquakeJsonConverterTest.java"
        C("geometry", "Earthquake geometry", "records", [], [code_binding(eq_java, "processJson: feature.geometry -> data.geometry"), code_binding(eq_test, "Preserve earthquake coordinates / feature")],
          "The GeoJSON geometry is copied intact. Coordinate order and units are not inferred from filter choices.",
          {"properties": {"type": {"type": "string"}, "coordinates": {"type": "array"}}})
        C("section", "Notice section", "records", [], [code_binding(vo_java, "createEvent: sections[0]")],
          "Optional upstream sections. Only the first section supplies flattened display fields; archive notices can lack sections.",
          fields="synopsis colorCode alertLevel volcanoCd volcanoName vnum".split())
        C("record_render", "Record rendering", "records", [], [code_binding(eq_java, "createEvent / determineIconPath"), code_binding(vo_java, "createEvent / determineIconPath")],
          "Magnitude or aviation color selects the icon. This is Timeline payload rendering, not HBDS diagram style.",
          {"properties": {"image": {"type": "string"}, "color": {"type": "string"}}})

        model_path = namespaces[0][1]["model"]
        assert all(n["model"] == model_path for _, n in namespaces)
        display = self.read(model_path)
        C("display", "Display model", "presentation", [display], [B(model_path)], "One geoscience.json file shared by both GEO namespace configurations.")
        C("params", "Display parameters", "presentation", display["params"], [B(model_path, "/params/*")], "Current-time UTC display parameters; exact serialized types retained.")
        C("band", "Band", "presentation", display["bands"], [B(model_path, "/bands/*")], "Ordered daily main band and monthly overview band.")
        C("grouping", "Band grouping", "presentation", [v for band in display["bands"] for v in band.get("model", [])],
          [B(model_path, "/bands/*/model/*")], "Band-level sorting settings, separate from a selected saved filter's sortBy.")

        definition_files = sorted(self.hb.glob("filters/*/definitions.GEO_Workspace.json"))
        definitions = [(p.relative_to(self.hb).as_posix(), self.read(p.relative_to(self.hb).as_posix())) for p in definition_files]
        C("scope", "Filter scope", "filtering", [{"workspace": "GEO_Workspace", "namespace": n} for n in ("_all", "earthquake", "volcano")],
          [B(p, "/namespace") for p, _ in definitions] + [B(p, "/namespace") for p, _ in catalogs], "Identity is workspace filename stem plus namespace; _all combines the selected namespaces.")
        C("definitions", "Filter definitions", "filtering", [d for _, d in definitions], [B(p) for p, _ in definitions],
          "Persisted shared definitions envelope; distinct from personal selections.")
        C("filter", "Saved filter", "filtering", [f for _, d in definitions for f in d["filters"]], [B(p, "/filters/*") for p, _ in definitions],
          "Identity is workspace/scope/name. owners is a reference list; guest ownership entries permit viewing, not editing.")
        C("catalog", "Filter catalog", "filtering", [d for _, d in catalogs], [B(p) for p, _ in catalogs],
          "Backend-specific incremental summaries. No event payloads, live completeness claim or global record total.")
        C("catalog_attr", "Catalog attribute", "filtering", [a for _, d in catalogs for a in d["attributes"]],
          [B(p, "/attributes/*") for p, _ in catalogs], "Typed distinct values, observations and counts; values are not a mandatory domain enumeration.")
        C("excluded", "Catalog exclusion", "filtering", [a for _, d in catalogs for a in d["excluded"]],
          [B(p, "/excluded/*") for p, _ in catalogs], "Suppression from checkbox choices does not remove a field from the underlying event contract.")
        C("catalog_file", "Catalog file summary", "filtering", [f for _, d in catalogs for f in d["files"].values()],
          [B(p, "/files/*") for p, _ in catalogs], "Fingerprint-keyed source summaries; may aggregate many physical source files.")
        C("limits", "Catalog limits", "filtering", [d["limits"] for _, d in catalogs], [B(p, "/limits") for p, _ in catalogs],
          "Stored suppression policy: maxValues, minSamples and uniqueRatio.")

        registries = {}
        registry_paths = {}
        for name in ("users", "roles", "groups", "grants"):
            merged = {}
            registry_paths[name] = []
            for filename in ("defaults.json", "index.json"):
                rel = name + "/" + filename
                if (self.hb / rel).exists():
                    registry_paths[name].append(rel)
                    for row in self.read(rel):
                        merged[row["id"]] = {**merged.get(row["id"], {}), **row} if name == "users" else row
            registries[name] = list(merged.values())
        users = []
        for u in registries["users"]:
            u = deepcopy(u)
            u["filters"] = [f for f in u.get("filters", []) if f.get("workspace") == "GEO_Workspace"]
            if u["id"] in ("admin", "guest") or u.get("admin") or u["filters"]:
                users.append(u)
        for collection, key, name in [("users", "user", "User"), ("roles", "role", "Role"), ("groups", "group", "Group"), ("grants", "grant", "Namespace grant")]:
            C(key, name, "identity", users if key == "user" else registries[collection],
              [B(p, "/*") for p in registry_paths[collection]] or [B("schema/configuration.schema.json", "/definitions/grant", "schema")],
              "GEO-relevant effective metadata. Stored metadata does not itself implement authenticated event authorization." if key != "grant" else
              "Optional grant contract. No grant instances are invented when the registry is absent.", defs[key])
        C("user_filter", "User filter reference", "identity", [f for u in users for f in u.get("filters", [])],
          [B(p, "/*/filters/*") for p in registry_paths["users"]], "Scoped ownership or view reference; administrator filterAccess is a separate override.", defs["userFilter"])
        profile_files = sorted((self.hb / "filters/workspaces/GEO_Workspace").glob("*.json"))
        profiles = [(p.relative_to(self.hb).as_posix(), self.read(p.relative_to(self.hb).as_posix())) for p in profile_files]
        profile_rows = [t for _, p in profiles for t in p.get("openbexi_timeline", [])]
        C("profile", "User filter profile", "identity", [p for _, p in profiles], [B(p) for p, _ in profiles], "Private profile envelope for the GEO workspace.")
        C("timeline_profile", "Personal timeline state", "identity", profile_rows, [B(p, "/openbexi_timeline/*") for p, _ in profiles],
          "Personal display, identity and filter state; nested references preserve the original payload.")
        C("selection", "Filter selection", "identity", [f for t in profile_rows for f in t.get("filters", [])],
          [B(p, "/openbexi_timeline/*/filters/*") for p, _ in profiles], "Profile state contains current and derived canEdit, separate from shared definitions.")
        C("profile_source", "Profile source", "identity", [s for t in profile_rows for s in t.get("sources", [])],
          [B(p, "/openbexi_timeline/*/sources/*") for p, _ in profiles], "Display/profile source reference, distinct from the namespace's ingestion source instance.")

        relationships = [
            ("selects", "workspace", "namespace", "selects", "1..*", "0..*", False),
            ("tabs", "workspace", "tab", "owns tabs", "0..*", "1", True),
            ("tab_namespace", "tab", "namespace", "selects", "1", "0..*", False),
            ("uses_service", "workspace", "service", "uses", "1", "0..*", False),
            ("listeners", "service", "listener", "defines", "0..*", "1", True),
            ("connectors", "namespace", "listener", "references", "0..*", "0..*", False),
            ("sources", "namespace", "source", "owns", "1..*", "1", True),
            ("policy", "source", "execution", "configures", "0..1", "1", True),
            ("reader", "source", "plugin", "selects reader", "1", "0..*", False),
            ("converter", "source", "plugin", "selects converter", "1", "0..*", False),
            ("options", "plugin", "options", "defines options", "0..1", "0..*", False),
            ("output", "namespace", "dataset", "materializes", "1", "1", True),
            ("publishes", "source", "dataset", "publishes into", "1", "1..*", False),
            ("serves", "listener", "dataset", "serves", "0..*", "0..*", False),
            ("records", "dataset", "record", "stores", "0..*", "1", True),
            ("quake_data", "record", "earthquake", "carries earthquake data", "0..1", "1", True),
            ("volcano_data", "record", "volcano", "carries volcano data", "0..1", "1", True),
            ("geometry", "earthquake", "geometry", "preserves", "0..1", "1", True),
            ("section", "volcano", "section", "projects first section", "0..1", "1", False),
            ("record_render", "record", "record_render", "renders with", "0..1", "1", True),
            ("model", "namespace", "display", "shares", "1", "0..*", False),
            ("params", "display", "params", "configures", "1..*", "1", True),
            ("bands", "display", "band", "orders", "1..*", "1", True),
            ("grouping", "band", "grouping", "groups by", "0..*", "1", True),
            ("namespace_filter", "namespace", "namespace_filter", "defaults to", "0..1", "1", True),
            ("scope_workspace", "workspace", "scope", "scopes", "0..*", "1", True),
            ("scope_ns", "scope", "namespace", "includes", "1..*", "0..*", False),
            ("definitions", "scope", "definitions", "stores definitions", "0..1", "1", True),
            ("filters", "definitions", "filter", "contains", "0..*", "1", True),
            ("catalogs", "scope", "catalog", "summarizes values", "0..*", "1", True),
            ("catalog_dataset", "catalog", "dataset", "summarizes", "1", "0..*", False),
            ("catalog_attributes", "catalog", "catalog_attr", "offers", "0..*", "1", True),
            ("catalog_excluded", "catalog", "excluded", "suppresses", "0..*", "1", True),
            ("catalog_files", "catalog", "catalog_file", "indexes", "0..*", "1", True),
            ("catalog_limits", "catalog", "limits", "applies", "1", "1", True),
            ("role", "user", "role", "references", "1", "0..*", False),
            ("group", "user", "group", "belongs to", "1", "0..*", False),
            ("grant_group", "group", "grant", "has grants", "0..*", "1", False),
            ("grant_namespace", "grant", "namespace", "targets", "1", "0..*", False),
            ("user_refs", "user", "user_filter", "records access", "0..*", "1", True),
            ("ref_filter", "user_filter", "filter", "references", "1", "0..*", False),
            ("owners", "filter", "user", "lists owners", "0..*", "0..*", False),
            ("workspace_profiles", "workspace", "profile", "scopes profiles", "0..*", "1", False),
            ("profile_user", "profile", "user", "belongs to", "1", "0..*", False),
            ("profile_state", "profile", "timeline_profile", "stores view", "1..*", "1", True),
            ("profile_model", "timeline_profile", "display", "customizes", "0..1", "0..*", False),
            ("selections", "timeline_profile", "selection", "selects filters", "0..*", "1", True),
            ("selection_filter", "selection", "filter", "references", "1", "0..*", False),
            ("profile_sources", "timeline_profile", "profile_source", "lists sources", "0..*", "1", True),
            ("profile_namespace", "profile_source", "namespace", "references", "1", "0..*", False),
        ]
        for args in relationships:
            self.link(*args)

        self.obj("workspace", "workspace", ws, "GEO Workspace", B("GEO_Workspace.json"))
        self.obj("service", "service", service, "GEO shared service", B(service_path))
        self.connect("uses_service", "workspace", "service")
        for l in service["connectors"]:
            self.obj(l["id"], "listener", l, l["id"], B(service_path, "/connectors/*"))
            self.connect("listeners", "service", l["id"])
        self.obj("display", "display", display, "Shared geoscience.json", B(model_path))
        for p, n in namespaces:
            ns = n["namespace"]
            self.obj(ns, "namespace", n, ns + " live configuration", B(p))
            self.obj(ns + "_dataset", "dataset", next(d for d in dataset_rows if d["namespace"] == ns), ns + " materialized path", B(p, "/target_path"))
            self.obj(ns + "_filter", "namespace_filter", n.get("filter", {}), ns + " inline filter", B(p, "/filter"))
            for link, target in [("selects", ns)]:
                self.connect(link, "workspace", target)
            self.connect("output", ns, ns + "_dataset")
            self.connect("model", ns, "display")
            self.connect("namespace_filter", ns, ns + "_filter")
            for listener in n["connectors"]:
                self.connect("connectors", ns, listener)
                self.connect("serves", listener, ns + "_dataset")
            plugin = self.read(f"plugins/{ns}/plugin.json")
            self.obj(ns + "_plugin", "plugin", plugin, ns + " plugin", B(f"plugins/{ns}/plugin.json"))
            for i, src in enumerate(n["sources"]):
                key = ns + "_source_" + src["id"]
                self.obj(key, "source", src, ns + "/" + src["id"], B(p, f"/sources/{i}"))
                self.connect("sources", ns, key)
                self.connect("publishes", key, ns + "_dataset")
                for role in ("reader", "converter"):
                    self.connect(role, key, ns + "_plugin")
                if "execution" in src:
                    self.obj(key + "_execution", "execution", src["execution"], ns + " execution", B(p, f"/sources/{i}/execution"))
                    self.connect("policy", key, key + "_execution")
        for t in ws["tabs"]:
            self.obj(t["id"], "tab", t, t["title"] + " tab", B("GEO_Workspace.json", "/tabs/*"))
            self.connect("tabs", "workspace", t["id"])
            self.connect("tab_namespace", t["id"], t["namespaceId"])
        for i, p in enumerate(display["params"]):
            self.obj("params_" + str(i), "params", p, "GEO parameters", B(model_path, f"/params/{i}"))
            self.connect("params", "display", "params_" + str(i))
        for i, band in enumerate(display["bands"]):
            key = "band_" + str(i)
            self.obj(key, "band", band, band["name"], B(model_path, f"/bands/{i}"))
            self.connect("bands", "display", key)
            for j, group in enumerate(band.get("model", [])):
                self.obj(key + "_group_" + str(j), "grouping", group, band["name"] + " grouping", B(model_path, f"/bands/{i}/model/{j}"))
                self.connect("grouping", key, key + "_group_" + str(j))

        for ns in ("_all", "earthquake", "volcano"):
            self.obj("scope_" + ns, "scope", {"workspace": "GEO_Workspace", "namespace": ns}, "GEO scope " + ns,
                     {"evidence": "derived", "rule": "Workspace filename stem plus namespace; _all includes both selected namespaces."})
            self.connect("scope_workspace", "workspace", "scope_" + ns)
            for included in ("earthquake", "volcano") if ns == "_all" else [ns]:
                self.connect("scope_ns", "scope_" + ns, included)
        filter_keys = {}
        for p, d in definitions:
            scope = d["namespace"]
            dk = "definitions_" + scope
            self.obj(dk, "definitions", d, "GEO " + scope + " definitions", B(p))
            self.connect("definitions", "scope_" + scope, dk)
            for i, f in enumerate(d["filters"]):
                fk = "filter_" + scope + "_" + f["name"]
                filter_keys[(scope, f["name"])] = fk
                self.obj(fk, "filter", f, scope + "/" + f["name"], B(p, f"/filters/{i}"))
                self.connect("filters", dk, fk)
                if str(f.get("backgroundColor", "")).startswith("@"):
                    self.issues.append({"file": self.clean("HBDS/" + p), "pointer": f"/filters/{i}/backgroundColor", "issue": "Stored color starts with @; preserved, not repaired."})
        for p, d in catalogs:
            ck = "catalog_" + slug(p)
            # Preserve full catalog structure in field coverage; values/fingerprints are summarized in examples.
            values = {k: v for k, v in d.items() if k not in ("files", "attributes", "excluded")}
            self.obj(ck, "catalog", values, d["namespace"] + " " + Path(p).name.split(".")[1] + " catalog", B(p))
            self.connect("catalogs", "scope_" + d["namespace"], ck)
            self.connect("catalog_dataset", ck, d["namespace"] + "_dataset")
            self.obj(ck + "_limits", "limits", d["limits"], d["namespace"] + " catalog policy", B(p, "/limits"))
            self.connect("catalog_limits", ck, ck + "_limits")
            for collection, cls, relation in [("attributes", "catalog_attr", "catalog_attributes"), ("excluded", "excluded", "catalog_excluded")]:
                for i, row in enumerate(d[collection]):
                    values = {k: v for k, v in row.items() if k != "values"}
                    rk = ck + "_" + collection + "_" + str(i)
                    self.obj(rk, cls, values, d["namespace"] + ": " + row["field"], B(p, f"/{collection}/{i}"))
                    self.connect(relation, ck, rk)
            for i, row in enumerate(d["files"].values()):
                rk = ck + "_file_" + str(i)
                self.obj(rk, "catalog_file", {k: v for k, v in row.items() if not isinstance(v, (dict, list))}, d["namespace"] + " source summary", B(p, "/files/*"))
                self.connect("catalog_files", ck, rk)
        for coll, cls in [("roles", "role"), ("groups", "group")]:
            for row in registries[coll]:
                self.obj(row["id"], cls, row, row["name"], [B(p, "/*") for p in registry_paths[coll]])
        for u in users:
            uid = self.clean(u["id"])
            self.obj("user_" + uid, "user", u, uid, [B(p, "/*") for p in registry_paths["users"]])
            self.connect("role", "user_" + uid, u["roleId"])
            self.connect("group", "user_" + uid, u["groupId"])
            for i, ref in enumerate(u.get("filters", [])):
                rk = "ref_" + uid + "_" + str(i)
                self.obj(rk, "user_filter", ref, uid + ": " + ref["namespace"] + "/" + ref["name"], B("users/index.json", "/*/filters/*"))
                self.connect("user_refs", "user_" + uid, rk)
                target = filter_keys.get((ref["namespace"], ref["name"]))
                if target:
                    self.connect("ref_filter", rk, target)
                else:
                    self.issues.append({"issue": "Unresolved GEO user filter reference", "reference": self.clean(ref)})
        for _, d in definitions:
            for f in d["filters"]:
                for owner in f.get("owners", []):
                    key = "user_" + self.clean(owner)
                    if key in self.objects:
                        self.connect("owners", filter_keys[(d["namespace"], f["name"])], key)
                    else:
                        self.issues.append({"issue": "Unresolved filter owner", "owner": self.clean(owner)})
        for i, (p, prof) in enumerate(profiles):
            pk = "profile_" + str(i)
            self.obj(pk, "profile", prof, "GEO personal profile " + str(i + 1), B(p))
            self.connect("workspace_profiles", "workspace", pk)
            for j, t in enumerate(prof.get("openbexi_timeline", [])):
                tk = pk + "_timeline_" + str(j)
                self.obj(tk, "timeline_profile", t, "GEO personal timeline " + str(i + 1), B(p, f"/openbexi_timeline/{j}"))
                self.connect("profile_state", pk, tk)
                user_key = "user_" + self.clean(t.get("user", "guest"))
                if user_key in self.objects:
                    self.connect("profile_user", pk, user_key)
                else:
                    self.issues.append({"issue": "Unresolved profile user", "file": self.clean(p)})
                self.connect("profile_model", tk, "display")
                for k, f in enumerate(t.get("filters", [])):
                    fk = tk + "_selection_" + str(k)
                    self.obj(fk, "selection", f, "Personal selection: " + f["name"], B(p, f"/openbexi_timeline/{j}/filters/{k}"))
                    self.connect("selections", tk, fk)
                    target = filter_keys.get((f.get("namespace", "_all"), f["name"]))
                    if target:
                        self.connect("selection_filter", fk, target)
                    else:
                        self.issues.append({"issue": "Unresolved profile filter", "name": f["name"]})
                    if str(f.get("backgroundColor", "")).startswith("@"):
                        self.issues.append({"file": self.clean("HBDS/" + p), "pointer": f"/openbexi_timeline/{j}/filters/{k}/backgroundColor", "issue": "Stored color starts with @; preserved, not repaired."})
                for k, src in enumerate(t.get("sources", [])):
                    sk = tk + "_source_" + str(k)
                    self.obj(sk, "profile_source", src, "Profile source " + src["namespace"], B(p, f"/openbexi_timeline/{j}/sources/{k}"))
                    self.connect("profile_sources", tk, sk)
                    self.connect("profile_namespace", sk, src["namespace"])

        self.refine_hyperclasses()

        # Related records are explicitly comparison evidence, never active GEO object instances.
        comparison_files = ["workspace.json", "models/geoscience_demo.json", "yaml/earthquake_geoscience_demo.yml", "yaml/volcano_geoscience_demo.yml",
                            "templates/models/regular_timeline_earthquake.json", "templates/yaml/sources_earthquake.yml", "aliases.json", "filters/default.json"]
        for p in comparison_files:
            self.read(p)
        comparison = {p: self.clean(self.inputs[p]) for p in comparison_files}
        mapping = self.coverage(comparison_files)
        notes = [
            "This model covers the live GEO workspace and its metadata. Demo and legacy records appear only in comparison evidence.",
            "Native membership is explicit. Presentation nesting is not inheritance. No causal link between earthquake and volcano events is asserted.",
            "Timeline record, GEO payload, Filter specification and Catalog field observation factor shared definitions. Members inherit hyperattributes by original attribute identity.",
            "Filter specification selects Timeline record is a potential filtering relationship, not fabricated event matches. Its source members are saved filters and personal filter selections; its targets are earthquake and volcano timeline records.",
            "Class cardinality source counts sources per target; target counts targets per source. Partial examples omit uninspected event instances.",
            "Source identity is namespace plus local source ID; configuration identity also includes the YAML file. Both sources named input remain distinct.",
            "Event envelope and payload contracts are mapped from converter code, not from a claim to inspect /data. No synthetic hazard event is presented as observed.",
            "Earthquake UUID is derived from its upstream eventId. VONA adds a :vona identity suffix; regular volcano notice identities remain stable.",
            "The volcano converter flattens sections[0]. Archive results can omit sections; optional scalar volcano references are not mandatory entities.",
            "Catalog examples omit distinct values and fingerprint dictionaries; their full field shapes and observed types remain in source coverage. Counts are summaries, not total dataset counts.",
            "Guest view access, local ownership and administrator filterAccess are separate. Role/group metadata alone does not implement authenticated event authorization.",
            "User registry examples use the filter repository's field merge. NamespaceWorkspace uses whole-record overrides by ID. Private identities are pseudonymized consistently.",
            "Empty namespace render/filter objects do not erase plugin record rendering, model display settings or personal filter selections.",
            "No grants were observed when the grants registry is absent. The optional grant class is retained without invented grant objects.",
        ]
        model = {"$schema": "https://openbexi.local/hbds/model/v2", "metadata": {
            "id": PREFIX + "model", "name": "OpenBEXI GEO", "version": "1.1.0", "semanticVersion": 1,
            "description": "Earthquake and volcano data, GEO configuration, shared display, catalogs, filters and user metadata.",
            "purpose": "Trace the complete GEO dependency model from the companion Timeline HBDS files, preserving shared references and privacy.",
            "regressionTags": ["geo", "earthquake", "volcano", "workspace", "filters", "users", "source-mapping", "semantic-objects"],
            "preserveLayout": True, "layout": {"algorithm": "none", "separateLinks": True},
            "font": {"size": 16, "family": "Arial, sans-serif", "classSize": 20, "hyperclassSize": 24, "attributeSize": 16, "linkSize": 12},
            "sceneSettings": {"background": "#f8fafc", "ambient": 0.8, "front": 0.2},
            "extensions": {"geo": {"scope": "HBDS/GEO_Workspace.json", "notes": notes,
                "sourceMap": mapping, "objectSources": self.object_sources,
                "comparisonEvidence": comparison, "findings": self.issues,
                "identityMappings": {"earthquake": {"upstream": "feature.id", "timeline": "UUID.nameUUIDFromBytes(UTF-8 upstream id)", "payload": "data.eventId"},
                    "volcano": {"upstream": "noticeIdentifier", "qualifiedIdentity": "VONA uses identifier + :vona; regular notices use identifier", "timeline": "UUID.nameUUIDFromBytes(UTF-8 qualified identity)"}},
                "recordMappings": {
                    "earthquake": {"source": "HBDS/" + eq_java, "envelope": "features[] -> events[]",
                        "time": "properties.time epoch milliseconds -> start formatted in UTC; raw value retained in data.time",
                        "geometry": "feature.geometry -> data.geometry, copied intact",
                        "payload": "properties fields, including title, retain their names under data; feature.id -> data.eventId; description and render settings are derived",
                        "update": "Match upstream event identity; reject older updated values and preserve the stored timeline UUID."},
                    "volcano": {"source": "HBDS/" + vo_java, "envelope": "notice[] -> events[]",
                        "time": "sent_unixtime epoch seconds -> start formatted in UTC",
                        "archiveToRecent": {"sentUnixtime": "sent_unixtime", "permLink": "notice_url", "noticeTypeCd": "noticeType", "obsAbbr": "obs"},
                        "description": "notice_url -> data.description",
                        "firstSection": ["synopsis", "colorCode", "alertLevel", "volcanoCd", "volcanoName", "vnum"],
                        "archiveFallback": "Missing sections retain notice HTML/metadata and use observatory/notice-type title plus UNKNOWN-color icon."}},
                "filterIdentity": ["workspace filename stem", "namespace scope", "filter name"],
                "provenanceNormalization": "utf8-lf", "privacy": "Local user identities and profile paths are pseudonymized. No raw GEO event dataset was copied."}}},
            "hypergraph": self.graph}
        return self.clean(model), self.clean(mapping)

    def effective_attributes(self, key):
        nodes = {n["id"]: n for n in self.graph["class"]}
        seen, result = set(), {}
        def visit(node_id):
            if node_id in seen:
                return
            seen.add(node_id)
            for membership in self.graph["membership"]:
                if membership["classId"] == node_id:
                    visit(membership["hyperclassId"])
            for attribute in nodes[node_id]["attributes"]:
                result[attribute["id"]] = attribute
        visit(self.classes[key]["id"])
        return list(result.values())

    def reparent(self, key, parent):
        node, container = self.classes[key], self.classes[parent]
        old = next((n for n in self.graph["class"] if n["id"] == node.get("parentClassId")), None)
        if old:
            old["children"].remove(node["id"])
        node["parentClassId"] = container["id"]
        container["children"].append(node["id"])
        membership = next((m for m in self.graph["membership"] if m["classId"] == node["id"]), None)
        if membership:
            membership["hyperclassId"] = container["id"]
        else:
            self.graph["membership"].append({"id": PREFIX + "member_" + key,
                "classId": node["id"], "hyperclassId": container["id"]})

    def share_attributes(self, key, name, parent, members, fields, color):
        self.group(key, name, color)
        self.reparent(key, parent)
        group = self.classes[key]
        group["extensions"]["geo"]["sources"] = [b for member in members for b in self.classes[member]["extensions"]["geo"]["sources"]]
        for member in members:
            self.reparent(member, key)
        remap = {}
        for field in fields:
            declarations = [(self.classes[member], next(a for a in self.classes[member]["attributes"] if a["name"] == field)) for member in members]
            types = {a["type"] for _, a in declarations}
            if len(types) != 1:
                raise ValueError(f"Incompatible shared attribute {name}.{field}: {types}")
            shared = deepcopy(declarations[0][1])
            shared["id"] = PREFIX + key + "_a_" + slug(field)
            shared["description"] = field + " shared by every member of " + name + "."
            ext = shared["extensions"]["geo"]
            ext["sources"] = [s for _, a in declarations for s in a["extensions"]["geo"]["sources"]]
            ext["observedTypes"] = sorted({t for _, a in declarations for t in a["extensions"]["geo"]["observedTypes"]})
            ext["memberDeclarations"] = [{"classId": n["id"], "attributeId": a["id"],
                "jsonSchema": a["extensions"]["geo"]["jsonSchema"],
                "requiredBySchema": a["extensions"]["geo"]["requiredBySchema"]} for n, a in declarations]
            # Requiredness remains member-specific source evidence, not an inferred universal constraint.
            ext["requiredBySchema"] = all(a["extensions"]["geo"]["requiredBySchema"] for _, a in declarations)
            group["attributes"].append(shared)
            for node, attribute in declarations:
                remap[attribute["id"]] = shared["id"]
                node["attributes"].remove(attribute)
        for obj in self.graph["object"]:
            for value in obj["attributeValues"]:
                value["attributeId"] = remap.get(value["attributeId"], value["attributeId"])

    def refine_hyperclasses(self):
        # Envelope classes are distinct from payloads, geometry and rendering components.
        record = self.classes["record"]
        record["type"], record["children"] = "hyperclass", []
        record["rendering"]["class"].update({"color": "#f4c7a4", "opacity": 0.18})
        record["description"] = "Common timeline envelope inherited by concrete GEO record classes."
        for key, label, payload in [("earthquake_record", "Earthquake record", "earthquake"),
                                    ("volcano_record", "Volcano record", "volcano")]:
            self.cls(key, label, "record", [], self.classes[payload]["extensions"]["geo"]["sources"],
                     "Concrete " + label.lower() + "; inherits the timeline envelope and rendering relationship.")
        self.links["quake_data"]["sourceClassId"] = self.classes["earthquake_record"]["id"]
        self.links["volcano_data"]["sourceClassId"] = self.classes["volcano_record"]["id"]
        self.share_attributes("payload", "GEO payload", "records", ["earthquake", "volcano"],
                              ["title", "description"], "#d27c3d")
        next(a for a in self.classes["payload"]["attributes"] if a["name"] == "description")["description"] = (
            "Serialized display-description field: generated session text for earthquakes, notice URL for volcanoes; not a common upstream identifier.")
        self.share_attributes("filter_spec", "Filter specification", "filtering", ["filter", "selection"],
                              ["name", "namespace", "filter_value", "sortBy", "backgroundColor", "current", "owners"], "#b45790")
        self.share_attributes("catalog_field", "Catalog field observation", "filtering", ["catalog_attr", "excluded"],
                              ["field", "seen", "distinct"], "#b45790")
        self.link("selects_records", "filter_spec", "record", "selects", note=
                  "Potential application of a GEO filter expression to timeline records; source definitions and personal selections carry filter_value. No object matches are asserted without inspected events.")

    def coverage(self, comparison_files):
        inventory = []
        relevant_bindings = {b["file"] for b in self.bindings}
        for path in sorted(self.hb.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(self.hb).as_posix()
            parts = path.relative_to(self.hb).parts
            if any(p in ("__pycache__", "target", "build", "dist", ".git") or p.endswith(".egg-info") for p in parts) or path.suffix == ".pyc":
                continue
            if rel in comparison_files:
                category, reason = "comparison" if rel not in ("aliases.json", "filters/default.json") else "supporting", "GEO comparison, compatibility mapping or unselected default; not an active GEO instance."
            elif "HBDS/" + rel in relevant_bindings or rel in self.inputs:
                category, reason = "active-or-shared", "Selected configuration, GEO metadata or its shared schema/registry dependency."
            elif rel.startswith(("plugins/earthquake/", "plugins/volcano/")):
                category, reason = "supporting", "GEO plugin implementation, contract, package metadata or tests."
            elif rel == "README.md" or rel.startswith("schema/"):
                category, reason = "supporting", "HBDS contract or historical design; reconcile against current GEO records."
            elif rel.startswith("filters/") and "GEO_Workspace" in rel:
                category, reason = "unmapped", "GEO metadata discovered outside the known mappings; requires reconciliation."
                self.issues.append({"issue": reason, "file": self.clean(rel)})
            elif rel.startswith(("users/", "roles/", "groups/", "grants/")):
                category, reason = "unmapped", "Additional registry material requires relevance review."
                self.issues.append({"issue": reason, "file": self.clean(rel)})
            else:
                category, reason = "outside-scope", "Unselected workspace/plugin/template or metadata scoped to another workspace."
            item = {"file": "HBDS/" + rel, "classification": category, "reason": reason,
                    "classIds": sorted({b["classId"] for b in self.bindings if b["file"] == "HBDS/" + rel})}
            if category != "outside-scope":
                raw = path.read_bytes()
                try:
                    raw = raw.decode("utf-8-sig").replace("\r\n", "\n").encode("utf-8")
                except UnicodeDecodeError:
                    pass
                item["sha256"] = hashlib.sha256(raw).hexdigest()
            inventory.append(item)
        fields = []
        for rel, data in self.inputs.items():
            if rel.startswith("schema/") or rel in comparison_files or rel.endswith("options.schema.json"):
                continue
            candidates = [b for b in self.bindings if b["file"] == "HBDS/" + rel]
            if not candidates:
                continue
            observed = {}
            def visit(value, pointer=""):
                observed.setdefault(pointer, set()).add(kind(value))
                if isinstance(value, dict):
                    for k, v in value.items():
                        dynamic = pointer.endswith("/files") or pointer.endswith("/values") or ("/files/*/attributes" in pointer and pointer.endswith("/attributes"))
                        token = "*" if dynamic else k.replace("~", "~0").replace("/", "~1")
                        visit(v, pointer + "/" + token)
                elif isinstance(value, list):
                    for v in value:
                        visit(v, pointer + "/*")
            visit(data)
            for pointer, types in sorted(observed.items()):
                matching = [b for b in candidates if pointer == b["pointer"] or pointer.startswith(b["pointer"] + "/")]
                if not matching:
                    # Root registry arrays are storage envelopes for the item-level class.
                    matching = candidates
                binding = max(matching, key=lambda b: len(b["pointer"]))
                node = next(n for n in self.graph["class"] if n["id"] == binding["classId"])
                tail = pointer[len(binding["pointer"]):].strip("/").split("/")[0]
                key = next(k for k, n in self.classes.items() if n["id"] == node["id"])
                attr = next((a["id"] for a in self.effective_attributes(key) if a["name"] == tail.replace("~1", "/").replace("~0", "~")), None)
                fields.append({"file": "HBDS/" + rel, "pointer": pointer, "observedTypes": sorted(types),
                               "classId": node["id"], **({"attributeId": attr} if attr else {}),
                               "scope": "GEO-selected examples; shared registries can also contain other workspace references"})
        return {"inventory": inventory, "fields": fields, "bindings": self.bindings,
                "absentRegistries": [n for n in ("grants",) if not (self.hb / n).exists()],
                "coverage": {"fileClassifications": dict(Counter(i["classification"] for i in inventory)),
                             "mappedFieldPaths": len(fields), "unmappedRelevantFiles": sum(i["classification"] == "unmapped" for i in inventory)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeline-root", type=Path, default=ROOT.parent / "openbexi_timeline")
    args = parser.parse_args()
    builder = Builder(args.timeline_root)
    model, mapping = builder.build()
    if mapping["coverage"]["unmappedRelevantFiles"]:
        raise ValueError("Unmapped GEO files; reconcile the source map before publishing the model.")
    sys.path.insert(0, str(ROOT))
    from hbds_database import DatabaseStore
    from server import validate_model_payload
    store = DatabaseStore(ROOT)
    revision = store.metadata("openbexi_geo.json")["revision"]
    output = store.resolve_model("openbexi_geo.json", require_exists=True)
    # Generated examples describe the inspected source, not active database
    # instances. Schema rebuilds preserve the existing committed collections.
    model["hypergraph"].pop("object", None)
    model["hypergraph"].pop("objectLink", None)
    layout = """const fs=require('fs');(async()=>{const source=fs.readFileSync('js/hbds_layout.js','utf8');const {optimizeModelLayout}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));const p=process.argv[1],d=JSON.parse(fs.readFileSync(p,'utf8'));optimizeModelLayout(d,'grid');d.metadata.layout.algorithm='none';fs.writeFileSync(p,JSON.stringify(d,null,2)+'\\n');})().catch(e=>{console.error(e);process.exit(1)});"""
    with tempfile.TemporaryDirectory(prefix="hbds-geo-candidate-") as temporary:
        candidate = Path(temporary) / "openbexi_geo.json"
        write_json(candidate, model)
        subprocess.run(["node", "-e", layout, str(candidate)], cwd=ROOT, check=True)
        model = json.loads(candidate.read_text(encoding="utf-8"))
    error = validate_model_payload(model)
    if error:
        raise ValueError(error)
    store.save_model("openbexi_geo.json", model, expected_revision=revision)
    write_json(ROOT / "doc/geo/source-map.json", mapping)
    print(json.dumps({"model": str(output), "counts": {k: len(v) for k, v in model["hypergraph"].items()},
                      "attributes": sum(len(c.get("attributes", [])) for c in model["hypergraph"]["class"]),
                      "coverage": mapping["coverage"], "findings": len(builder.issues)}, indent=2))


if __name__ == "__main__":
    main()
