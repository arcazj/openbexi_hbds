"""Regenerate the typed-storage schema and catalog-to-storage capability matrix."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hbds_typed_graph import ENTITY_TYPES, BASE_TYPES, LINK_TYPES, ROLE_PAIRS, FEATURES
from hbds_queries import SIGNATURES

FAMILIES = {"Base functors":"base", "Values and aggregates":"values", "Hypercomponent functors":"hypercomponents",
    "Hypercomponent bridges":"bridges", "Embryon functors":"embryons", "Embryon provenance":"provenance",
    "Prototype functors":"prototypes", "Structure functors":"structures", "O-structure functors":"ostructures",
    "General functors":"concepts"}
ROUTES = {}
def route(names, roles, recipe):
    for name in names.split(): ROUTES[name]=(roles.split(),recipe)

route("ATT ATTOF HATT HATTOF", "attributeOwner", "Navigate declared attribute ownership in the requested direction; filter the exact output TAD kind.")
route("OBJ OBJOF", "objectClass", "Navigate canonical object-to-concrete-class ownership; no hyperclass object copies.")
route("OATT OATTOF", "objectAttributeOwner", "Resolve named on-disk attributes through the collection's complete effective attributeBindings; enumerate stable oa:(objectId,declaringAttributeId) references, including unassigned attributes, and navigate owner inversely.")
route("VATT VATTOF OATTN", "attributeDefinition objectAttributeOwner attributeCorrespondence ordinaryAttributeOrigin", "Resolve object-attribute references to local or ca:(effectiveClassId,originAttributeId) definitions; retain origin kind and reject ambiguous name-only lookups.")
route("EFF EFFOF", "objectLinkDefinition", "Navigate explicit realized link records and their original definition; accepted mixed/hyperlink inputs are an instance-profile extension.")
route("PSC HPSC INI HINI", "linkSource", "Navigate stored source incidence or extract source; reverse query views swap source and target without rewriting stored topology.")
route("NSC HNSC FIN HFIN", "linkTarget", "Navigate stored target incidence or extract target; reverse query views swap source and target without inventing inverse labels.")
route("OPSC OINI", "linkSource", "Navigate explicit object-link source incidence or source endpoint with oriented-view identity.")
route("ONSC OFIN", "linkTarget", "Navigate explicit object-link target incidence or target endpoint with oriented-view identity.")
route("INV HINV OINV", "inverseRelation", "Flip the forward/reverse direction of the same typed link reference; explicit inverse-relation declarations remain separate stored associations.")
route("ACOMP ACOMPOF OACOMP OACOMPOF HACOMP HACOMPOF", "attributeComponent", "Navigate typed immediate grouped-attribute components/parents, preserving member identity and position; optional closure follows the acyclic composition graph.")
route("MLCOMP MLCOMPOF HMLCOMP HMLCOMPOF", "linkComponent", "Navigate composite link components/parents of the same TAD kind; preserve position and each component's declared orientation.")
route("COUPLE OCOUPLE", "linkSource linkTarget", "Intersect outgoing/incoming incidence by endpoint identity; retain distinct parallel links.")
route("PSCR NSCR OPSCR ONSCR", "linkSource linkTarget conceptMapping", "Filter the appropriate directed incidence by explicit relation-concept-to-definition mappings, never by label equality.")
route("OPSCC ONSCC OPSCRC ONSCRC", "linkSource linkTarget objectClass conceptMapping", "Restrict object links by opposite concrete class and, when requested, declared relation concept.")
route("CONT CONTOF HCONT HCONTOF", "inclusion", "Follow one explicit inclusion edge and filter class/hyperclass output kind; ordinary inheritance is not containment.")
route("CONTN", "inclusion", "Traverse all explicit containment depths, including class intermediates; return deduplicated class identities.")
route("INTERS HINTERS", "inclusion", "Compare recursive contained-class identity sets; exclude the hyperclass's trivial intersection with itself.")
route("IATT IATTOF", "attributeCorrespondence inclusion", "Use stable effective class-attribute projections and typed origin correspondence; membership paths never duplicate the authoritative hyperattribute.")
route("ILINK ILINKOF", "linkCorrespondence inclusion linkSource linkTarget", "Use stable cl:(originHyperlinkId,sourceClassId,targetClassId) relationship projections and preserve original hyperlink identity and direction.")
route("PCOMP PCOMPOF", "prototypeComponent", "Navigate explicit immediate prototype composition, independently of similarly named components.")
route("PCOMPEC PCOMPECOF PCOMPEHC PCOMPEHCOF", "prototypeEmbryon", "Navigate prototype/class-embryon or hyperclass-embryon components with exact typed endpoints.")
route("STRUCT PROTO", "prototypeStructure", "Navigate recorded prototype-to-existing-structure origins; this is not a constructor.")
route("SCOMP SCOMPOF", "structureComponent", "Navigate explicit immediate structure composition.")
route("SCOMPC SCOMPCOF SCOMPHC SCOMPHCOF", "structureMember", "Navigate actual classes/hyperclasses of a structure, preserving component kind.")
route("OSTRUCT OSTRUCTOF", "structureOccurrence", "Navigate structure-to-existing-O-structure occurrences.")
route("OSCOMP OSCOMPOF", "oStructureComponent", "Navigate acyclic immediate O-structure composition.")
route("OSKER OSKEROF", "kernel", "Navigate the unique kernel object of each O-structure, preserving object identity.")
route("OSCOMPOBJ OSCOMPOBJOF", "componentObject", "Navigate other component objects; kernel membership is explicitly excluded.")
route("VAL", "attributeDefinition objectAttributeOwner", "Normalize named on-disk attributes using manifest collection attributeBindings and read the canonical value by stable object-attribute identity; absence is missing, present null is known; decode declared typed values losslessly.")
route("CARD", "", "Count complete typed identity sets (including oriented link views) or value source identities, not files, parts, paths, or equal scalar contents.")
route("SIGMA", "attributeDefinition objectAttributeOwner", "Preserve source identities, missing state, units, numeric domains and lexical exact values; aggregation capability remains separate from storage support.")


def schema():
    ref={"type":"object","additionalProperties":False,"required":["type","id"],"properties":{
        "type":{"enum":sorted(ENTITY_TYPES)},"id":{"type":"string","minLength":1},
        "structureId":{"type":"string","minLength":1},"direction":{"enum":["forward","reverse"]}},
        "allOf":[{"if":{"required":["direction"]},"then":{"properties":{"type":{"enum":sorted(LINK_TYPES)}}}}]}
    entity={"type":"object","additionalProperties":False,"required":["type","id"],"properties":{
        "type":{"enum":sorted(ENTITY_TYPES)},"id":{"type":"string","minLength":1},"name":{"type":"string"},
        "native":{"type":"boolean"},"kind":{"enum":["scalar","group","binary","multilink"]}},
        "allOf":[{"if":{"properties":{"type":{"enum":sorted(BASE_TYPES)}}},
                   "then":{"required":["native"],"properties":{"native":{"const":True}}},
                   "else":{"properties":{"native":{"const":False}}}}]}
    pairs=[]
    for role,allowed in sorted(ROLE_PAIRS.items()):
        for source,target in sorted(allowed):
            pairs.append({"properties":{"role":{"const":role},"source":{"properties":{"type":{"const":source}}},"target":{"properties":{"type":{"const":target}}}}})
    association={"type":"object","additionalProperties":False,"required":["id","role","source","target"],
        "properties":{"id":{"type":"string","minLength":1},"role":{"enum":sorted(ROLE_PAIRS)},
            "source":{"$ref":"#/$defs/reference"},"target":{"$ref":"#/$defs/reference"},"position":{"type":"integer","minimum":0}},
        "allOf":[{"oneOf":pairs},{"if":{"properties":{"role":{"enum":["attributeComponent","linkComponent"]}}},
            "then":{"required":["position"]},"else":{"not":{"required":["position"]}}}]}
    integer={"type":"string","pattern":r"^(0|-[1-9][0-9]*|[1-9][0-9]*)$","maxLength":10000}
    decimal={"type":"string","pattern":r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?$","maxLength":10000}
    value_ref={"$ref":"#/$defs/typedValue"}
    domains={"null":{"value":{"type":"null"}},"boolean":{"value":{"type":"boolean"}},"string":{"value":{"type":"string"}},
        "integer":{"value":integer},"float":{"value":decimal},"rational":{"numerator":integer,"denominator":integer},
        "complex":{"real":decimal,"imaginary":decimal},"gaussianComplex":{"real":integer,"imaginary":integer},
        "quaternion":{"components":{"type":"array","minItems":4,"maxItems":4,"items":decimal}},
        "octonion":{"components":{"type":"array","minItems":8,"maxItems":8,"items":decimal}},
        "list":{"items":{"type":"array","items":value_ref}},
        "group":{"members":{"type":"array","items":{"type":"object","additionalProperties":False,"required":["attribute","value"],
            "properties":{"attribute":{"$ref":"#/$defs/reference"},"value":value_ref}}}},
        "fuzzy":{"encodingId":{"type":"string","minLength":1},"payload":{"$ref":"#/$defs/jsonValue"}}}
    for name,rank in (("vector",1),("matrix",2),("tensor",None)):
        shape={"type":"array","minItems":rank or 1,"items":{"type":"integer","minimum":0}}
        if rank: shape["maxItems"]=rank
        domains[name]={"shape":shape,"components":{"type":"array","items":value_ref}}
    variants=[]
    for domain,fields in domains.items():
        variants.append({"type":"object","additionalProperties":False,"required":["encoding","domain",*fields],
            "properties":{"encoding":{"const":"hbds-value-v1"},"domain":{"const":domain},"unit":{"type":"string","minLength":1},**fields}})
    return {"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"hbds-typed-graph-v1.schema.json",
        "title":"HBDS typed persistent graph version 1","description":"Representation contract, not a declaration of executable functor support. Semantic reference/cardinality/cycle checks are enforced by hbds_typed_graph.validate_typed_graph.",
        "type":"object","additionalProperties":False,"required":["formatVersion","entities","associations"],
        "properties":{"formatVersion":{"const":1},"structureId":{"type":"string","minLength":1},
            "requiredFeatures":{"type":"array","uniqueItems":True,"items":{"enum":sorted(FEATURES)}},
            "entities":{"type":"array","items":{"$ref":"#/$defs/entity"}},
            "associations":{"type":"array","items":{"$ref":"#/$defs/association"}}},
        "$defs":{"reference":ref,"entity":entity,"association":association,"typedValue":{"oneOf":variants},
            "jsonValue":{"oneOf":[{"type":["null","boolean","string","number"]},{"type":"array","items":{"$ref":"#/$defs/jsonValue"}},
                {"type":"object","additionalProperties":{"$ref":"#/$defs/jsonValue"}}]}}}


def artifacts():
    from build_hbds_storage_schema import schema as envelope_schema
    catalog_path=ROOT/"js/hbds_functor_catalog.json";source=catalog_path.read_bytes();catalog=json.loads(source)
    entries=[]
    for entry in catalog["functors"]:
        name=entry["name"];family=FAMILIES[entry["group"]]
        if name in ("APROP","LREL"):
            role="attributeCorrespondence" if name=="APROP" else "linkCorrespondence"
            roles,recipe=["conceptMapping",role],"Union direct class-level mappings with correspondences of mapped hypercomponents, deduplicating by typed identity."
        elif entry["group"]=="General functors":
            roles,recipe=["conceptMapping"],"Filter explicit concept-to-TAD mappings by exact output kind; concepts are not additional base TADs and equal labels never infer mapping."
        elif entry["group"]=="Embryon provenance":
            roles,recipe=["embryonOrigin"],"Navigate a recorded one-of-six embryon-to-already-constructed-TAD correspondence; no mutation or name-based origin inference."
        else:
            base=name[1:] if entry["group"]=="Embryon functors" else name
            if base not in ROUTES: raise AssertionError("Unmapped functor "+name)
            roles,recipe=ROUTES[base]
            if base!=name: recipe="Apply the exact six-kind embryon analog. "+recipe
        entries.append({"name":name,"family":entry["group"],"inputTypes":entry["inputTypes"],"outputType":entry["outputType"],
            "sources":entry["sources"],"storageProfile":"hbds-json-storage-v1","requiredRoles":roles,
            "fields":["manifest.structureId","manifest.collections[].attributeBindings","normalizedModel.hypergraph","typedGraph.entities","typedGraph.associations"],
            "projectionRecipe":recipe,"schema":"schemas/hbds-typed-graph-v1.schema.json",
            "fixture":"tests_and_integration/fixtures/hbds_json/typed_graph/full_catalog.json",
            "representation":{"status":"implemented","caseId":"typed.storage."+family,"test":"tests_and_integration/scripts/integration/typed_graph_storage_test.py"},
            "execution":{"profile":"hbds-json-instance-v1","status":"implemented" if name in SIGNATURES else "unsupported",
                "testStatus":"separate-instance-query-suite" if name in SIGNATURES else "not-implemented",
                "limits":"SIGMA executes finite JSON integer/float inputs only; lexical and structured domains are preserved but not evaluated." if name=="SIGMA" else None},
            "unresolvedStorageGaps":[]})
    matrix={"formatVersion":1,"catalogVersion":catalog["contractVersion"],"catalogSha256":hashlib.sha256(source).hexdigest(),
        "canonicalCount":len(entries),"scope":"Storage representation for the supplied 141-name catalog. This matrix does not implement or certify all historical HBDS execution semantics.",
        "representationValidation":"Typed identity, role signatures, ownership, endpoints, composition, origins, kernels and encoded values; canonical base entities remain in registered class/link collections.",
        "executionCounts":{"implementedInstance":sum(e["execution"]["status"]=="implemented" for e in entries),
                           "unsupportedInstance":sum(e["execution"]["status"]=="unsupported" for e in entries)},"functors":entries}
    return {ROOT/"schemas/hbds-typed-graph-v1.schema.json":schema(),
            ROOT/"schemas/hbds-json-storage-v1.schema.json":envelope_schema(),
            ROOT/"tests_and_integration/coverage/functor_storage.json":matrix}


def main():
    for path,payload in artifacts().items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(payload,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        print(path.relative_to(ROOT))


if __name__=="__main__": main()
