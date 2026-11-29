"""Hand-specified synthetic representation fixture; no production-data seeding."""
import base64
import json
from pathlib import Path


def ref(kind, identity): return {"type":kind,"id":identity}
def virtual(prefix,*parts):
    return prefix+base64.urlsafe_b64encode(json.dumps(parts,separators=(",",":")).encode()).decode().rstrip("=")
def value(domain, **fields): return {"encoding":"hbds-value-v1","domain":domain,**fields}


def fixture():
    nodes=[
        {"id":"C","name":"Concrete","type":"class","attributes":[{"id":"a_group","name":"Grouped","kind":"group"},{"id":"a_leaf","name":"Exact value"}]},
        {"id":"D","name":"Target","type":"class","attributes":[{"id":"a_null","name":"Known null"},{"id":"a_missing","name":"Missing"}]},
        {"id":"N","name":"Nested class","type":"class","attributes":[]},
        {"id":"H","name":"Shared","type":"hyperclass","attributes":[{"id":"h_group","name":"Shared group","kind":"group"},{"id":"h_leaf","name":"Shared leaf"}]},
        {"id":"K","name":"Recipients","type":"hyperclass","attributes":[]},
        {"id":"J","name":"Nested hyperclass","type":"hyperclass","attributes":[]},
    ]
    links=[
        {"id":"L","name":"Composite","sourceClassId":"C","targetClassId":"D","kind":"multilink"},
        {"id":"L1","name":"References","sourceClassId":"C","targetClassId":"D"},
        {"id":"LR","name":"Referenced by","sourceClassId":"D","targetClassId":"C"},
        {"id":"HL","name":"Shared composite","sourceClassId":"H","targetClassId":"K","kind":"multilink"},
        {"id":"HL1","name":"Shared relation","sourceClassId":"H","targetClassId":"K"},
        {"id":"ML","name":"Mixed relation","sourceClassId":"H","targetClassId":"D"},
    ]
    objects=[
        {"id":"O1","classId":"C","attributeValues":[
            {"attributeId":"a_leaf","value":value("integer",value="900719925474099312345678901234567890")},
            {"attributeId":"a_group","value":value("group",members=[{"attribute":ref("classAttribute","a_leaf"),"value":value("integer",value="900719925474099312345678901234567890")}])}]},
        {"id":"O2","classId":"C","attributeValues":[]},
        {"id":"O3","classId":"D","attributeValues":[{"attributeId":"a_null","value":None}]},
    ]
    model={"metadata":{"name":"Full catalog representation fixture","semanticVersion":1},"hypergraph":{
        "class":nodes,"link":links,"object":objects,
        "objectLink":[{"id":"OL","classLinkId":"L1","sourceObjectId":"O1","targetObjectId":"O3"},
                      {"id":"OLR","classLinkId":"LR","sourceObjectId":"O3","targetObjectId":"O1"}],
        "membership":[{"id":"mHC","classId":"C","hyperclassId":"H"},
                      {"id":"mKC","classId":"C","hyperclassId":"K"},
                      {"id":"mKD","classId":"D","hyperclassId":"K"},
                      {"id":"mHJ","classId":"J","hyperclassId":"H"}],"inheritance":[]}}
    entities=[];associations=[]
    def entity(entity_type,identity,**fields): entities.append({"type":entity_type,"id":identity,**fields})
    def edge(identity,role,source,target,**fields):
        associations.append({"id":identity,"role":role,"source":ref(*source),"target":ref(*target),**fields})
    for kind,ids in (("classEmbryon",("EC","ED","EN")),("hyperclassEmbryon",("EH","EK","EJ")),
                     ("prototype",("P","P2")),("structure",("S","S2")),("oStructure",("OS","OS2")),
                     ("relation",("r",)),("property",("p",)),("set",("s",))):
        for identity in ids: entity(kind,identity,name=identity)
    for kind,identity,owner,group in (("attributeEmbryon","EA","EC",True),("attributeEmbryon","EA1","EC",False),
                                    ("hyperattributeEmbryon","EHA","EH",True),("hyperattributeEmbryon","EHA1","EH",False)):
        entity(kind,identity,kind="group" if group else "scalar")
        edge("owner"+identity,"attributeOwner",(kind,identity),("classEmbryon" if kind=="attributeEmbryon" else "hyperclassEmbryon",owner))
    for kind,identity,source,target,group in (("linkEmbryon","EL","EC","ED",True),("linkEmbryon","EL1","EC","ED",False),
                                           ("hyperlinkEmbryon","EHL","EH","EK",True),("hyperlinkEmbryon","EHL1","EH","EK",False)):
        entity(kind,identity,kind="multilink" if group else "binary")
        endpoint="classEmbryon" if kind=="linkEmbryon" else "hyperclassEmbryon"
        edge("source"+identity,"linkSource",(kind,identity),(endpoint,source));edge("target"+identity,"linkTarget",(kind,identity),(endpoint,target))
    for identity,source,target in (("ecEH",("hyperclassEmbryon","EH"),("classEmbryon","EC")),
        ("edEK",("hyperclassEmbryon","EK"),("classEmbryon","ED")),("ecEK",("hyperclassEmbryon","EK"),("classEmbryon","EC")),
        ("ejEH",("hyperclassEmbryon","EH"),("hyperclassEmbryon","EJ")),("enEC",("classEmbryon","EC"),("classEmbryon","EN")),
        ("nC",("class","C"),("class","N"))): edge(identity,"inclusion",source,target)
    for identity,role,source,target in (
        ("gA","attributeComponent",("classAttribute","a_group"),("classAttribute","a_leaf")),
        ("gH","attributeComponent",("hyperattribute","h_group"),("hyperattribute","h_leaf")),
        ("gEA","attributeComponent",("attributeEmbryon","EA"),("attributeEmbryon","EA1")),
        ("gEHA","attributeComponent",("hyperattributeEmbryon","EHA"),("hyperattributeEmbryon","EHA1")),
        ("gOA","attributeComponent",("objectAttribute",virtual("oa:","O1","a_group")),("objectAttribute",virtual("oa:","O1","a_leaf"))),
        ("gL","linkComponent",("classLink","L"),("classLink","L1")),
        ("gHL","linkComponent",("hyperlink","HL"),("hyperlink","HL1")),
        ("gEL","linkComponent",("linkEmbryon","EL"),("linkEmbryon","EL1")),
        ("gEHL","linkComponent",("hyperlinkEmbryon","EHL"),("hyperlinkEmbryon","EHL1"))): edge(identity,role,source,target,position=0)
    for identity,source,target in (("iattrE",("hyperattributeEmbryon","EHA"),("attributeEmbryon","EA")),): edge(identity,"attributeCorrespondence",source,target)
    edge("ilinkE","linkCorrespondence",("hyperlinkEmbryon","EHL"),("linkEmbryon","EL"))
    edge("ilink","linkCorrespondence",("hyperlink","HL"),("classLink","L"))
    for kind,embryon,skeleton,target in (("classEmbryon","EC","class","C"),("attributeEmbryon","EA","classAttribute","a_group"),
        ("linkEmbryon","EL","classLink","L"),("hyperclassEmbryon","EH","hyperclass","H"),
        ("hyperattributeEmbryon","EHA","hyperattribute","h_group"),("hyperlinkEmbryon","EHL","hyperlink","HL")):
        edge("origin"+embryon,"embryonOrigin",(kind,embryon),(skeleton,target))
    for identity,role,source,target in (
        ("pc","prototypeComponent",("prototype","P"),("prototype","P2")),
        ("pec","prototypeEmbryon",("prototype","P"),("classEmbryon","EC")),
        ("peh","prototypeEmbryon",("prototype","P"),("hyperclassEmbryon","EH")),
        ("ps","prototypeStructure",("prototype","P"),("structure","S")),
        ("sc","structureComponent",("structure","S"),("structure","S2")),
        ("smc","structureMember",("structure","S"),("class","C")),
        ("smh","structureMember",("structure","S"),("hyperclass","H")),
        ("smd","structureMember",("structure","S2"),("class","D")),
        ("so","structureOccurrence",("structure","S"),("oStructure","OS")),
        ("so2","structureOccurrence",("structure","S2"),("oStructure","OS2")),
        ("osc","oStructureComponent",("oStructure","OS"),("oStructure","OS2")),
        ("kernel","kernel",("oStructure","OS"),("object","O1")),
        ("kernel2","kernel",("oStructure","OS2"),("object","O3")),
        ("other","componentObject",("oStructure","OS"),("object","O2")),
        ("inverse","inverseRelation",("classLink","L1"),("classLink","LR")),
        ("oinverse","inverseRelation",("objectLink","OL"),("objectLink","OLR"))): edge(identity,role,source,target)
    for concept,identity,targets in (("relation","r",[("classLink","L1"),("hyperlink","HL1"),("linkEmbryon","EL1"),("hyperlinkEmbryon","EHL1"),("mixedLink","ML")]),
        ("property","p",[("classAttribute","a_leaf"),("hyperattribute","h_leaf"),("attributeEmbryon","EA1"),("hyperattributeEmbryon","EHA1")]),
        ("set","s",[("class","C"),("hyperclass","H"),("classEmbryon","EC"),("hyperclassEmbryon","EH")])):
        for target in targets: edge("map"+target[1],"conceptMapping",(concept,identity),target)
    graph={"formatVersion":1,"structureId":"typed_fixture","requiredFeatures":["group-attributes","multilinks","embryon-provenance","prototype-structure","o-structures","concept-mappings","typed-values","class-inclusion","inherited-correspondence"],"entities":entities,"associations":associations}
    values=[value("null",value=None),value("boolean",value=False),value("string",value=""),value("integer",value="-900719925474099312345678901"),
        value("float",value="1.2345678901234567890123456789e-120"),value("rational",numerator="-2",denominator="3"),
        value("complex",real="2.25",imaginary="-0.125"),value("gaussianComplex",real="9007199254740993",imaginary="-9"),
        value("quaternion",components=["1","0","-2.5","0"]),value("octonion",components=["1","0","0","0","0","0","0","-0.1"]),
        value("vector",shape=[2],components=[value("integer",value="0"),value("integer",value="1")]),
        value("matrix",shape=[1,2],components=[value("float",value="0.1"),value("float",value="0.2")]),
        value("tensor",shape=[1,1,1],components=[value("rational",numerator="1",denominator="2")]),
        value("list",items=[value("null",value=None),value("boolean",value=False)]),
        value("group",members=[{"attribute":ref("classAttribute","a_leaf"),"value":value("integer",value="3")}]),
        value("fuzzy",encodingId="fixture.triangular-v1",payload={"minimum":"0.1","mode":"0.2","maximum":"0.3"})]
    return {"model":model,"typedGraph":graph,"typedValues":values,"expected":{
        "objects":["O1","O2","O3"],"objectLinks":["OL","OLR"],"knownNullObject":"O3",
        "missingAttribute":"a_missing","kernel":{"OS":"O1","OS2":"O3"},"otherObjects":{"OS":["O2"]},
        "originPairs":[["EC","C"],["EA","a_group"],["EL","L"],["EH","H"],["EHA","h_group"],["EHL","HL"]],
        "families":{"base":["gA","gOA","gL","inverse","oinverse"],"values":["gA","gOA"],
            "hypercomponents":["gH","gHL"],"bridges":["ilink","nC"],"embryons":["gEA","gEHA","gEL","gEHL","iattrE","ilinkE","enEC"],
            "provenance":["originEC","originEA","originEL","originEH","originEHA","originEHL"],
            "prototypes":["pc","pec","peh"],"structures":["ps","sc","smc","smh"],
            "ostructures":["so","so2","osc","kernel","kernel2","other"],
            "concepts":["mapL1","mapHL1","mapEL1","mapEHL1","mapa_leaf","maph_leaf","mapEA1","mapEHA1","mapC","mapH","mapEC","mapEH"]}}}


if __name__=="__main__":
    Path(__file__).with_name("full_catalog.json").write_text(json.dumps(fixture(),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
