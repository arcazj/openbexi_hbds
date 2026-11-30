"""End-to-end contracts for the Python, WSGI and existing model-query endpoints."""

import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIRequestHandler, make_server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hbds_database import DatabaseError, DatabaseStore
from hbds_typed_graph import TAD_ASSOCIATIONS, virtual_id
from hbdservlet import HBDServlet, MemoryProvider, QueryError

MAIL = "hyperclass_mail_Carrier_with_links.json"
CARS = "human_and_car_links.json"
EXAMPLES = ROOT / "BNF/examples"
EXPLICIT = ROOT / "tests_and_integration/fixtures/hbds_json/typed_graph/full_catalog.json"
sys.path.insert(0, str(ROOT / "BNF"))
from check_grammar import worked_examples


def load(path):
    return json.loads(path.read_bytes())


def designation(row):
    text = row["id"].replace('"', '""')
    return f'REF({row["type"]},"{text}")'


def oracle_query(request):
    prefix = "(" + " UNION ".join(designation(r) for r in request["input"]["items"]) + ")"
    for step in request["steps"]:
        prefix += "'" + step["functor"]
        args = [
            designation(step["params"][k])
            for k in ("attribute", "relation", "endpoint")
            if k in step["params"]
        ]
        if args:
            prefix += "(" + ",".join(args) + ")"
    return "QUERY " + prefix + ";"


@contextmanager
def serve(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def request(root, model, payload=None, path="query"):
    body = None if payload is None else json.dumps(payload).encode()
    req = Request(f"{root}/api/models/{model}/{path}", body, {"Content-Type": "application/json"})
    try:
        connection = urlopen(req, timeout=15)
    except HTTPError as error:
        connection = error
    with connection:
        return connection.status, json.load(connection)


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def host_fixture():
    """Add isolated association witnesses to a copy of the audited typed-graph fixture."""
    fixture = load(EXPLICIT)
    graph = fixture["typedGraph"]
    facts = [
        (("classAttribute", "a_leaf"), ("class", "D")),
        (("classLink", "L1"), ("class", "D")),
        (("objectAttribute", virtual_id("oa:", "O1", "a_leaf")), ("object", "O3")),
        (("objectLink", "OL"), ("object", "O3")),
        (("object", "O1"), ("class", "D")),
        (("object", "O1"), ("hyperclass", "K")),
        (("class", "C"), ("hyperclass", "K")),
    ]
    graph["requiredFeatures"].append("tad-associations-v1")
    for n, (source, target) in enumerate(facts):
        graph["associations"].append(
            {
                "id": f"association-{n}",
                "role": "tadAssociation",
                "source": dict(zip(("type", "id"), source)),
                "target": dict(zip(("type", "id"), target)),
            }
        )
    return {
        "metadata": {"revision": "r1"},
        "manifest": {"structureId": graph["structureId"]},
        "model": fixture["model"],
        "typedGraph": graph,
    }, facts


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = HBDServlet(ROOT)
        cls.store = DatabaseStore(ROOT)

    def test_saved_catalog_examples(self):
        examples = load(ROOT / "js/hbds_mail_functor_examples.json")
        self.assertEqual(set(examples), set(self.service.capabilities(MAIL)["functors"]))
        for name, example in examples.items():
            with self.subTest(functor=name):
                answer = self.service.query(MAIL, oracle_query(example["query"]), size=200)["results"][0]
                old = self.store.query(MAIL, dict(workspace="execute", size=200, **example["query"]))
                if "value" in answer:
                    self.assertEqual(answer["value"], old["value"])
                    self.assertEqual(answer["value"], example["witness"])
                else:
                    self.assertEqual(answer["total"], old["total"])
                    self.assertEqual(answer["items"], old["items"])
                    self.assertTrue(
                        any(
                            all(r.get(k) == v for k, v in example["witness"].items()) for r in answer["items"]
                        )
                    )

    def test_registered_models(self):
        for model in self.service.list_models():
            with self.subTest(model=model["name"]):
                count = self.service.query(model["name"], "QUERY ALL(class)'CARD;")["results"][0]["value"]
                self.assertIsInstance(count, int)
                self.assertGreater(count, 0)

    def test_query_panel_gallery(self):
        import server
        gallery = list(worked_examples((EXAMPLES / "mail.hbq").read_text(encoding="utf-8")))
        self.assertEqual((len(gallery), len(set(k for k, _ in gallery)), len(set(q for _, q in gallery))), (103, 103, 103))
        witnesses = load(ROOT / "js/hbds_mail_functor_examples.json")
        # Counts, values and named witnesses from the reference population and worked Mail reports.
        expected = {
            "direct-members": ["Letter", "Package"], "arjun-incoming": ["TR-L052", "TR-L151", "TR-P073"],
            "tracking-value": "TR-L170", "january-recipients": 15, "package-exclusions": {"name":"Malik Johnson"},
            "repeat-recipients": 13, "slow-delivery": 35, "self-dispatch": 0,
            "heaviest-recipients": {"recipient":"Leo Grant","kilograms":0.55}, "receipt-ledger": 153,
            "median-weight": {"median_kg":0.105}, "letter-count": 180, "assignment-count": 24,
            "office-directory": {"branch":"Alderbrook Main Post Office"}, "both-mail-kinds": 300,
            "fragile-insured": 25, "weight-boundary": 9, "urgent-letters": 26, "without-delivery": 36,
            "insurance-total": {"total_insurance":2500}, "status-groups": {"status":"delivered","letters":144},
            "stamp-priority": {"tracking":"TR-L002"}, "heavy-empty": 0, "format-total": {"formats":2},
            "delivered-packages": 95, "letter-receipt-edges": 153, "package-insurance-groups": {"amount":0,"packages":95},
            "arjun-email": "arjun.rao@example.org", "receipt-date-missing": 36,
            "arjun-receives": ["TR-L052","TR-L151","TR-P073"], "distinct-senders": 18,
        }
        paths = {"shared-receipt-path": ["forward","reverse"], "same-object": [], "one-hop-limit": None,
                 "receipt-forward":["forward"], "receipt-reverse":["reverse"]}
        revision = self.service.capabilities(MAIL)["revision"]
        app = server.HBDSLocalServer(("127.0.0.1", 0), server.HBDSRequestHandler)
        app.quiet = True
        with serve(app) as base:
            for identifier, program in gallery:
                with self.subTest(example=identifier):
                    key = identifier.removeprefix("mail-")
                    payload = dict(text=program, expectedRevision=revision, size=200)
                    status, answer = request(base, MAIL, payload)
                    self.assertEqual(status, 200, answer)
                    self.assertEqual(answer, self.service.query_request(MAIL, payload))
                    self.assertEqual(answer["revision"], revision)
                    result, = answer["results"]
                    if key.startswith("op-"):
                        reference = witnesses[key[3:].upper()]
                        old = self.store.query(MAIL, dict(workspace="execute", size=200, **reference["query"]))
                        self.assertEqual(result["items"], old["items"])
                        self.assertEqual(result["total"], old["total"])
                        self.assertTrue(any(all(row.get(k) == v for k, v in reference["witness"].items())
                                            for row in result["items"]))
                    elif key in paths:
                        directions = paths[key]
                        self.assertEqual(result["found"], directions is not None)
                        self.assertEqual([l["direction"] for l in result["links"]], directions or [])
                        self.assertEqual(result["hops"], len(directions) if directions is not None else None)
                    else:
                        witness = expected[key]
                        if isinstance(witness, list):
                            self.assertEqual(sorted(item["name"] for item in result["items"]), sorted(witness))
                        elif isinstance(witness, dict):
                            self.assertTrue(any(all(row.get(k) == v for k,v in witness.items()) for row in result["rows"]))
                        elif isinstance(witness, str):
                            self.assertEqual([r["value"] for r in result["items"]], [witness])
                        else:
                            self.assertEqual(result.get("total", result.get("value")), witness)

    def test_wrong_structure_explained_and_valid_empty(self):
        invalid = [
            (CARS, 'QUERY HYPER "Mail"\'CONT;', "unknown_reference", "Mail"),
            (MAIL, 'QUERY "Leter"\'OBJ;', "unknown_reference", "Letter"),
            (MAIL, 'QUERY "Mail"\'OBJ;', "unknown_reference", 'HYPER "Mail"'),
            (MAIL, 'QUERY "Letter"."Fragile";', "inapplicable_attribute", "Letter"),
            (MAIL, 'QUERY "Letter"\'OBJ\'OATTN("Fragile");', "inapplicable_attribute", "Package"),
            (MAIL, 'QUERY SELECT VALUE($l, "Package"."Fragile") FROM "Letter"\'OBJ AS $l;', "inapplicable_attribute", "Package"),
            (MAIL, 'QUERY "Person"\'OBJ\'OPSCR("receives");', "inapplicable_relationship", "outgoing"),
            (MAIL, 'QUERY "Person" "receives" "Letter";', "inapplicable_relationship", "direction"),
            (MAIL, """QUERY "Letter"'OBJ'OPSCR("receives")'OFIN'OATTN("Stamp");""", "inapplicable_attribute", "Person"),
        ]
        for model, query, code, clue in invalid:
            with self.subTest(query=query), self.assertRaises(QueryError) as raised:
                self.service.query(model, "QUERY ALL(class);\n" + query)
            error = raised.exception
            self.assertEqual(error.code, code)
            self.assertIn(clue, error.message)
            self.assertEqual(error.details["line"], 2)
            self.assertGreaterEqual(error.details["column"], 6)
        result = self.service.query(MAIL, """QUERY "Letter"'OBJ'OATTN("Weight", min=100);""")
        self.assertEqual((result["results"][0]["type"], result["results"][0]["total"]), ("objectAttribute", 0))

    def test_application_query_libraries(self):
        catalog = "openbexi_hbds"
        query = """
            QUERY SELECT $lib."Role" AS role, $lib."Resource path" AS resource,
                         $target."Structure ID" AS model
            FROM "Query"["Application section"]'OPSCR("catalogs")'OFIN AS $lib,
                 $lib'OPSCR("targets")'OFIN AS $target
            ORDER BY role;
        """
        result = self.service.query(catalog, query)
        rows = result["results"][0]["rows"]
        mail = MAIL.removesuffix(".json")
        self.assertEqual(
            rows,
            [
                {"role": "examples", "resource": "BNF/examples/mail.hbq", "model": mail},
                {"role": "reports", "resource": "BNF/examples/mail_reports.hbq", "model": mail},
            ],
        )
        registered = {model["id"] for model in self.service.list_models()}
        for row in rows:
            self.assertIn(row["model"], registered)
            asset = (ROOT / row["resource"]).resolve()
            self.assertTrue(asset.is_relative_to(EXAMPLES) and asset.is_file(), row["resource"])
        empty = self.service.query(catalog, """QUERY "Edit"["Application section"]'OPSCR("catalogs")'OFIN;""")
        self.assertEqual((empty["results"][0]["type"], empty["results"][0]["total"]), ("object", 0))
        with serve(make_server("127.0.0.1", 0, self.service.wsgi_app, handler_class=QuietHandler)) as http:
            self.assertEqual(request(http, catalog, {"text": query}), (200, result))
            status, reply = request(http, rows[0]["model"], {"text": """QUERY HYPER "Mail"'CONT;"""})
            self.assertEqual(status, 200)
            self.assertEqual({item["name"] for item in reply["results"][0]["items"]}, {"Letter", "Package"})

    def test_mail_reports_and_paths(self):
        results = self.service.query(MAIL, (EXAMPLES / "mail_reports.hbq").read_text(), size=200)["results"]
        self.assertEqual([v.get("total", v.get("hops")) for v in results], [13, 35, 0, 5, 153, 2, 1])
        self.assertEqual(sorted(r["letters"] for r in results[0]["rows"]), [2] * 12 + [3])
        self.assertTrue(all(r["transit_days"] == 4 for r in results[1]["rows"]))
        self.assertEqual(
            [(r["recipient"], r["kilograms"]) for r in results[3]["rows"]],
            [
                ("Leo Grant", 0.55),
                ("Ronan Kelly", 0.54),
                ("Hana Sato", 0.39),
                ("Ines Rocha", 0.39),
                ("Louise Perrin", 0.39),
            ],
        )
        self.assertEqual(len({r["receipt"]["id"] for r in results[4]["rows"]}), 153)
        self.assertEqual([r["name"] for r in results[5]["objects"]], ["TR-L052", "Arjun Rao", "TR-L151"])
        self.assertEqual([r["direction"] for r in results[5]["links"]], ["forward", "reverse"])
        self.assertEqual(results[6]["rows"], [{"median_kg": 0.105}])
        self.assertEqual(
            self.service.query(CARS, """QUERY "Human"'OBJ'OPSCR("drive")'OFIN'CARD;""")["results"][0][
                "value"
            ],
            10,
        )
        text = (EXAMPLES / "mail_received_letters.hbq").read_text()
        actual = self.service.query(MAIL, text)["results"][0]
        old = self.store.query(MAIL, load(EXAMPLES / "mail_received_letters.json"))
        self.assertEqual(actual["items"], old["items"])
        q = """QUERY SELECT DISTINCT $p AS person FROM "Letter"'OBJ AS $l,
          $l'OPSCRC("receives","Person")'OFIN AS $p
          WHERE $l."Received date" BETWEEN :start_date AND :end_date
          AND $l."Weight" > :minimum_weight AND $l."Priority" = :priority;"""
        params = {
            "start_date": {"type": "date", "value": "2026-01-01"},
            "end_date": "2026-01-31",
            "minimum_weight": 0.12,
            "priority": "normal",
        }
        compared = self.service.query(MAIL, q, parameters=params)["results"][0]
        self.assertEqual({r["person"]["id"] for r in compared["rows"]}, {v["id"] for v in old["items"]})
        self.assertEqual(old["total"], 15)
        for bad in (
            dict(params, minimum_weight="0.12"),
            dict(params, start_date={"type": "date", "value": "2026-02-31"}),
        ):
            with self.assertRaises(QueryError):
                self.service.query(MAIL, q, parameters=bad)

    def test_mail_package_exclusions(self):
        query = (EXAMPLES / "mail_package_exclusions.hbq").read_text(encoding="utf-8")
        matches = self.service.query(MAIL, query)["results"][0]["rows"]
        self.assertEqual([row["name"] for row in matches], ["Malik Johnson"])
        person_id = matches[0]["person"]["id"]

        # Replay a receipt against a private copy. In the saved population fragility
        # and insurance are correlated, so both single-condition cases need witnesses.
        snapshot = self.store.load_snapshot(MAIL)
        graph = snapshot["model"]["hypergraph"]
        package_class = next(c for c in graph["class"] if c["name"] == "Package")
        attr_ids = {a["name"]: a["id"] for a in package_class["attributes"]}
        package = next(o for o in graph["object"] if o["classId"] == package_class["id"])
        values = {v["attributeId"]: v for v in package["attributeValues"]}
        receives = next(link["id"] for link in graph["link"] if link["name"] == "receives")
        graph["objectLink"].append(
            {
                "id": "test-package-receipt",
                "classLinkId": receives,
                "sourceObjectId": package["id"],
                "targetObjectId": person_id,
            }
        )
        provider = MemoryProvider()
        with HBDServlet(provider=provider) as service:
            for fragile, insurance, expected in (
                (True, 100, matches),
                (False, 100, []),
                (True, 0, []),
                (False, 0, []),
            ):
                with self.subTest(fragile=fragile, insurance=insurance):
                    values[attr_ids["Fragile"]]["value"] = fragile
                    values[attr_ids["Insurance"]]["value"] = insurance
                    snapshot["metadata"]["revision"] = f"receipt-{fragile}-{insurance}"
                    provider.publish("mail", snapshot)
                    self.assertEqual(service.query("mail", query)["results"][0]["rows"], expected)

    def test_request_scope_and_revision(self):
        snapshot, _ = host_fixture()
        provider = MemoryProvider({"first": snapshot, "second": deepcopy(snapshot)})
        with HBDServlet(provider=provider) as svc:
            text = "BIND $a AS LIST<object> := ALL(object); QUERY $a;"
            a = svc.query("first", text, size=1)
            b = svc.query("first", text, size=1, offset=1, expected_revision=a["revision"])
            self.assertEqual(a["results"][0]["total"], 3)
            self.assertNotEqual(a["results"][0]["items"], b["results"][0]["items"])
            with self.assertRaisesRegex(QueryError, "require expectedRevision"):
                svc.query("first", text, offset=1)
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [
                    pool.submit(svc.query, model, text, size=1, expected_revision="r1")
                    for model in ["first", "second"] * 3
                ]
                self.assertEqual([f.result()["modelName"] for f in futures], ["first", "second"] * 3)
            changed = deepcopy(snapshot)
            changed["metadata"]["revision"] = "r2"
            provider.publish("first", changed)
            with self.assertRaises(QueryError) as error:
                svc.query("first", text, offset=1, expected_revision="r1")
            self.assertEqual(error.exception.status, 409)
            self.assertEqual(svc.query("second", text, offset=1, expected_revision="r1")["revision"], "r1")
            with self.assertRaisesRegex(ValueError, "new revision"):
                provider.publish("first", snapshot)
            with self.assertRaises(QueryError):
                svc.query("first", "QUERY $a;")

    def test_report_boundaries_and_path_orientation(self):
        def run(text):
            return self.service.query(MAIL, text, size=200)["results"][0]

        empty = """FROM EMPTY(object) AS $letter"""
        self.assertEqual(
            run('QUERY SELECT COUNT(*) AS n, SUM($letter."Weight") AS w ' + empty + ";")["rows"],
            [{"n": 0, "w": None}],
        )
        self.assertEqual(run("QUERY SELECT $letter " + empty + " GROUP BY $letter;")["rows"], [])
        self.assertEqual(run('QUERY SELECT COUNT(*) AS n FROM "Letter"\'OBJ AS $l LIMIT 0;')["rows"], [])
        with self.assertRaises(QueryError):
            run("QUERY SELECT $letter, COUNT(*) " + empty + ";")
        with self.assertRaises(QueryError):
            run("QUERY SELECT COUNT(*) " + empty + " WHERE COUNT(*) > 1;")
        dates = 'DAYS_BETWEEN($l."Sent date",$l."Received date")'
        grouped = run(
            "QUERY SELECT " + dates + ' AS days, COUNT(*) AS n FROM "Letter"\'OBJ AS $l '
            'GROUP BY $l."Sent date",$l."Received date";'
        )
        self.assertEqual(sum(row["n"] for row in grouped["rows"]), 180)
        path = """QUERY SHORTEST PATH FROM "TR-L052"["Letter"] TO "TR-L151"["Letter"]
                  VIA HYPER "Mail" "receives" "Person" """
        self.assertFalse(run(path + "DIRECTION OUTGOING;")["found"])
        self.assertFalse(run(path + "DIRECTION EITHER MAX HOPS 1;")["found"])
        self.assertEqual(run(path.replace("TR-L151", "TR-L052") + "MAX HOPS 0;")["hops"], 0)

    def test_grouped_attribute_bindings(self):
        source = """ FROM "TR-L052"["Letter"] AS $letter, "Letter"'ATT AS $att """
        report = "QUERY SELECT VALUE($letter,$att) AS v, COUNT(*) AS n"
        for group in ("$letter", "$att"):
            with self.subTest(group=group), self.assertRaisesRegex(QueryError, "Ungrouped row expression"):
                self.service.query(MAIL, report + source + "GROUP BY " + group + ";")
        result = self.service.query(MAIL, report + source + "GROUP BY $letter,$att;")["results"][0]
        self.assertGreater(result["total"], 1)
        self.assertTrue(all(row["n"] == 1 for row in result["rows"]))
        bound = """BIND $att AS LIST<hyperattribute> := HYPER "Mail"."Tracking code"; """
        single = self.service.query(
            MAIL, bound + report + """ FROM "TR-L052"["Letter"] AS $letter GROUP BY $letter;"""
        )
        self.assertEqual(single["results"][0]["rows"], [{"v": "TR-L052", "n": 1}])

    def test_missing_null_and_empty_results(self):
        snapshot, _ = host_fixture()
        svc = HBDServlet(provider=MemoryProvider({"scratch": snapshot}))

        def count(predicate):
            q = 'QUERY SELECT COUNT(*) AS n FROM "Target"\'OBJ AS $o WHERE ' + predicate + ";"
            return svc.query("scratch", q)["results"][0]["rows"][0]["n"]

        self.assertEqual(count('$o."Missing" IS MISSING AND $o."Known null" IS NULL'), 1)
        self.assertEqual(count('$o."Missing" IS NULL OR $o."Known null" IS MISSING'), 0)
        self.assertEqual(count('NOT ($o."Known null" = NULL)'), 0)
        with self.assertRaises(QueryError) as error:
            self.service.query("no_such_model", "QUERY ALL(object);")
        self.assertEqual(error.exception.code, "model_not_found")

    def test_provider_capabilities(self):
        snapshot, _ = host_fixture()
        snapshot["capabilities"] = {"instanceData": False, "functors": ["OBJ", "CARD"]}
        svc = HBDServlet(provider=MemoryProvider({"schema": snapshot}))
        self.assertEqual(svc.capabilities("schema")["functors"], ["CARD"])
        result = svc.query("schema", "QUERY ALL(class)'CARD;")["results"][0]
        self.assertEqual(result["value"], 3)
        for text in [
            "QUERY EMPTY(object);",
            "QUERY EMPTY(class)'OBJ;",
            "QUERY ALL(class)'ATT;",
            """QUERY "O1"["Concrete"];""",
        ]:
            with self.subTest(text=text), self.assertRaises(QueryError) as exc:
                svc.query("schema", text)
            self.assertEqual(exc.exception.code, "unsupported_capability")

    def test_metadata_only_provider(self):
        snapshot = self.store.load_snapshot("class_human")
        graph = snapshot["model"]["hypergraph"]
        del graph["object"], graph["objectLink"], graph["link"]
        for offered in ({}, {"instanceData": False}):
            with self.subTest(offered=offered):
                snapshot["capabilities"] = offered
                with HBDServlet(provider=MemoryProvider({"schema": snapshot})) as svc:
                    self.assertFalse(svc.capabilities("schema")["instanceData"])
                    rows = svc.query("schema", "QUERY ALL(class);")["results"][0]["items"]
                    self.assertEqual([row["name"] for row in rows], ["Human"])
                    with self.assertRaises(QueryError) as e:
                        svc.query("schema", "QUERY ALL(object) EXCEPT EMPTY(object);")
                    self.assertEqual(e.exception.code, "unsupported_capability")
        graph["object"] = []
        snapshot["capabilities"] = {"instanceData": True}
        with self.assertRaisesRegex(ValueError, "objectLink"):
            MemoryProvider({"partial": snapshot})
        graph["objectLink"] = []
        with HBDServlet(provider=MemoryProvider({"empty": snapshot})) as svc:
            self.assertTrue(svc.capabilities("empty")["instanceData"])
            self.assertEqual(svc.query("empty", "QUERY ALL(object);")["results"][0]["total"], 0)

    def test_associations_and_missing_capabilities(self):
        snapshot, facts = host_fixture()
        svc = HBDServlet(provider=MemoryProvider({"test": snapshot}))
        for (source, target, direct, inverse), (left, right) in zip(TAD_ASSOCIATIONS, facts):
            self.assertEqual((source, target), (left[0], right[0]))
            for origin, destination, functor in [(left, right, direct), (right, left, inverse)]:
                with self.subTest(functor=functor):
                    text = f"""QUERY REF({origin[0]},"{origin[1]}")'{functor};"""
                    items = svc.query("test", text)["results"][0]["items"]
                    self.assertEqual([(r["type"], r["id"]) for r in items], [destination])
        self.assertEqual(svc.query("test", """QUERY REF(class,"N")'CHC_ASS;""")["results"][0]["total"], 0)
        with self.assertRaises(QueryError) as exc:
            self.service.query(MAIL, "QUERY ALL(class) EXCEPT EMPTY(object)'OC_ASS;")
        self.assertEqual(exc.exception.code, "unsupported_capability")
        for decl in ("association-0", "association-1"):
            bad = deepcopy(snapshot)
            bad["typedGraph"]["associations"] = [
                a for a in bad["typedGraph"]["associations"] if a["id"] != decl
            ]
            with self.assertRaises(DatabaseError):
                MemoryProvider({"bad": bad})

    def test_lexing_validation_and_read_only(self):
        for text, code in [
            ("QUERY ALL(class); @", "lexical_error"),
            ("QUERY ALL(class); QUERY (", "syntax_error"),
            ('QUERY ALL(class); DELETE class "Person";', "read_only_query"),
            ("QUERY EMPTY(object)'CONT;", "query_type_error"),
            ("QUERY EMPTY(object)'XYZ;", "unknown_functor"),
            ("""QUERY "Person"'OBJ'OATTN("Last name",equals=:family);""", "missing_parameter"),
            ("""QUERY SELECT $bad FROM EMPTY(object) AS $p;""", "unknown_binding"),
        ]:
            with self.subTest(text=text), self.assertRaises(QueryError) as e:
                self.service.query(MAIL, text)
            self.assertEqual(e.exception.code, code)
            self.assertIn("column", e.exception.details)
        q = """QUERY "Person"'OBJ'OATTN("Last name",equals=:family);"""
        self.assertEqual(self.service.query(MAIL, q, parameters={"family": 'A"B'})["results"][0]["total"], 0)

    def test_http_and_existing_json(self):
        import server as legacy

        service = HBDServlet(ROOT)
        packets = ("mail.hbq", "mail_received_letters.hbq", "mail_package_exclusions.hbq")
        old = load(EXAMPLES / "mail_received_letters.json")
        with serve(make_server("127.0.0.1", 0, service.wsgi_app, handler_class=QuietHandler)) as wsgi:
            app = legacy.HBDSLocalServer(("127.0.0.1", 0), legacy.HBDSRequestHandler)
            app.quiet = True
            with serve(app) as existing:
                for base in (wsgi, existing):
                    for packet in packets:
                        with self.subTest(base=base, packet=packet):
                            payload = {"text": (EXAMPLES / packet).read_text(encoding="utf-8")}
                            self.assertEqual(
                                request(base, MAIL, payload), (200, service.query_request(MAIL, payload))
                            )
                    status, body = request(base, MAIL, {"text": "QUERY (;"})
                    self.assertEqual((status, body["error"]["code"]), (422, "syntax_error"))
                    self.assertIn("column", body["error"])
                    status, body = request(base, MAIL, None, "capabilities")
                    self.assertEqual((status, body), (200, service.capabilities(MAIL)))
                status, body = request(existing, MAIL, old)
                self.assertEqual((status, body["total"]), (200, 15))
                january = service.query(MAIL, (EXAMPLES / "mail_received_letters.hbq").read_text())
                self.assertEqual(january["results"][0]["items"], body["items"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
