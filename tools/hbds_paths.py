"""Production qualification paths: only registered HBDS structures are diagrams."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RETAINED = frozenset({
    "bridge_road_links", "complex_hyperclass_mail_Carrier_with_links", "class_human",
    "human_and_car_links", "hyperclass_mail_Carrier_with_links", "hyperclasse_link_human_and_car",
    "multimodal_transportation_diagram", "openbexi_geo", "openbexi_hbds", "satellite_world_simple_structure", "satellite_world_complex_structure",
    "transportation_links",
})
RETIRED = frozenset({
    "satellite_world_complete_structure2", "cloud_computing_architecture", "openbexi_geo2",
    "openshift_cloud_network", "AI_Models_World", "openbexi_timeline", "hbds_semantic_object_layer_example",
})


def production_paths(root=ROOT, exact_inventory=True):
    """Validate the project inventory before returning any qualification inputs."""
    import json
    from hbds_database import DatabaseStore
    registry = json.loads((root / "HBDS/structures_manifest.json").read_text(encoding="utf-8"))
    entries = registry.get("models")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Production HBDS registry must contain registered structures")
    store = DatabaseStore(root)
    paths = []
    ids = set()
    for entry in entries:
        identity = entry.get("id")
        if not identity or identity in ids:
            raise ValueError("Missing or duplicate registered structure identity")
        ids.add(identity)
        value = entry.get("metamodelPath", entry.get("value", ""))
        relative = Path(value)
        if relative.is_absolute() or ".." in relative.parts or not relative.parts or relative.parts[0] != "HBDS":
            raise ValueError("Invalid registered metamodel path: " + value)
        path = (root / relative).resolve()
        path.relative_to((root / "HBDS").resolve())
        if not path.is_file() or path in paths:
            raise ValueError("Missing or duplicate registered metamodel: " + value)
        resolved = Path(store.resolve_model(path.name)).resolve()
        if resolved != path:
            raise ValueError("Registry and storage resolver disagree: " + value)
        paths.append(path)
    stems = {path.stem for path in paths}
    if exact_inventory and stems != RETAINED:
        raise ValueError(f"Production inventory differs: missing={sorted(RETAINED-stems)}, unexpected={sorted(stems-RETAINED)}")
    return sorted(paths, key=lambda path: path.name.lower())
