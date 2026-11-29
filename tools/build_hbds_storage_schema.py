"""Strict, reproducible schema for the envelopes emitted by DatabaseStore."""


def schema():
    def obj(properties, required=None):
        return {"type":"object","additionalProperties":False,"properties":properties,
                "required":list(properties) if required is None else required}
    def ref(name): return {"$ref":"#/$defs/"+name}
    def array(items): return {"type":"array","items":items}
    identity={"type":"string","minLength":1}
    instance_uuid={"type":"string","pattern":"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"}
    count={"type":"integer","minimum":0}
    positive={"type":"integer","minimum":1}
    relative={"type":"string","minLength":1,"pattern":r"^(?!/)(?!.*(?:^|/)\.\.(?:/|$))(?!.*[:\\]).+$"}
    checksum={"type":"string","pattern":"^[a-f0-9]{64}$"}
    common={"formatVersion":{"const":1},"structureId":identity,"collectionId":identity}
    owner={"classId":identity,"hyperclassId":identity,"classLinkId":identity}
    definitions={}
    definitions["jsonValue"]={"oneOf":[{"type":["null","boolean","string","number"]},
        array(ref("jsonValue")),{"type":"object","additionalProperties":ref("jsonValue")}]}
    definitions["attributeValue"]=obj({"attributeId":identity,"value":ref("jsonValue")})
    object_fields={"id":identity,"classId":identity,"name":{"type":"string"},
        "isPrototype":{"type":"boolean"},"prototypeId":identity,
        "overrides":{"type":"object","additionalProperties":ref("jsonValue")}}
    definitions["legacyObject"]=obj({**object_fields,"attributeValues":array(ref("attributeValue"))},["id","classId"])
    definitions["namedObject"]=obj({**object_fields,
        "attributes":{"type":"object","additionalProperties":ref("jsonValue")}},["id","attributes"])
    definitions["object"]={"oneOf":[ref("legacyObject"),ref("namedObject")]}
    definitions["attributeBindings"]={"type":"object","propertyNames":{"minLength":1},"additionalProperties":identity}
    definitions["objectLink"]=obj({"id":identity,"classLinkId":identity,
        "sourceObjectId":identity,"targetObjectId":identity})
    definitions["minimalObject"]=obj({"id":instance_uuid,
        "attributes":{"type":"object","additionalProperties":ref("jsonValue")}})
    definitions["minimalObjectLink"]=obj({"id":instance_uuid,"sourceObjectId":instance_uuid,"targetObjectId":instance_uuid})
    definitions["minimalCollection"]={"oneOf":[obj({key:array(record)}) for key,record in
        (("objects",ref("minimalObject")),("objectLinks",ref("minimalObjectLink")),("objectIds",instance_uuid))]}
    definitions["minimalEntry"]=obj({"partsIndex":relative})
    file_properties={"path":relative,"codec":{"enum":["none","gzip"]},"storedBytes":count,
        "decodedBytes":count,"storedSha256":checksum,"decodedSha256":checksum,"maxDecodedBytes":positive}
    definitions["file"]=obj(file_properties)
    definitions["partReference"]=obj({**file_properties,"partId":identity,"count":count,
        "firstId":{"type":["string","null"]},"lastId":{"type":["string","null"]},"oversize":{"type":"boolean"}})
    policy={"targetPartBytes":positive,"targetPartObjects":positive,
        "compression":{"enum":["none","gzip","auto"]},"compressionMinBytes":count,
        "compressionMinSaving":{"type":"number","minimum":0,"exclusiveMaximum":1},
        "gzipLevel":{"type":"integer","minimum":0,"maximum":9},"maxDecodedPartBytes":positive}
    definitions["policy"]=obj(policy)
    spec_properties={"id":identity,"kind":{"enum":["object","objectLink","hyperclassView"]},
        "entryPath":relative,"recordKey":{"enum":["objects","objectLinks","objectIds"]},
        **owner,"sourceClassId":identity,"targetClassId":identity,"count":count,
        "data":ref("file"),"entryData":ref("file"),"nextPartNumber":positive,
        "recordEncoding":{"const":"named-attributes-v1"},"attributeBindings":ref("attributeBindings"),
        "fileFormat":{"const":"minimal-collections-v1"},"storageMode":{"enum":["inline","sharded"]}}
    definitions["collectionReference"]=obj(spec_properties,["id","kind","entryPath","recordKey","count","data"])
    definitions["collectionReference"]["oneOf"]=[
        {"required":["classId"],"properties":{"kind":{"const":"object"},"recordKey":{"const":"objects"}},
         "not":{"anyOf":[{"required":[key]} for key in ("hyperclassId","classLinkId","sourceClassId","targetClassId")]}},
        {"required":["hyperclassId"],"properties":{"kind":{"const":"hyperclassView"},"recordKey":{"const":"objectIds"}},
         "not":{"anyOf":[{"required":[key]} for key in ("classId","classLinkId","sourceClassId","targetClassId")]}},
        {"required":["classLinkId","sourceClassId","targetClassId"],"properties":{"kind":{"const":"objectLink"},"recordKey":{"const":"objectLinks"}},
         "not":{"anyOf":[{"required":[key]} for key in ("classId","hyperclassId")]}}]
    definitions["collectionReference"]["dependentRequired"]={
        "recordEncoding":["attributeBindings"],"attributeBindings":["recordEncoding"],
        "fileFormat":["storageMode","entryData"],"storageMode":["fileFormat"]}
    definitions["collectionReference"]["allOf"]=[{"if":{"required":["recordEncoding"]},
        "then":{"properties":{"kind":{"const":"object"}}}}]
    definitions["manifest"]=obj({"formatVersion":{"const":1},"structureId":identity,
        "generation":{"type":"string","pattern":"^g[0-9]{8,}-[a-f0-9]{8}$"},"generationNumber":positive,
        "committedAt":{"type":"string","format":"date-time"},"collections":array(ref("collectionReference")),
        "counts":obj({"objects":count,"objectLinks":count,"attributeValues":count}),"storagePolicy":ref("policy"),
        "queryProfile":{"const":"hbds-json-instance-v1"},
        "requiredFeatures":{"type":"array","uniqueItems":True,"items":{"enum":["semantic-v1","typed-graph-v1","named-attributes-v1","minimal-collections-v1","embedded-schema-v1","typed-classification-v1"]}},
        "metamodel":ref("file"),"schemaMap":ref("file"),"typedGraph":ref("file")},
        ["formatVersion","structureId","generation","generationNumber","committedAt","collections","counts",
         "storagePolicy","queryProfile","metamodel","typedGraph"])
    definitions["manifest"]["allOf"]=[{
        "if":{"required":["requiredFeatures"],"properties":{"requiredFeatures":{"contains":{"const":"embedded-schema-v1"}}}},
        "then":{"not":{"required":["schemaMap"]}},"else":{"required":["schemaMap"]}}]
    definitions["registryEntry"]=obj({"id":identity,"name":{"type":"string","pattern":"^[A-Za-z0-9_-]+\\.json$"},
        "label":{"type":"string"},"value":relative,"metamodelPath":relative,"manifestPath":relative})
    definitions["registry"]=obj({"formatVersion":{"const":1},"models":array(ref("registryEntry")),
        "retired":{"type":"array","uniqueItems":True,"items":identity}})
    definitions["inlineCollection"]={"oneOf":[]}
    for kind,key,owner_key,record in (("object","objects","classId",ref("object")),
            ("objectLink","objectLinks","classLinkId",ref("objectLink")),
            ("hyperclassView","objectIds","hyperclassId",identity)):
        definitions["inlineCollection"]["oneOf"].append(obj({**common,"kind":{"const":kind+"Collection"},
            "storageMode":{"const":"inline"},owner_key:identity,key:array(record)}))
    definitions["collectionEntry"]=obj({**common,**owner,"kind":{"const":"objectCollectionEntry"},
        "storageMode":{"const":"sharded"},"manifestCollection":identity},
        [*common,"kind","storageMode","manifestCollection"])
    definitions["collectionIndex"]=obj({**common,**owner,"kind":{"const":"objectCollectionIndex"},
        "storageMode":{"const":"sharded"},"storageRevision":identity,"policy":ref("policy"),
        "count":count,"parts":array(ref("partReference"))},
        [*common,"kind","storageMode","storageRevision","policy","count","parts"])
    definitions["collectionPart"]=obj({**common,**owner,"partId":identity,
        "records":array({"oneOf":[ref("object"),ref("objectLink"),identity]})},[*common,"partId","records"])
    for name in ("collectionEntry","collectionIndex","collectionPart"):
        definitions[name]["oneOf"]=[{"required":[field],"not":{"anyOf":[{"required":[other]} for other in owner if other!=field]}} for field in owner]
    definitions["schemaMap"]=obj({"formatVersion":{"const":1},
        "attributes":array(obj({"id":identity,"ownerId":identity,"name":{"type":"string"},"ordinal":positive,
                                 "sourcePointer":{"type":"string","pattern":"^/hypergraph/class/[0-9]+/attributes/[0-9]+$"}})),
        "membership":array(obj({"id":identity,"classId":identity,"hyperclassId":identity})),
        "inheritance":array(obj({"id":identity,"subClassId":identity,"superClassId":identity}))})
    return {"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"hbds-json-storage-v1.schema.json",
        "title":"HBDS JSON database envelopes version 1",
        "description":"One authoritative manifest selects immutable collections. New metamodels contain permanent attribute IDs and explicit membership/inheritance (embedded-schema-v1); schemaMap is accepted only for legacy reads. Named object attributes bind to effective declaration IDs in the manifest collection specification. Cross-file bindings, IDs, checksums, limits, revision consistency and types require DatabaseStore validation. The typed graph has its own schema.",
        "oneOf":[ref(name) for name in ("registry","manifest","inlineCollection","collectionEntry","collectionIndex","collectionPart","schemaMap","minimalCollection","minimalEntry")],
        "$defs":definitions}
