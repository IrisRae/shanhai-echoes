"""Add Forma cliff ferns to the master scene and refresh the landscape export.

Run:  blender -b Blender/ShanhaiEchoes.blend --python Scripts/add_forma_ferns.py [-- --dry]
The script only appends linked duplicates of the existing Forma fern mesh, keeps every
other object untouched, re-exports Environment.fbx / Landscape.glb with the same options
used by build_environment.py and patches the manifest, inventory and statistics files.
"""
import bpy, csv, json, math, random, statistics, sys
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
BLEND = ROOT / "Blender" / "ShanhaiEchoes.blend"
EXPORT = ROOT / "Blender" / "Landscape" / "export"
ART = ROOT / "Unity" / "Assets" / "Art"
DRY = "--dry" in sys.argv
TARGET = 18
SEED = 20261207
TERRAIN = "Terrain_Yunji_224m"
COLLECTIONS = ["01 | River and terrain", "02 | Weathered formations", "03 | Vegetation",
               "04 | Architecture", "05 | Tour markers"]

scene = bpy.context.scene
deps = bpy.context.evaluated_depsgraph_get()
water = bpy.data.objects["Water_JadeRiver"]
water_z = statistics.median((water.matrix_world @ v.co).z for v in water.data.vertices)

def probe(x, y):
    hit, loc, normal, _index, obj, _matrix = scene.ray_cast(deps, Vector((x, y, 400.0)), Vector((0, 0, -1)))
    if not hit or obj.name != TERRAIN:
        return None
    if loc.z < water_z + 0.08 or normal.z < 0.78:
        return None
    return loc

ferns = sorted((o for o in bpy.data.objects if o.name.startswith("CliffFern_")), key=lambda o: o.name)
forma = [o for o in ferns if o.data.name.startswith("Forma")]
if len(forma) != 6:
    raise SystemExit(f"expected six Forma ferns, found {len(forma)}")
src = forma[0]
src.data.calc_loop_triangles()
per_fern = len(src.data.loop_triangles)
occupied = [o.matrix_world.translation.copy() for o in ferns]
center = sum((o.matrix_world.translation for o in forma), Vector()) / len(forma)
station = Vector((15.3533, 9.0, 0.0))
lifts = []
for o in forma:
    ground = probe(o.location.x, o.location.y)
    if ground:
        lifts.append(o.location.z - ground.z)
lift = statistics.median(lifts) if lifts else 0.0
print("FERN_BASE per_fern=%d lift=%.3f water=%.3f center=%s" % (per_fern, lift, water_z, tuple(round(v, 2) for v in center)))

rng = random.Random(SEED)
placed = []
attempts = 0
while len(placed) < TARGET - len(forma) and attempts < 6000:
    attempts += 1
    anchor, radius = (center, rng.uniform(1.2, 6.5)) if len(placed) % 2 == 0 else (station, rng.uniform(2.6, 7.5))
    angle = rng.uniform(0.0, math.tau)
    x = anchor.x + math.cos(angle) * radius
    y = anchor.y + math.sin(angle) * radius
    ground = probe(x, y)
    if not ground:
        continue
    if any((ground - p).to_2d().length < 0.85 for p in occupied):
        continue
    occupied.append(ground.copy())
    placed.append((ground, rng.uniform(0.0, math.tau), rng.uniform(0.85, 1.45)))

print("FERN_PLACED %d attempts=%d" % (len(placed), attempts))
for ground, yaw, scale in placed:
    print("FERN_NEW x=%.2f y=%.2f z=%.2f yaw=%.1f s=%.2f" % (ground.x, ground.y, ground.z, math.degrees(yaw), scale))
if DRY:
    raise SystemExit(0)

first = len(ferns)
for index, (ground, yaw, scale) in enumerate(placed):
    fern = src.copy()
    fern.data = src.data
    fern.name = "CliffFern_%03d" % (first + index)
    src.users_collection[0].objects.link(fern)
    fern.location = (ground.x, ground.y, ground.z + lift)
    fern.rotation_euler = (src.rotation_euler.x, src.rotation_euler.y, yaw)
    fern.scale = (scale, scale, scale)

bpy.ops.object.select_all(action="DESELECT")
selected = 0
for name in COLLECTIONS:
    for obj in bpy.data.collections[name].objects:
        obj.select_set(True)
        selected += 1
bpy.context.view_layer.objects.active = bpy.data.collections[COLLECTIONS[0]].objects[0]
print("EXPORT_SELECTION %d" % selected)
bpy.ops.export_scene.fbx(filepath=str(EXPORT / "Environment.fbx"), use_selection=True, bake_anim=False,
    object_types={"MESH", "EMPTY"}, axis_forward="-Z", axis_up="Y", apply_unit_scale=True,
    apply_scale_options="FBX_SCALE_ALL", use_triangles=True, add_leaf_bones=False, path_mode="AUTO",
    colors_type="LINEAR")
bpy.ops.export_scene.gltf(filepath=str(EXPORT / "Landscape.glb"), use_selection=True, export_format="GLB",
    export_animations=False, export_cameras=False, export_lights=False)

added = len(placed)
manifest_path = EXPORT / "landscape_manifest.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
stats = manifest["stats"]
stats["trianglesTotalWithInstances"] += added * per_fern
for row in stats["perObject"]:
    if row["name"] == "CliffFern_056":
        row["instances"] += added
stats["vegetation"]["CliffFern"] += added
for ground, yaw, scale in placed:
    manifest["instances"]["VEG_CliffFern"].append({
        "p": [round(ground.x, 5), round(ground.z + lift, 5), round(ground.y, 5)],
        "r": round(-math.degrees(yaw), 4),
        "s": round(scale, 5),
        "scaleXYZ": [round(scale, 5)] * 3,
    })
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

stats_path = ROOT / "Blender" / "Landscape" / "EnvironmentStats.json"
report = json.loads(stats_path.read_text(encoding="utf-8"))
report["triangles_including_instances"] += added * per_fern
report["landscape_triangles"] += added * per_fern
report["by_collection"]["03 | Vegetation"] += added * per_fern
report["counts"]["vegetation_instances"]["CliffFern"] += added
stats_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

inventory = EXPORT / "geometry_inventory.csv"
with inventory.open(encoding="utf-8-sig", newline="") as stream:
    rows = list(csv.reader(stream))
for row in rows[1:]:
    if row and row[0] == "CliffFern_056":
        row[2] = str(int(row[2]) + added)
        row[3] = str(int(row[1]) * int(row[2]))
with inventory.open("w", encoding="utf-8-sig", newline="") as stream:
    csv.writer(stream).writerows(rows)

for name in ("Environment.fbx", "landscape_manifest.json"):
    (ART / name).write_bytes((EXPORT / name).read_bytes())

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_mainfile(compress=True)
print("FERN_DONE added=%d total_ferns=%d landscape_tris=%d" % (added, len(ferns) + added, stats["trianglesTotalWithInstances"]))
