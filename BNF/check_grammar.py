"""Exercise a generated ANTLR Python parser against the OpenBEXI language contract."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener
from check_formal_bnf import accepts, read_productions

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# Each pair supplies the create operands and an update appropriate to the kind.
# Referenced bindings stand for entities in the surrounding scratch request.
EDIT_CASES = {
    "class": ('"Depot"', 'name = "Distribution depot"'),
    "classAttribute": ('"Depot"."Loading bays" SET type = "number"', 'description = "Usable bays"'),
    "classLink": ('"Depot" "serves" "Route"', 'name = "dispatches to"'),
    "object": ('SET objectClass = $depot', 'name = "North Quay"'),
    "objectAttribute": ('"North Quay"["Depot"]."Loading bays" SET value = 3', 'value = 4'),
    "objectLink": ('SET linkSource = $north, linkTarget = $route, objectLinkDefinition = $serves', 'linkTarget = $otherRoute'),
    "hyperclass": ('"Facility"', 'name = "Dispatch facility"'),
    "hyperattribute": ('HYPER "Facility"."Location" SET type = "string"', 'description = "Locality"'),
    "hyperlink": ('HYPER "Facility" "supplies" HYPER "Service"', 'name = "provides"'),
    "classEmbryon": ('"Depot pattern" SET embryonOrigin = [$depot]', 'name = "Regional depot pattern"'),
    "attributeEmbryon": ('SET attributeOwner = $depotPattern', 'embryonOrigin = [$bays]'),
    "linkEmbryon": ('SET linkSource = $depotPattern, linkTarget = $routePattern', 'embryonOrigin = [$serves]'),
    "hyperclassEmbryon": ('"Facility pattern"', 'embryonOrigin = [$facility]'),
    "hyperattributeEmbryon": ('SET attributeOwner = $facilityPattern', 'embryonOrigin = [$location]'),
    "hyperlinkEmbryon": ('SET linkSource = $facilityPattern, linkTarget = $servicePattern', 'embryonOrigin = [$supplies]'),
    "prototype": ('"Dispatch family" SET prototypeEmbryon = [$depotPattern]', 'prototypeStructure = [$plan]'),
    "structure": ('"Dispatch plan" SET structureMember = [$depot]', 'structureOccurrence = [$shift]'),
    "oStructure": ('"Night shift" SET kernel = $north', 'componentObject = [$route]'),
    "mixedLink": ('"Depot" "offers" HYPER "Service"', 'name = "provides"'),
    "relation": ('"Service relation"', 'conceptMapping = [$serves]'),
    "property": ('"Capacity property"', 'conceptMapping = [$bays]'),
    "set": ('"Dispatch facilities"', 'conceptMapping = [$facility]'),
}

ASSOCIATIONS = (
    ("classAttribute", "AC_ASS", "CA_ASS"), ("classLink", "LC_ASS", "CL_ASS"),
    ("objectAttribute", "aO_ASS", "Oa_ASS"), ("objectLink", "lO_ASS", "Ol_ASS"),
    ("object", "OC_ASS", "CO_ASS"), ("object", "OHC_ASS", "HCO_ASS"),
    ("class", "CHC_ASS", "HCC_ASS"),
)

FUNCTOR_ARGS = {
    "COUPLE": '("Route")', "OCOUPLE": '($route)',
    "PSCR": '("serves")', "NSCR": '("serves")', "OPSCR": '("serves")', "ONSCR": '("serves")',
    "OPSCC": '("Route")', "ONSCC": '("Depot")', "OPSCRC": '("serves", "Route")',
    "ONSCRC": '("serves", "Depot")', "OATTN": '("Loading bays")',
}


def worked_examples(source):
    headers = list(re.finditer(r"^[ \t]*--[ \t]+@example[ \t]+([a-z0-9-]+)[ \t]*$", source, re.M))
    for i, header in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(source)
        entry = source[header.end():end]
        meta = re.match(r"\n[ \t]*-- @title [^\n]+\n[ \t]*-- @topic [^\n]+\n", entry)
        if not meta:
            raise ValueError("Missing gallery metadata for " + header[1])
        yield header[1], entry[meta.end():].rstrip("\n")


def cases():
    sys.path.insert(0, str(ROOT))
    from hbds_typed_graph import ENTITY_TYPES

    if EDIT_CASES.keys() != ENTITY_TYPES:
        raise AssertionError(f"Update edit coverage for {EDIT_CASES.keys() ^ ENTITY_TYPES}")
    for kind, (creation, update) in EDIT_CASES.items():
        yield f"create {kind}", f"CREATE {kind} {creation} AS $new;", True
        yield f"lookup {kind}", f'QUERY NAMED({kind}, "Example");', True
        yield f"update {kind}", f'UPDATE {kind} REF({kind}, "stable-id") SET {update};', True
        yield f"delete {kind}", f"DELETE {kind} $new;", True

    catalog = ROOT / "tests_and_integration/coverage/functor_storage.json"
    for entry in json.loads(catalog.read_text(encoding="utf-8"))["functors"]:
        name, kind = entry["name"], entry["inputTypes"][0]
        prefix = {"*": "ALL(object)", "values": "ALL(objectAttribute)'VAL"}.get(kind, f"ALL({kind})")
        yield name, f"QUERY {prefix}'{name}{FUNCTOR_ARGS.get(name, '')};", True
    for kind, forward, reverse in ASSOCIATIONS:
        yield forward, f"QUERY ALL({kind})'{forward}'{reverse};", True
    for path in sorted((HERE / "examples").glob("*.hbq")):
        source = path.read_text(encoding="utf-8")
        yield path.name, source, True
        for identifier, program in worked_examples(source):
            yield identifier, program, True
    guides = [HERE / "README.md", HERE / "DESIGN.md", HERE / "REPORTS.md",
              ROOT / "prompts/hbds_tad_query_language_bnf_antlr_prompt.md"]
    for path in guides:
        examples = re.findall(r"^```text\n(.*?)\n```$", path.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
        for index, example in enumerate(examples, 1):
            yield f"{path.name} example {index}", example, True

    valid = (
        """QUERY SELECT $x AS x FROM "Letter"'OBJ AS $x WHERE $x."Weight" > :minimum_weight;""",
        """QUERY "Person"'OBJ'OATTN("Last name", equals=:family);""",
        '''query "Élodie D'Arcy"["Person"]."Nom ""usuel"""; -- through end of line''',
        """QUERY "📮 Quai de l'Est";""",
        """CREATE "Bridge"; CREATE "Bridge"."Height"; CREATE "Bridge" "crosses" "River"; CREATE "Alma"["Bridge"];""",
        """UPDATE objectAttribute $a SET value = {encoding:"hbds-value-v1",domain:"rational",numerator:"3",denominator:"2"};""",
        """UPDATE classLink $group SET linkComponent = [$out, {type:"classLink", id:"L", direction:"reverse"}];""",
        """QUERY $x'app.withoutOutgoingRelation("drive");""",
        """QUERY $x'COUPLE(NAMED(class,"Depot") UNION NAMED(class,"Warehouse"));""",
        """BIND $v AS VALUES := $o'OATTN("load",min=-2.5e-3,max=0)'VAL;""",
        """INCLUDE $member INTO $container; EXCLUDE $member OUTOF $container;""",
        """ASSOC $a WITH $b; ASSOC $c WITH $h OBJECTS WITH CLASSES;""",
        """ASSOC $c WITH $h OBJECTS WITH HYPERCLASSES; ASSOC OBJECTS OF $c WITH CLASSES;""",
        """ASSOC OBJECTS OF $c WITH HYPERCLASSES; DISSOC $a FROM $b; DISSOC $c FROM ALL;""",
        """UPDATE set NAMED(set,"Facilities") SET conceptMapping = [];""",
        """QUERY SELECT $p FROM "Person"'OBJ AS $p;""",
        """QUERY SELECT DISTINCT LABEL($p) AS "Full name" FROM ALL(object) AS $p ORDER BY "Full name" LIMIT 0;""",
        """QUERY SELECT COUNT(*) AS n, MEDIAN($x."Weight") AS kg FROM "Letter"'OBJ AS $x;""",
        """QUERY SELECT COUNT(DISTINCT $p) AS n FROM ALL(object) AS $p HAVING COUNT($p) != 0;""",
        """QUERY SELECT $p, COUNT(*) AS n FROM $xs AS $p GROUP BY $p, $p."Name" HAVING COUNT(*) >= 2 ORDER BY n DESC;""",
        """QUERY SELECT $l FROM $xs AS $l WHERE $l."Weight" BETWEEN -.2 AND .12 AND NOT ($l."Status" IS NULL OR $l."Code" IS MISSING);""",
        """QUERY SELECT $p FROM $people AS $p WHERE $p."Low" <= $p."High" OR $p."Low" IS NOT NULL;""",
        """QUERY SELECT VALUE($l, REF(hyperattribute,"a-12")) AS weight FROM $letters AS $l WHERE $l."Weight" < 2e-3;""",
        """QUERY SELECT $dst FROM $src AS $first, $first'OPSC AS $edge, $edge'OFIN AS $dst WHERE $dst != $first;""",
        """QUERY SHORTEST PATH FROM $start TO $end;""",
        """QUERY SHORTEST PATH FROM REF(object,"o1") TO NAMED(object,"O2") VIA "drives", REF(classLink,"r2") DIRECTION INCOMING MAX HOPS 1;""",
        """QUERY SHORTEST PATH FROM $same TO $same DIRECTION OUTGOING MAX HOPS 0;""",
        """QUERY $set'group'path; BIND $all AS LIST<object> := EMPTY(object);""",
    )
    invalid = (
        "", "QUERY ;", 'QUERY "Depot"', 'QUERY "Depot"; extra', 'QUERY $x\'OBJ();',
        "CREATE;", 'CREATE unknownKind "X";', "CREATE class;", "CREATE object SET;",
        'CREATE "X"["C"]."A";', "CREATE class ALL(class);", "UPDATE class $x;",
        'UPDATE class SET name = "X";', "UPDATE object $x SET value = ;",
        "DELETE object;", "DELETE ALL(object);", "DELETE object ALL(object);",
        "DELETE object *;", "DELETE class $a,$b;", "QUERY (DELETE class $c);",
        "UPDATE property $p SET conceptMapping = [$a,];", 'UPDATE objectAttribute $a SET value = {unit:"m",};',
        "ASSOC $a FROM $b;", "DISSOC $a WITH $b;", "ASSOC OBJECTS OF $c WITH OBJECTS;",
        "EXCLUDE $member INTO $container;", "BIND $xs AS LIST<> := ALL(class);",
        """QUERY "📮 Quai de l'Est" @;""",
        "QUERY SELECT FROM $xs AS $x;", "QUERY SELECT $x FROM;", "QUERY SELECT $x FROM $xs AS;",
        "QUERY SELECT $x FROM $xs AS $x,;", "QUERY SELECT $x AS n, FROM $xs AS $x;",
        "QUERY SELECT SUM(*) FROM $xs AS $x;", "QUERY SELECT COUNT(DISTINCT *) FROM $xs AS $x;",
        "QUERY SELECT SUM(COUNT(*)) FROM $xs AS $x;", "QUERY SELECT DAYS_BETWEEN($x) FROM $xs AS $x;",
        "QUERY SELECT $x FROM $xs AS $x WHERE $x >;", "QUERY SELECT $x FROM $xs AS $x WHERE $x BETWEEN 1 AND;",
        "QUERY SELECT $x FROM $xs AS $x WHERE $x IS;", "QUERY SELECT $x FROM $xs AS $x GROUP BY COUNT(*);",
        "QUERY SELECT $x FROM $xs AS $x GROUP BY $x WHERE $x = 1;",
        "QUERY SELECT $x FROM $xs AS $x ORDER BY n LIMIT -1;", "QUERY SELECT $x FROM $xs AS $x LIMIT 1.5;",
        "QUERY SELECT $x FROM $xs AS $x LIMIT 1e2;", "QUERY SELECT $x FROM $xs AS $x LIMIT 01;",
        "QUERY SHORTEST PATH FROM $x;", "QUERY SHORTEST PATH FROM $x TO $y VIA;",
        "QUERY SHORTEST PATH FROM $x TO $y DIRECTION SIDEWAYS;", "QUERY SHORTEST PATH FROM $x TO $y MAX HOPS 2.0;",
    )
    for text in valid:
        yield text, text, True
    for text in invalid:
        yield repr(text), text, False


class Diagnostics(ErrorListener):
    def __init__(self):
        self.errors = []

    def syntaxError(self, recognizer, token, line, column, message, error):
        self.errors.append((line, column, message))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("parser_dir", type=Path, help="directory containing the generated Python parser")
    cli.add_argument("--javascript-dir", type=Path, help="also compare the generated JavaScript parser")
    args = cli.parse_args()
    sys.path.insert(0, str(args.parser_dir.resolve()))
    from HBDSQueryLexer import HBDSQueryLexer
    from HBDSQueryParser import HBDSQueryParser
    formal = read_productions(HERE / "HBDSQuery.bnf")

    def parse(text):
        diagnostics = Diagnostics()
        lexer = HBDSQueryLexer(InputStream(text))
        parser = HBDSQueryParser(CommonTokenStream(lexer))
        for recognizer in (lexer, parser):
            recognizer.removeErrorListeners()
            recognizer.addErrorListener(diagnostics)
        tree = parser.request()
        if accepts(formal, parser.getTokenStream(), lexer) != (not diagnostics.errors):
            raise AssertionError(f"Formal BNF and ANTLR disagree on {text!r}")
        return tree, diagnostics.errors

    def tree_shape(node):
        if not hasattr(node, "getRuleIndex"):
            return node.getText()
        return [HBDSQueryParser.ruleNames[node.getRuleIndex()], *map(tree_shape, node.getChildren())]

    count = 0
    comparisons = []
    for label, text, valid in cases():
        tree, errors = parse(text)
        if valid != (not errors):
            raise AssertionError(f"{label}: expected {'accept' if valid else 'reject'}, got {errors}")
        if args.javascript_dir:
            comparisons.append(dict(label=label, text=text, tree=tree_shape(tree) if valid else None,
                                    errors=[[line, column] for line, column, _ in errors]))
        count += 1

    tree, errors = parse("QUERY $a EXCEPT $b INTER $c UNION $d;")
    terms = tree.statement(0).expression().intersection()
    assert not errors and [term.getText() for term in terms] == ["$a", "$bINTER$c", "$d"]
    tree, errors = parse("""QUERY "A"["C"] "r" "B"["D"]'OFIN;""")
    chain = tree.statement(0).expression().intersection(0).chain(0)
    link = chain.primary().designation()
    assert not errors and (link.origin.owner.text, link.relation.text, link.destination.owner.text) == ('"C"', '"r"', '"D"')
    assert chain.step(0).operation().getText() == "OFIN"
    tree, errors = parse("""QUERY "TR-L170"["Letter"]."Tracking code"'VAL;""")
    chain = tree.statement(0).expression().intersection(0).chain(0)
    attr = chain.primary().designation()
    assert not errors and (attr.origin.owner.text, attr.attribute.text) == ('"Letter"', '"Tracking code"')
    assert chain.step(0).operation().getText() == "VAL"
    tree, errors = parse("""QUERY SELECT COUNT(DISTINCT $x) AS n FROM $xs AS $x
        WHERE $x."v" BETWEEN 1 AND 3 AND NOT $x."v" = 2 OR $x."v" IS MISSING
        GROUP BY $x HAVING COUNT(*) >= 2 ORDER BY n DESC LIMIT 5;""")
    report = tree.statement(0).report()
    terms = report.rowFilter.conjunction()
    assert not errors and len(terms) == 2 and len(terms[0].predicateTerm()) == 2
    assert terms[0].predicateTerm(0).BETWEEN() and terms[0].predicateTerm(1).NOT()
    assert report.projection(0).measure().DISTINCT() and report.groupFilter
    assert report.sortKey(0).DESC() and report.UINT().getText() == "5"
    tree, errors = parse("""QUERY SHORTEST PATH FROM "A"["C"] TO "B"["D"] VIA "r", "s" DIRECTION EITHER MAX HOPS 2;""")
    path = tree.statement(0).shortestPath()
    assert not errors and path.startObject.getText() == '"A"["C"]' and path.endObject.getText() == '"B"["D"]'
    assert [target.getText() for target in path.target()[2:]] == ['"r"', '"s"'] and path.EITHER()
    print(f"Formal BNF and ANTLR agreed on {count} parser cases. Five parse-tree checks passed.", flush=True)
    if args.javascript_dir:
        subprocess.run(["node", str(HERE / "compare_javascript.mjs"), str(args.javascript_dir.resolve())],
                       input=json.dumps(comparisons).encode("utf-8"), check=True)


if __name__ == "__main__":
    main()
