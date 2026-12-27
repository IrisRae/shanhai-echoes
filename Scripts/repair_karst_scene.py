"""Stage the same terrain-footing repair in the Blender master and runtime meshes."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "Process/VisualPolish"
STAGE = WORK / "karst"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from karst_footings import outer_ground, seat_footing

GROUPS = ("01 | River and terrain", "02 | Weathered formations", "03 | Vegetation",
          "04 | Architecture", "05 | Tour markers")


def repair():
    terrain = bpy.data.objects["Terrain_Yunji_224m"]
    mountain = bpy.data.objects["Karst_WeatheredColumns"]
    mesh = mountain.data
    terrain_mesh = BVHTree.FromPolygons(
        [terrain.matrix_world @ vertex.co for vertex in terrain.data.vertices],
        [tuple(face.vertices) for face in terrain.data.polygons])

    def ground(x, y):
        hit, _, _, _ = terrain_mesh.ray_cast(Vector((x, y, 200)), Vector((0, 0, -1)), 300)
        return hit.z if hit is not None else outer_ground(x, y)

    before = []
    after = []
    clearances_before = []
    clearances_after = []
    mesh.calc_loop_triangles()
    triangles = len(mesh.loop_triangles)
    world = mountain.matrix_world
    local = world.inverted()
    start = 0
    for sides in (13,) * 36 + (11,) * 40:
        ring_indices = [range(start + ring * sides, start + (ring + 1) * sides) for ring in range(10)]
        rings = [[tuple(world @ mesh.vertices[index].co) for index in indices] for indices in ring_indices]
        original = rings[0].copy()
        clearances_before.extend(z - ground(x, y) for x, y, z in original)
        before.extend(original)
        seat_footing(rings, ground)
        clearances_after.extend(z - ground(x, y) for x, y, z in rings[0])
        after.extend(rings[0])
        for indices, ring in zip(ring_indices[:3], rings[:3]):
            for index, position in zip(indices, ring):
                mesh.vertices[index].co = local @ Vector(position)
        start += 10 * sides
    assert start == len(mesh.vertices), "Unexpected karst topology"
    mesh.update()
    mesh.calc_loop_triangles()
    assert len(mesh.loop_triangles) == triangles == 17856
    assert max(clearances_before) > 6 and max(clearances_after) < -1.79
    assert all(math.isfinite(v) for point in after for v in point)
    return {
        "mountains": 76, "triangles": triangles, "base_vertices": len(before),
        "base_vertices_above_ground_before": sum(value > 0 for value in clearances_before),
        "base_vertices_above_ground_after": sum(value > 0 for value in clearances_after),
        "max_height_above_ground_before_m": max(clearances_before),
        "minimum_burial_after_m": -max(clearances_after),
    }


STAGE.mkdir(exist_ok=True)
master = ROOT / "Blender" / "ShanhaiEchoes.blend"
baseline = WORK / "before/karst" / master.name
bpy.ops.wm.open_mainfile(filepath=str(baseline if baseline.is_file() else master))
result = repair()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(STAGE / master.name), compress=True, relative_remap=False)

# Export from the original environment scene so the FBX retains its instanced plant mesh data.
original = WORK / "before/Blender/Landscape/Landscape.blend"
bpy.ops.wm.open_mainfile(filepath=str(original))
export_result = repair()
assert abs(result["max_height_above_ground_before_m"] - export_result["max_height_above_ground_before_m"]) < .01
bpy.ops.object.select_all(action="DESELECT")
for name in GROUPS:
    for obj in bpy.data.collections[name].objects:
        obj.select_set(True)
bpy.context.view_layer.objects.active = bpy.data.objects["Terrain_Yunji_224m"]
bpy.ops.export_scene.fbx(filepath=str(STAGE / "Environment.fbx"), use_selection=True, bake_anim=False,
    object_types={"MESH", "EMPTY"}, axis_forward="-Z", axis_up="Y", apply_unit_scale=True,
    apply_scale_options="FBX_SCALE_ALL", use_triangles=True, add_leaf_bones=False, path_mode="AUTO",
    colors_type="LINEAR")
bpy.ops.export_scene.gltf(filepath=str(STAGE / "Landscape.glb"), use_selection=True, export_format="GLB",
    export_animations=False, export_cameras=False, export_lights=False)
(STAGE / "footing-validation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
