"""Exercise the registered Mail structure, or print a public query with --show FUNCTOR."""
import argparse
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests_and_integration/scripts/packaging")]
from case_support import Cases
from hbds_database import DatabaseStore, MAIL
from hbds_typed_graph import virtual_id


@dataclass(frozen=True)
class Example:
    query: dict
    witness: object
    reverse: bool = False
    expected: list = None


def ref(kind, identity):
    return {"type": kind, "id": identity}


def step(functor, **params):
    return {"functor": functor, "params": params}


def plan(start, *steps):
    return {"input": {"type": start["type"], "items": [start]}, "steps": list(steps)}


def examples():
    """Named operands and facts specified independently of the workspace evaluator."""
    historical = json.loads((ROOT / "tests_and_integration/fixtures/hbds_json" / MAIL /
                             "expanded.json").read_text(encoding="utf-8"))
    prefix = "hyperclass_mail_carrier_with_links_"
    assignment, person, mail, letter, package, party, organization, office = [
        prefix + str(i) for i in range(1, 9)]
    first_letter = historical["objects"]["letter_001"]["id"]
    first_package = historical["objects"]["package_001"]["id"]
    alex = historical["objects"]["person_001"]["id"]
    sender = historical["objects"]["carrier_001"]["id"]
    draft = historical["objects"]["letter_003"]["id"]
    receipt = historical["links"]["receives_001"]["id"]
    receives = prefix + "link_3_to_2_002"
    concrete_receipt = virtual_id("cl:", receives, letter, person)
    addressing, originator = "link:addressing", "link:originator"
    letter_addressing = virtual_id("cl:", addressing, letter, person)
    letter_originator = virtual_id("cl:", originator, letter, person)
    dates, sent = mail + "_attr_008", mail + "_attr_002"
    weight = mail + "_attr_005"
    letter_dates, letter_sent = (virtual_id("ca:", letter, attr) for attr in (dates, sent))
    item_dates, item_sent, item_weight = (
        virtual_id("oa:", first_letter, attr) for attr in (dates, sent, weight))
    result = {}

    def case(name, source, target, reverse=False, **params):
        if name in result:
            raise ValueError("Duplicate Mail exercise " + name)
        result[name] = Example(plan(source, step(name, **params)), target, reverse)

    # Each row is an independently named fact. Verify both navigation directions.
    for direct, inverse, left_kind, left, right_kind, right in [
        ("ATT", "ATTOF", "class", letter, "classAttribute", letter_sent),
        ("HATT", "HATTOF", "hyperclass", mail, "hyperattribute", weight),
        ("OBJ", "OBJOF", "class", letter, "object", first_letter),
        ("OATT", "OATTOF", "object", first_letter, "objectAttribute", item_sent),
        ("VATT", "VATTOF", "classAttribute", letter_sent, "objectAttribute", item_sent),
        ("EFF", "EFFOF", "classLink", concrete_receipt, "objectLink", receipt),
        ("PSC", "INI", "class", letter, "classLink", concrete_receipt),
        ("NSC", "FIN", "class", person, "classLink", concrete_receipt),
        ("OPSC", "OINI", "object", first_letter, "objectLink", receipt),
        ("ONSC", "OFIN", "object", alex, "objectLink", receipt),
        ("HPSC", "HINI", "hyperclass", mail, "hyperlink", originator),
        ("HNSC", "HFIN", "hyperclass", party, "hyperlink", originator),
        ("EPSC", "EINI", "classEmbryon", "embryon:letter", "linkEmbryon", "embryon:letter-originator"),
        ("ENSC", "EFIN", "classEmbryon", "embryon:person", "linkEmbryon", "embryon:letter-originator"),
        ("EHPSC", "EHINI", "hyperclassEmbryon", "embryon:mail", "hyperlinkEmbryon", "embryon:mail-originator"),
        ("EHNSC", "EHFIN", "hyperclassEmbryon", "embryon:party", "hyperlinkEmbryon", "embryon:mail-originator"),
        ("EATT", "EATTOF", "classEmbryon", "embryon:letter", "attributeEmbryon", "embryon:letter-sent"),
        ("EHATT", "EHATTOF", "hyperclassEmbryon", "embryon:mail", "hyperattributeEmbryon", "embryon:mail-sent"),
        ("CONT", "CONTOF", "hyperclass", party, "class", person),
        ("HCONT", "HCONTOF", "hyperclass", party, "hyperclass", organization),
        ("ECONT", "ECONTOF", "hyperclassEmbryon", "embryon:party", "classEmbryon", "embryon:person"),
        ("EHCONT", "EHCONTOF", "hyperclassEmbryon", "embryon:party", "hyperclassEmbryon", "embryon:organization"),
        ("ACOMP", "ACOMPOF", "classAttribute", letter_dates, "classAttribute", letter_sent),
        ("OACOMP", "OACOMPOF", "objectAttribute", item_dates, "objectAttribute", item_sent),
        ("HACOMP", "HACOMPOF", "hyperattribute", dates, "hyperattribute", sent),
        ("EACOMP", "EACOMPOF", "attributeEmbryon", "embryon:letter-dates", "attributeEmbryon", "embryon:letter-sent"),
        ("EHACOMP", "EHACOMPOF", "hyperattributeEmbryon", "embryon:mail-dates", "hyperattributeEmbryon", "embryon:mail-sent"),
        ("MLCOMP", "MLCOMPOF", "classLink", letter_addressing, "classLink", letter_originator),
        ("HMLCOMP", "HMLCOMPOF", "hyperlink", addressing, "hyperlink", originator),
        ("EMLCOMP", "EMLCOMPOF", "linkEmbryon", "embryon:letter-addressing", "linkEmbryon", "embryon:letter-originator"),
        ("EHMLCOMP", "EHMLCOMPOF", "hyperlinkEmbryon", "embryon:mail-addressing", "hyperlinkEmbryon", "embryon:mail-originator"),
        ("IATT", "IATTOF", "hyperattribute", sent, "classAttribute", letter_sent),
        ("EIATT", "EIATTOF", "hyperattributeEmbryon", "embryon:mail-sent", "attributeEmbryon", "embryon:letter-sent"),
        ("ILINK", "ILINKOF", "hyperlink", originator, "classLink", letter_originator),
        ("EILINK", "EILINKOF", "hyperlinkEmbryon", "embryon:mail-originator", "linkEmbryon", "embryon:letter-originator"),
        ("EAG", "EAGOF", "attributeEmbryon", "embryon:letter-dates", "classAttribute", letter_dates),
        ("ECG", "ECGOF", "classEmbryon", "embryon:letter", "class", letter),
        ("ELG", "ELGOF", "linkEmbryon", "embryon:letter-addressing", "classLink", letter_addressing),
        ("EHAG", "EHAGOF", "hyperattributeEmbryon", "embryon:mail-dates", "hyperattribute", dates),
        ("EHCG", "EHCGOF", "hyperclassEmbryon", "embryon:mail", "hyperclass", mail),
        ("EHLG", "EHLGOF", "hyperlinkEmbryon", "embryon:mail-addressing", "hyperlink", addressing),
        ("PCOMP", "PCOMPOF", "prototype", "prototype:dispatch", "prototype", "prototype:addressing"),
        ("PCOMPEC", "PCOMPECOF", "prototype", "prototype:dispatch", "classEmbryon", "embryon:letter"),
        ("PCOMPEHC", "PCOMPEHCOF", "prototype", "prototype:dispatch", "hyperclassEmbryon", "embryon:mail"),
        ("STRUCT", "PROTO", "prototype", "prototype:dispatch", "structure", "structure:dispatch"),
        ("SCOMP", "SCOMPOF", "structure", "structure:dispatch", "structure", "structure:addressing"),
        ("SCOMPC", "SCOMPCOF", "structure", "structure:dispatch", "class", letter),
        ("SCOMPHC", "SCOMPHCOF", "structure", "structure:dispatch", "hyperclass", mail),
        ("OSTRUCT", "OSTRUCTOF", "structure", "structure:dispatch", "oStructure", "occurrence:dispatch"),
        ("OSCOMP", "OSCOMPOF", "oStructure", "occurrence:dispatch", "oStructure", "occurrence:addressing"),
        ("OSKER", "OSKEROF", "oStructure", "occurrence:dispatch", "object", first_letter),
        ("OSCOMPOBJ", "OSCOMPOBJOF", "oStructure", "occurrence:dispatch", "object", sender),
    ]:
        case(direct, ref(left_kind, left), ref(right_kind, right))
        case(inverse, ref(right_kind, right), ref(left_kind, left))

    for name, kind, source, output, target in [
        ("CONTN", "hyperclass", party, "class", office),
        ("INTERS", "hyperclass", party, "class", office),
        ("HINTERS", "hyperclass", party, "hyperclass", organization),
        ("ECONTN", "hyperclassEmbryon", "embryon:party", "classEmbryon", "embryon:post-office"),
        ("EINTERS", "hyperclassEmbryon", "embryon:party", "classEmbryon", "embryon:post-office"),
        ("EHINTERS", "hyperclassEmbryon", "embryon:party", "hyperclassEmbryon", "embryon:organization"),
        ("LREL", "relation", "relation:originator", "classLink", letter_originator),
        ("HLREL", "relation", "relation:originator", "hyperlink", originator),
        ("ELREL", "relation", "relation:originator", "linkEmbryon", "embryon:letter-originator"),
        ("EHLREL", "relation", "relation:originator", "hyperlinkEmbryon", "embryon:mail-originator"),
        ("APROP", "property", "property:sent-date", "classAttribute", letter_sent),
        ("HAPROP", "property", "property:sent-date", "hyperattribute", sent),
        ("EAPROP", "property", "property:sent-date", "attributeEmbryon", "embryon:letter-sent"),
        ("EHAPROP", "property", "property:sent-date", "hyperattributeEmbryon", "embryon:mail-sent"),
        ("CENS", "set", "set:mail", "class", letter),
        ("HCENS", "set", "set:mail", "hyperclass", mail),
        ("ECENS", "set", "set:mail", "classEmbryon", "embryon:letter"),
        ("EHCENS", "set", "set:mail", "hyperclassEmbryon", "embryon:mail"),
        ("app.outgoingMixed", "class", assignment, "mixedLink", prefix + "link_1_to_3_001"),
        ("app.incomingMixed", "class", person, "mixedLink", receives),
        ("app.sourceClass", "mixedLink", prefix + "link_1_to_3_001", "class", assignment),
        ("app.targetClass", "mixedLink", receives, "class", person),
        ("app.sourceHyperclass", "mixedLink", receives, "hyperclass", mail),
        ("app.targetHyperclass", "mixedLink", prefix + "link_1_to_3_001", "hyperclass", mail),
        ("app.mixedDefinition", "objectLink", receipt, "mixedLink", receives),
        ("app.mixedRealizations", "mixedLink", receives, "objectLink", receipt),
        ("app.effectiveClassAttributes", "class", letter, "classAttribute", letter + "_attr_001"),
        ("app.effectiveHyperattributes", "class", letter, "hyperattribute", weight),
        ("app.effectiveClassLinks", "class", assignment, "classLink", "link:held-by"),
        ("app.effectiveHyperlinks", "class", letter, "hyperlink", originator),
        ("app.effectiveMixedLinks", "class", letter, "mixedLink", receives),
    ]:
        case(name, ref(kind, source), ref(output, target))

    for name, kind, identity in [
        ("INV", "classLink", concrete_receipt), ("OINV", "objectLink", receipt),
        ("HINV", "hyperlink", originator), ("EINV", "linkEmbryon", "embryon:letter-originator"),
        ("EHINV", "hyperlinkEmbryon", "embryon:mail-originator")
    ]:
        case(name, ref(kind, identity), ref(kind, identity), reverse=True)

    relation = ref("relation", "relation:receives")
    for name, start, target, endpoint in [
        ("PSCR", ref("class", letter), ref("classLink", concrete_receipt), None),
        ("NSCR", ref("class", person), ref("classLink", concrete_receipt), None),
        ("OPSCR", ref("object", first_letter), ref("objectLink", receipt), None),
        ("ONSCR", ref("object", alex), ref("objectLink", receipt), None),
        ("OPSCRC", ref("object", first_letter), ref("objectLink", receipt), ref("class", person)),
        ("ONSCRC", ref("object", alex), ref("objectLink", receipt), ref("class", letter)),
        ("OPSCC", ref("object", first_letter), ref("objectLink", receipt), ref("class", person)),
        ("ONSCC", ref("object", alex), ref("objectLink", receipt), ref("class", letter)),
    ]:
        params = {"relation": relation} if "R" in name else {}
        if endpoint:
            params["endpoint"] = endpoint
        case(name, start, target, **params)
    case("COUPLE", ref("class", assignment),
         ref("classLink", virtual_id("cl:", prefix + "link_1_to_3_001", assignment, letter)), endpoint=ref("class", letter))
    case("OCOUPLE", ref("object", first_letter), ref("objectLink", receipt), endpoint=ref("object", alex))
    case("OATTN", ref("object", first_letter), ref("objectAttribute", item_weight), attribute=ref("hyperattribute", weight))
    case("app.withoutOutgoingRelation", ref("object", draft), ref("object", draft), relation=relation)
    result["CARD"] = Example(plan(ref("hyperclass", mail), step("CONT"), step("OBJ"), step("CARD")), 300)
    result["VAL"] = Example(plan(ref("objectAttribute", item_weight), step("VAL")),
                            {"source": ref("objectAttribute", item_weight), "state": "known", "value": 0.02})
    weights = {"type": "objectAttribute", "items": [ref("objectAttribute", item_weight),
               ref("objectAttribute", virtual_id("oa:", first_package, weight))]}
    result["SIGMA"] = Example({"input": weights, "steps": [step("VAL"), step("SIGMA")]}, "1.22")
    projected_dates = [dict(ref("classAttribute", virtual_id("ca:", c, sent)),classId=c,declaringClassId=mail)
                       for c in (letter, package)]
    projected_links = [dict(ref("classLink", virtual_id("cl:", originator, c, to)),
                            source=ref("class",c),target=ref("class",to))
                       for c in (letter, package) for to in (person, office)]
    date_members = (sent, mail + "_attr_003")
    link_members = (originator, "link:addressee")
    for name, expected in {
        "IATT": projected_dates, "APROP": projected_dates, "ILINK": projected_links, "LREL": projected_links,
        "IATTOF": [ref("hyperattribute",sent)], "HAPROP": [ref("hyperattribute",sent)],
        "ILINKOF": [ref("hyperlink",originator)], "HLREL": [ref("hyperlink",originator)],
        "ACOMP": [ref("classAttribute",virtual_id("ca:",letter,a)) for a in date_members],
        "HACOMP": [ref("hyperattribute",a) for a in date_members],
        "MLCOMP": [ref("classLink",virtual_id("cl:",r,letter,person)) for r in link_members],
        "HMLCOMP": [ref("hyperlink",r) for r in link_members],
    }.items():
        result[name] = replace(result[name], expected=expected)
    return result


def verify(store, revision, name, exercise, output):
    request = {"workspace": "execute", "expectedRevision": revision, "size": 1 if exercise.expected else 200, **exercise.query}
    page = store.query(MAIL, request)
    assert page["type"] == output and page["revision"] == revision, (name, page.get("type"))
    expected = exercise.witness
    if output == "scalar":
        assert page["value"] == expected, (name, page["value"], expected)
    elif output == "values":
        assert page["items"] == [expected] and page["total"] == 1, (name, page["items"])
    else:
        rows = page["items"][:]
        while len(rows) < page["total"]:
            more = store.query(MAIL, {**request, "offset": len(rows)})
            assert more["revision"] == revision and more["items"] and more["total"] == page["total"]
            rows.extend(more["items"])
        actual = [(r["type"], r["id"], r.get("direction", "forward")) for r in rows]
        assert len(actual) == len(set(actual)) == page["total"] and all(t == output for t, _, _ in actual)
        witness = (expected["type"], expected["id"], "reverse" if exercise.reverse else "forward")
        assert witness in actual, (name, witness, actual[:8])
        if exercise.expected is not None:
            wanted = [(r["type"], r["id"], r.get("direction","forward")) for r in exercise.expected]
            assert sorted(actual)==sorted(wanted), (name, wanted, actual)
            by_key=dict(zip(actual,rows))
            for identity, fact in zip(wanted,exercise.expected):
                assert all(by_key[identity].get(k)==v for k,v in fact.items()), (name, fact, by_key[identity])
        if exercise.reverse:
            assert actual == [witness]
    return {"functors": [name], "expectedWitness": expected, **({"expectedSet":exercise.expected} if exercise.expected else {})}


def role_overlap(db, revision):
    """A carrier receives mail using the same personal identity in a disposable snapshot."""
    snap = db.load_snapshot(MAIL)
    assert snap["metadata"]["revision"] == revision
    graph = snap["model"]["hypergraph"]
    history = json.loads((ROOT / "tests_and_integration/fixtures/hbds_json" / MAIL /
                          "expanded.json").read_text(encoding="utf-8"))["objects"]
    letter, assignment = (history[key]["id"] for key in ("letter_001", "carrier_001"))
    holders = json.loads((ROOT / "scripts/mail_reference_ids.json").read_text(encoding="utf-8"))["assignments"]
    holder = holders[assignment]["person"]
    receipt = "hyperclass_mail_carrier_with_links_link_3_to_2_002"
    event = {"id": str(uuid.uuid4()), "sourceObjectId": letter, "targetObjectId": holder, "classLinkId": receipt}
    incoming = plan(ref("object", holder), step("ONSCR", relation=ref("relation", "relation:receives")), step("OINI"))
    existing = db.query(MAIL, {"workspace": "execute", "expectedRevision": revision, **incoming})
    assert existing["total"] == 0, "The example holder now receives mail. Review the historical control."
    with tempfile.TemporaryDirectory(prefix="hbds-mail-identity-") as tmp:
        copy = DatabaseStore(tmp)
        copy.save_snapshot(MAIL, snap["rawModel"], graph["object"], [*graph["objectLink"], event],
                           typed_graph=snap["typedGraph"], minimal_collections=True)
        def ids(request):
            return {r["id"] for r in copy.query(MAIL, {"workspace": "execute", **request})["items"]}
        assert ids(incoming) == {letter}
        outgoing = plan(ref("object", assignment), step("OPSCR", relation=ref("classLink", "link:held-by")), step("OFIN"))
        assert ids(outgoing) == {holder}
        assert ids({**outgoing, "steps": outgoing["steps"] + incoming["steps"]}) == {letter}
        assert copy.load_snapshot(MAIL)["manifest"]["counts"]["objects"] == snap["manifest"]["counts"]["objects"]
    assert db.metadata(MAIL)["revision"] == revision


def result_chains(db, revision):
    p = "hyperclass_mail_carrier_with_links_"
    mail, letter, person, assignment = (p + str(i) for i in (3, 4, 2, 1))
    def ids(source, *steps):
        answer = db.query(MAIL, {"workspace": "execute", "expectedRevision": revision, "size": 200,
                                 **plan(source, *steps)})
        assert len(answer["items"]) == answer["total"]
        return {r["id"] for r in answer["items"]}
    sent, received = mail + "_attr_002", mail + "_attr_003"
    group = virtual_id("ca:", letter, mail + "_attr_008")
    assert ids(ref("classAttribute", group), step("ACOMP"), step("IATTOF")) == {sent, received}
    addressing = virtual_id("cl:", "link:addressing", letter, person)
    assert ids(ref("classLink", addressing), step("MLCOMP"), step("ILINKOF")) == {"link:originator", "link:addressee"}
    assert ids(ref("class", letter), step("COUPLE", endpoint=ref("class", assignment))) == set()
    sends = p + "link_1_to_3_001"
    projected = virtual_id("cl:", sends, assignment, letter)
    assert ids(ref("class", assignment), step("COUPLE", endpoint=ref("class", letter))) == {projected}
    links = ids(ref("classLink", projected), step("EFF"))
    assert len(links) == 170
    assert ids(ref("classLink", projected), step("EFF"), step("EFFOF")) == {projected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", metavar="FUNCTOR", help="print this exercise as a revision-pinned JSON request")
    parser.add_argument("--list", action="store_true", help="list the exercise names")
    parser.add_argument("--write-player-examples", action="store_true", help="refresh the worked examples shipped with the Tests view")
    args = parser.parse_args()
    exercises = examples()
    player_path = ROOT / "js/hbds_mail_functor_examples.json"
    recipes = {name: {k:v for k,v in asdict(case).items() if v is not None} for name, case in exercises.items()}
    if args.write_player_examples:
        lines = [json.dumps(name) + ": " + json.dumps(recipe, ensure_ascii=False, separators=(",", ":"))
                 for name, recipe in sorted(recipes.items())]
        player_path.write_text("{\n  " + ",\n  ".join(lines) + "\n}\n", encoding="utf-8")
        return 0
    assert json.loads(player_path.read_text(encoding="utf-8")) == recipes, "Refresh the Mail player examples"
    if args.list:
        print("\n".join(sorted(exercises)))
        return 0
    db = DatabaseStore(ROOT)
    revision = db.metadata(MAIL)["revision"]
    if args.show:
        if args.show not in exercises:
            parser.error("Choose a functor from --list")
        print(json.dumps({"workspace": "execute", "expectedRevision": revision, **exercises[args.show].query}, indent=2))
        return 0
    canonical = json.loads((ROOT / "js/hbds_functor_catalog.json").read_text(encoding="utf-8"))["functors"]
    info = db.query(MAIL, {"workspace": "info", "expectedRevision": revision})
    outputs = {entry["name"]: entry["outputType"] for entry in [*canonical, *info["extensions"]]}
    assert set(exercises) == set(outputs) == set(info["functors"]), set(exercises) ^ set(outputs)
    cases = Cases("registered-mail")
    for name, exercise in exercises.items():
        cases.run("mail.functor." + name, lambda: verify(db, revision, name, exercise, outputs[name]))
    cases.run("mail.identity.overlapping_roles", lambda: role_overlap(db, revision))
    cases.run("mail.structure.inherited_chains", lambda: result_chains(db, revision))
    return cases.finish()


if __name__ == "__main__":
    raise SystemExit(main())
