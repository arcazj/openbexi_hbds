"""Build the registered, schema-only satellite source record model from the local space snapshot."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hbds_database import DatabaseStore

MODEL = "satellite_world_complex_structure"
TITLE = "Satellite World Complex Structure"
PREFIX = MODEL + "_"
SOURCES = {
    "satcat": "satcat.csv", "tracked": "tracked/chunks/*.json", "manifest": "tracked/TRACKED.manifest.json",
    "quarantine": "tracked/chunks/*-quarantine.json", "gp": "gp/GP.json", "tle": "tle/TLE.json",
    "launch": "launches/launches.json", "date": "tle/satellite_launch_dates.json", "decay": "decayed/decayed.json",
    "profile": "satellites/*.json", "display": "display_satellite_models.json",
    "satcatmeta": "satcat.meta.json", "trackmeta": "tracked/TRACKED.meta.json", "gpmeta": "gp/GP.meta.json",
    "tlemeta": "tle/TLE.meta.json", "launchmeta": "launches/launches.meta.json", "decaymeta": "decayed/decayed.meta.json"
}
# Each selector addresses an independently identifiable file, row or structured subrecord.
# A wildcard selects an array entry or a keyed map entry. Fields remain attributes of that record.
GROUPS = [
    ("entries", "Space object source records", [
        ("satcat_row", "Satellite catalog observation", "satcat.*", "OBJECT_NAME OBJECT_TYPE OWNER RCS", "satcat_file"),
        ("tracked_row", "Tracked catalog observation", "tracked.records.*", "name observation_status catalog_membership_status rcs_m2", "tracked_file"),
        ("gp_row", "General perturbations observation", "gp.*", "name source_format orbit_class lifecycle_status", "gp_file"),
        ("tle_row", "Two-line element observation", "tle.*", "satellite_name tle_line1 tle_line2 mean_motion_rev_per_day", "tle_file"),
        ("launch_row", "Catalog launch observation", "launch.*", "launch_date launch_site details_only", "launch_file"),
        ("date_row", "Launch date sidecar observation", "date.*", "name launch_date", "date_file"),
        ("decay_row", "Historical decay observation", "decay.*.*", "OBJECT_NAME DECAY_DATE LAUNCH_DATE", "decay_file")]),
    ("publications", "Published data files", [
        ("satcat_file", "Satellite catalog table", "satcat", "", None),
        ("tracked_file", "Tracked catalog partition file", "tracked", "scope object_type schema_version", None),
        ("gp_file", "General perturbations catalog file", "gp", "", None),
        ("tle_file", "Two-line element catalog file", "tle", "", None),
        ("launch_file", "Launch observation catalog file", "launch", "", None),
        ("date_file", "Launch date sidecar file", "date", "", None),
        ("decay_file", "Recorded decay catalog file", "decay", "", None),
        ("manifest", "Tracked publication manifest", "manifest", "schema_version catalog_revision generated_at", None),
        ("quarantine_file", "Tracked quarantine file", "quarantine", "schema_version", None),
        ("profile_file", "Spacecraft profile source file", "profile", "", None),
        ("display_file", "Display asset catalog file", "display", "schemaVersion basePath", None)]),
    ("refresh", "Dataset refresh reports", [
        ("satcat_refresh", "Satellite catalog refresh report", "satcatmeta", "source_url fetched_at", None),
        ("tracked_refresh", "Tracked reconciliation report", "trackmeta", "input_revision source_satcat_revision source_gp_revision", None),
        ("gp_refresh", "General perturbations refresh report", "gpmeta", "partial_update source_status newest_orbital_epoch", None),
        ("tle_refresh", "Compatibility element refresh report", "tlemeta", "deprecated_compatibility partial_update mode", None),
        ("launch_refresh", "Launch catalog build report", "launchmeta", "built_at newest_launch_date mode", None),
        ("decay_refresh", "Decay catalog build report", "decaymeta", "built_at newest_confirmed_decay_date satcat_refresh", None)]),
    ("manifest_records", "Tracked manifest declarations", [
        ("scope", "Catalog partition scope", "manifest.scope", "default current_records historical_records", "manifest"),
        ("population", "Catalog population counts", "manifest.counts", "current historical total quarantined", "manifest"),
        ("coverage", "Provider coverage assessment", "manifest.coverage", "expected received accepted complete_source_snapshot", "manifest"),
        ("invariants", "Catalog partition checks", "manifest.invariants", "catalog_partition_holds current_chunk_count_holds history_chunk_count_holds", "manifest"),
        ("taxonomy", "Catalog taxonomy declaration", "manifest.taxonomy", "lifecycle_semantics duplicate_policy rcs_semantics", "manifest"),
        ("lineage", "Input revision provenance", "manifest.provenance", "provider satcat_revision gp_revision", "manifest"),
        ("join_policy", "Catalog intersection policy", "manifest.provenance.gp_join", "satcat_intersection gp_only_excluded_from_tracked_scope policy", "lineage"),
        ("partition", "Publication partition descriptor", "manifest.chunks.*|manifest.history_chunks.*", "id scope count path sha256 bytes", "manifest"),
        ("quarantine", "Quarantine artifact descriptor", "manifest.quarantine", "path sha256 count bytes", "manifest")]),
    ("accounting", "Refresh accounting records", [
        ("table_counts", "Satellite table ingestion totals", "satcatmeta.counts", "bytes records", "satcat_refresh"),
        ("track_counts", "Tracked reconciliation totals", "trackmeta.counts", "expected received accepted duplicates", "tracked_refresh"),
        ("gp_counts", "Orbital element ingestion totals", "gpmeta.counts", "existing added updated omm", "gp_refresh"),
        ("tle_counts", "Compatibility element totals", "tlemeta.counts", "existing fetched rejected sidecar_updated", "tle_refresh"),
        ("launch_counts", "Launch compilation totals", "launchmeta.counts", "satcat_records source_records retained_history", "launch_refresh"),
        ("decay_counts", "Decay compilation totals", "decaymeta.counts", "objects records retained_history", "decay_refresh"),
        ("tag_summary", "Catalog tag enrichment summary", "gpmeta.tag_enrichment", "matched_records unmatched_records tag_map_revision", "gp_refresh"),
        ("source_scope", "Requested orbital source scope", "gpmeta.source_scope", "kind active_group all_debris", "gp_refresh"),
        ("retrieval", "URL retrieval outcome", "gpmeta.urls.*|tlemeta.urls.*|satcatmeta.urls.*", "status last_attempt_at", None)]),
    ("specifications", "Spacecraft profile records", [
        ("profile", "Published spacecraft profile", "profile.*", "name", "profile_file"),
        ("platform", "Spacecraft platform specification", "profile.*.meta", "type bus manufacturer dry_mass_kg launch_mass_kg", "profile"),
        ("orbit", "Profile orbital position", "profile.*.meta.orbit|profile.*.orbit", "latitude longitude altitude", "profile"),
        ("attitude", "Profile attitude declaration", "profile.*.meta.attitude|profile.*.attitude", "roll pitch yaw", "profile"),
        ("envelope", "Profile attitude capability", "profile.*.meta.attitudeCapability|profile.*.attitudeCapability", "minRoll maxRoll minPitch maxPitch canFlyInverted", "profile"),
        ("slot", "Profile orbital slot declaration", "profile.*.meta.orbital_slot|profile.*.orbital_slot", "nominal operational_history", "profile"),
        ("payload", "Radio payload specification", "profile.*.payload", "bandwidth_MHz polarization", "profile"),
        ("footprints", "Footprint feature collection", "profile.*.footprints", "type", "profile")]),
    ("components", "Payload and display records", [
        ("band", "Transponder band specification", "profile.*.payload.transponders.*", "num_36MHz_eq", "payload"),
        ("beam", "Radio beam class specification", "profile.*.payload.transponders.*.beam_classes.*", "beam_peak_eirp_dBW edge_eirp_dBW beam_peak_G_T_dBK", "band"),
        ("frequencies", "Frequency band allocation", "profile.*.payload.frequency_bands_ghz.*", "downlink uplink", "payload"),
        ("feature", "Beam footprint feature", "profile.*.footprints.features.*", "type", "footprints"),
        ("geometry", "Footprint geometry declaration", "profile.*.footprints.features.*.geometry", "type coordinates", "feature"),
        ("asset", "Spacecraft display asset", "display.models.*", "id displayName type description", "display_file"),
        ("asset_files", "Display asset file mapping", "display.models.*.files", "obj mtl glb", "asset"),
        ("texture", "Display texture reference", "display.models.*.textures.*", "path required", "asset")]),
    ("elements", "Published orbit subrecords", [
        ("element_set", "Native orbital element set", "gp.*.element_set", "format epoch native_frame time_scale propagation_theory", "gp_row"),
        ("omm", "Orbit mean-elements message", "gp.*.element_set.omm", "EPOCH REF_FRAME ECCENTRICITY INCLINATION MEAN_MOTION ELEMENT_SET_NO", "element_set"),
        ("orbit_summary", "Satellite catalog orbit summary", "tracked.records.*.satcat_orbit_summary", "period_min inclination_deg perigee_km apogee_km", "tracked_row")])]

COLORS = ["#2563eb", "#047857", "#7c3aed", "#b45309", "#0e7490", "#be185d", "#475569", "#4d7c0f"]

def source_samples(folder):
    result = {}
    for name, pattern in SOURCES.items():
        paths = sorted(folder.glob(pattern))
        if not paths:
            raise ValueError(f"Missing source {pattern}")
        result[name] = []
        for path in paths:
            if name=="tracked" and path.name.endswith("-quarantine.json"): continue
            if path.suffix == ".csv":
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    result[name].append([next(csv.DictReader(stream))])
            else:
                value = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(value,list): value=value[:3]
                if name=="tracked": value=dict(value,records=value["records"][:3])
                result[name].append(value)
    return result

def records(samples, selector):
    result = []
    for path in selector.split("|"):
        source,*keys=path.split(".")
        values=samples[source]
        for key in keys:
            if key=="*":
                values=[x for v in values for x in (v.values() if isinstance(v,dict) else v if isinstance(v,list) else [])]
            else:
                values=[v[key] for v in values if isinstance(v,dict) and key in v]
        result.extend(values)
    return result

def build(folder):
    samples=source_samples(folder)
    nodes=[]; links=[]; memberships=[]
    def attribute(key,field,source):
        return {"id":PREFIX+key+"_attr_"+field,"name":field.replace("_"," "),"sourceFields":source}
    def node(key,title,kind,x,y,width,height,color):
        return dict(id=PREFIX+key,name=title,type=kind,position=dict(x=x,y=y,z=0),
                    size=dict(width=width,height=height),attributes=[],rendering={"class":{
                    "material":"metallic","color":color,"opacity":.16 if kind=="hyperclass" else .95,
                    "borderColor":color},"titleColor":"#142337"})
    def edge(source,verb,target,basis,kind):
        links.append(dict(id=PREFIX+"link_"+source+"_"+target,name=verb,sourceClassId=PREFIX+source,
                    targetClassId=PREFIX+target,allowSelfLink=False,rendering=dict(labelText=verb),sourceEvidence=dict(kind=kind,rule=basis)))
    for index,(key,title,rows) in enumerate(GROUPS):
        x=(index%3-1)*24; y=(1-index//3)*16
        group=node(key,title,"hyperclass",x,y,22.5,14.5,COLORS[index])
        group["children"]=[]
        group["attributes"]=[attribute(key,"Source_locator",["Derived from the source revision, file path and record selector."])]
        if key=="entries":
            group["attributes"].append(attribute(key,"Catalog_identifier",["NORAD_CAT_ID (SATCAT and historical decay); norad_id (other entry sources)."]))
        if key=="refresh":
            for field in ("last_attempt_at","last_success_at","last_status","catalog_revision"):
                assert all(any(field in v for v in records(samples,r[2])) for r in rows)
                group["attributes"].append(attribute(key,field,[r[2]+"."+field for r in rows]))
        nodes.append(group)
        for i,(cid,name,selector,fields,owner) in enumerate(rows):
            n=node(cid,name,"class",x+(i%3-1)*7.0,y+4.25-(i//3)*2.85,3.5,1.8,"#dbeaf4")
            occurrences=records(samples,selector)
            if not occurrences: raise ValueError(selector)
            n["sourceEvidence"]=dict(selector=selector,identity="Source revision, file path and record selector")
            for field in fields.split():
                if not any(isinstance(v,dict) and field in v for v in occurrences):
                    raise ValueError(f"{selector} has no {field}")
                n["attributes"].append(attribute(cid,field,[p+"."+field for p in selector.split("|")]))
            n["parentClassId"]=group["id"]; group["children"].append(n["id"]);nodes.append(n)
            memberships.append(dict(id=PREFIX+"member_"+cid,classId=n["id"],hyperclassId=group["id"]))
            if owner:edge(owner,"contains",cid,selector,"document containment")
    obj=node("space_object","Catalogued Space Object","class",24,-16,5.5,2.6,"#fde68a")
    obj["attributes"]=[attribute("space_object","NORAD_catalog_number",["Normalized positive decimal catalog number across supplied catalog feeds."])]
    nodes.append(obj)
    edge("entries","identifies","space_object","Normalize the positive decimal NORAD catalog ID. Each entry has its own source identity.","observed catalog join")
    edge("platform","may identify","space_object","Profiles contain placeholders and conflicting identifications; resolve only with corroborating evidence.","conditional")
    edge("profile","may use","asset","Curated display association requires independent confirmation.","conditional")
    edge("partition","describes","tracked_file","Match the manifest path and SHA-256 to the partition file.","observed artifact reference")
    edge("quarantine","describes","quarantine_file","Match the manifest path and SHA-256 to the quarantine file.","observed artifact reference")
    for report,doc in (("satcat_refresh","satcat_file"),("tracked_refresh","manifest"),("gp_refresh","gp_file"),("tle_refresh","tle_file"),("launch_refresh","launch_file"),("decay_refresh","decay_file")):
        edge(report,"reports on",doc,"Adjacent dataset sidecar records the outcome for its publication.","sidecar provenance")
    for report in ("gp_refresh","tle_refresh","satcat_refresh"):
        edge(report,"records","retrieval","The sidecar urls map keys retrieval outcomes by URL.","document containment")
    meta=dict(id=MODEL,name=TITLE,purpose="Trace published satellite records, their provenance, and conditional identification across source catalogs.",
              semanticVersion=1,preserveLayout=True,layout=dict(algorithm="grid",mode="grid"),
              regressionTags=["satellite","source-provenance","dense-member-zoom","CONT"],sourceDatasets=SOURCES)
    return {"metadata":meta,"hypergraph":dict(**{"class":nodes},link=links,membership=memberships,inheritance=[])}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources",type=Path,default=ROOT/"data/space/json")
    parser.add_argument("--workspace",type=Path,default=ROOT)
    args=parser.parse_args()
    model=build(args.sources)
    store=DatabaseStore(args.workspace)
    if any(r["id"]==MODEL for r in store.list_structures()):
        current=store.load_snapshot(MODEL)
        if current["rawModel"]!=model: raise SystemExit("Existing structure differs. Audit its revision before applying an update.")
    else:
        store.save_snapshot(MODEL,model,expected_revision="",minimal_collections=True)
    snap=store.load_snapshot(MODEL)
    print(TITLE,snap["metadata"]["revision"],len(snap["model"]["hypergraph"]["class"]),"nodes")
