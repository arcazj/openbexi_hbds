#!/usr/bin/env python3
"""Server validation regressions for explicit HBDS hyperattribute inheritance."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import validate_model_payload


def model():
    return {
        "metadata": {"name": "Hyperattribute validation", "semanticVersion": 1},
        "hypergraph": {
            "class": [
                {"id": "entity", "type": "hyperclass", "attributes": [{"id": "namespace", "name": "namespace", "type": "string"}]},
                {"id": "asset", "type": "hyperclass", "attributes": [{"id": "code", "name": "code", "type": "string"}]},
                {"id": "observed", "type": "hyperclass", "attributes": [{"id": "time", "name": "time", "type": "number"}]},
                {"id": "visual", "type": "hyperclass", "attributes": [{"id": "visual_attr", "name": "visual"}], "children": ["sensor"]},
                {"id": "base", "type": "class", "attributes": [{"id": "label", "name": "label", "type": "string"}]},
                {"id": "sensor", "type": "class", "parentClassId": "visual", "attributes": [{"id": "reading", "name": "reading", "type": "number"}]},
                {"id": "site", "type": "class", "attributes": []},
            ],
            "membership": [
                {"id": "base_asset", "classId": "base", "hyperclassId": "asset"},
                {"id": "asset_entity", "classId": "asset", "hyperclassId": "entity"},
                {"id": "sensor_observed", "classId": "sensor", "hyperclassId": "observed"},
                {"id": "observed_entity", "classId": "observed", "hyperclassId": "entity"},
            ],
            "inheritance": [{"id": "sensor_base", "subClassId": "sensor", "superClassId": "base"}],
            "link": [{"id": "located", "sourceClassId": "entity", "targetClassId": "site"}],
            "object": [
                {"id": "sensor_1", "classId": "sensor", "attributeValues": [
                    {"attributeId": "namespace", "value": "geo"},
                    {"attributeId": "code", "value": "S1"},
                    {"attributeId": "time", "value": 100},
                    {"attributeId": "label", "value": "Sensor 1"},
                    {"attributeId": "reading", "value": 12.3},
                ]},
                {"id": "site_1", "classId": "site", "attributeValues": []},
            ],
            "objectLink": [{"id": "location_1", "classLinkId": "located", "sourceObjectId": "sensor_1", "targetObjectId": "site_1"}],
        },
    }


class HyperattributeValidationTests(unittest.TestCase):
    def assert_valid(self, payload):
        self.assertIsNone(validate_model_payload(payload))

    def assert_invalid(self, payload, phrase):
        error = validate_model_payload(payload)
        self.assertIsNotNone(error)
        self.assertEqual(error["code"], "invalid_model")
        self.assertIn(phrase, error["message"])

    def test_nested_diamond_and_superclass_memberships_accept_original_ids(self):
        payload = model()
        original = deepcopy(payload)
        self.assert_valid(payload)
        self.assertEqual(payload, original, "Validation must not copy definitions or alter object values")

    def test_visual_containment_does_not_supply_attributes(self):
        payload = model()
        payload["hypergraph"]["object"][0]["attributeValues"].append({"attributeId": "visual_attr", "value": "not inherited"})
        self.assert_invalid(payload, "visual_attr must reference an effective class attribute")

    def test_membership_cannot_be_replaced_with_visual_parent(self):
        payload = model()
        payload["hypergraph"]["class"][5]["parentClassId"] = "entity"
        payload["hypergraph"]["membership"] = []
        self.assert_invalid(payload, "namespace must reference an effective class attribute")

    def test_unrelated_object_cannot_use_hyperattribute(self):
        payload = model()
        payload["hypergraph"]["object"][1]["attributeValues"] = [{"attributeId": "namespace", "value": "geo"}]
        self.assert_invalid(payload, "namespace must reference an effective class attribute")

    def test_legacy_object_attribute_alias_uses_same_effective_definitions(self):
        payload = model()
        obj = payload["hypergraph"]["object"][0]
        obj["attributes"] = obj.pop("attributeValues")
        self.assert_valid(payload)
        obj["attributes"].append({"attributeId": "visual_attr", "value": 1})
        self.assert_invalid(payload, "visual_attr must reference an effective class attribute")

    def test_incompatible_inherited_homonyms_rejected_without_instances(self):
        payload = model()
        graph = payload["hypergraph"]
        graph["object"] = []
        graph["objectLink"] = []
        graph["class"][0]["attributes"][0].update(name="code", type="number")
        self.assert_invalid(payload, "incompatible inherited attribute types")

    def test_compatible_homonyms_retain_distinct_attribute_ids(self):
        payload = model()
        graph = payload["hypergraph"]
        graph["class"][0]["attributes"][0].update(name="time", type="integer")
        graph["object"][0]["attributeValues"][0]["value"] = 90
        self.assert_valid(payload)
        self.assertEqual({v["attributeId"] for v in graph["object"][0]["attributeValues"]}, {"namespace", "code", "time", "label", "reading"})

    def test_union_types_use_shared_primitive_types(self):
        payload = model()
        payload["hypergraph"]["class"][0]["attributes"][0].update(name="time", type="null | integer")
        self.assert_valid(payload)
        payload["hypergraph"]["class"][0]["attributes"][0]["type"] = "null | string"
        self.assert_invalid(payload, "incompatible inherited attribute types")

    def test_descriptive_domains_remain_uninterpreted(self):
        payload = model()
        payload["hypergraph"]["class"][0]["attributes"][0].update(name="time", type="Timestamp")
        self.assert_valid(payload)

    def test_homonyms_are_case_sensitive(self):
        payload = model()
        payload["hypergraph"]["class"][0]["attributes"][0].update(name="Time", type="string")
        self.assert_valid(payload)

    def test_membership_cycles_remain_invalid(self):
        payload = model()
        payload["hypergraph"]["membership"].append({"id": "entity_asset", "classId": "entity", "hyperclassId": "asset"})
        self.assert_invalid(payload, "memberships must not contain cycles")

    def test_diamond_does_not_allow_duplicate_object_values(self):
        payload = model()
        payload["hypergraph"]["object"][0]["attributeValues"].append({"attributeId": "namespace", "value": "geo"})
        self.assert_invalid(payload, "duplicate attributeId namespace")


if __name__ == "__main__":
    unittest.main()
