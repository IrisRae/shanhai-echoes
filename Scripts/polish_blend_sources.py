"""Stage the unified Blender sources and verify their links and geometry."""
import json
import math
from collections import Counter
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Blender"
WORK = ROOT / "Process/VisualPolish"
STAGE = WORK / "staged/Blender"
FILES = ("ShanhaiEchoes.blend", "Nautilus.blend", "PelicanExpress.blend", "Landscape/Landscape.blend")
LANDSCAPE = ("01 | River and terrain", "02 | Weathered formations", "03 | Vegetation",
             "04 | Architecture", "05 | Tour markers")


def open_file(path):
    bpy.ops.wm.open_mainfile(filepath=str(path))
    return bpy.context.scene


def save(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, relative_remap=False)


def retime_scene(scene, source_fps):
    scene.render.fps = 24
    scene.render.fps_base = 1
    scene.frame_end = scene.frame_start + math.ceil((scene.frame_end - scene.frame_start + 1) * 24 / source_fps) - 1


def polish_plumage(obj):
    mesh = obj.data
    branches = {
        "Courier_plumage": "Body", "Courier_cream": "Head", "Courier_feather": "Body",
        "Courier_tail": "Body", "Courier_scarf": "Body", "Courier_teal": "Body",
        "Courier_tire": "Feet", "Courier_canvas": "Body", "Courier_pouch": "Feet",
        "Courier_brass": "Beak", "Courier_beak": "Beak",
    }
    groups = ["Head", "Body", "Beak", "Feet"]
    original = tuple(mesh.materials)
    assignments = [groups.index(branches[original[p.material_index].name.split(".")[0]]) for p in mesh.polygons]
    colors = [tuple(original[p.material_index].node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value)
              if original[p.material_index].node_tree and original[p.material_index].node_tree.nodes.get("Principled BSDF")
              else tuple(original[p.material_index].diffuse_color) for p in mesh.polygons]
    tint = mesh.color_attributes.new(name="Feather and trim colors", type="FLOAT_COLOR", domain="FACE")
    for item, value in zip(tint.data, colors):
        item.color = value
    mesh.materials.clear()
    for group, roughness in zip(groups, (.66, .77, .43, .61)):
        mat = bpy.data.materials.new("Pelican | " + group)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = roughness
        color = nodes.new("ShaderNodeVertexColor")
        color.layer_name = tint.name
        mat.node_tree.links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
        mesh.materials.append(mat)
    for face, group in zip(mesh.polygons, assignments):
        face.material_index = group
    bm = bmesh.new()
    bm.from_mesh(mesh)
    zero = [f for f in bm.faces if f.calc_area() <= 1e-9]
    bmesh.ops.delete(bm, geom=zero, context="FACES")
    bm.to_mesh(mesh)
    bm.free()
    return len(zero)


def texture_uvs(scene):
    completed = []
    for ob in scene.objects:
        if ob.type != "MESH" or ob.data.uv_layers or not ob.data.polygons:
            continue
        if not any(slot.material and slot.material.node_tree and
                   any(node.type == "TEX_IMAGE" and node.image for node in slot.material.node_tree.nodes)
                   for slot in ob.material_slots):
            continue
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=.013)
        bpy.ops.object.mode_set(mode="OBJECT")
        completed.append(ob.name)
    return completed


def bake_static_transforms(scene):
    baked = []
    for ob in scene.objects:
        if ob.type != "MESH" or ob.animation_data or ob.constraints or ob.modifiers:
            continue
        basis = ob.matrix_basis.copy()
        transform = basis.to_3x3().to_4x4()
        if max(abs(transform[i][j] - (i == j)) for i in range(3) for j in range(3)) < 1e-6:
            continue
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        ob.data.transform(transform, shape_keys=True)
        if transform.determinant() < 0:
            ob.data.flip_normals()
        for child in ob.children:
            child.matrix_parent_inverse = transform @ child.matrix_parent_inverse
        ob.matrix_basis = Matrix.Translation(basis.translation)
        baked.append(ob.name)
    return baked


def asset_collection(scene, source_name, name):
    source = bpy.data.collections[source_name]
    asset = bpy.data.collections.new(name)
    asset.asset_mark()
    asset.use_fake_user = True
    copies = {obj: obj.copy() for obj in source.objects}
    for original, clone in copies.items():
        asset.objects.link(clone)
        if original.parent in copies:
            clone.parent = copies[original.parent]
        elif original.name in ("Nautilus", "PelicanExpress"):
            clone.animation_data_clear()
            clone.matrix_parent_inverse = Matrix.Identity(4)
            clone.matrix_basis = Matrix.Identity(4)
    return asset


def grade_preview(scene):
    sun = next(o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN")
    sun.rotation_euler = (math.radians(77), 0, math.radians(-55))
    sun.data.color = (1, .84, .65)
    sun.data.energy = 1.55
    scene.world.use_nodes = True
    nodes = scene.world.node_tree.nodes
    nodes.clear()
    links = scene.world.node_tree.links
    output = nodes.new("ShaderNodeOutputWorld")
    environment = nodes.new("ShaderNodeBackground")
    environment.inputs["Color"].default_value = (.22, .34, .37, 1)
    environment.inputs["Strength"].default_value = .53
    sky = nodes.new("ShaderNodeBackground")
    coord = nodes.new("ShaderNodeTexCoord")
    axis = nodes.new("ShaderNodeSeparateXYZ")
    scale = nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = 4.5
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (.30, .39, .40, 1)
    ramp.color_ramp.elements[1].color = (.003, .010, .014, 1)
    ray = nodes.new("ShaderNodeLightPath")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(coord.outputs["Generated"], axis.inputs[0])
    links.new(axis.outputs["Z"], scale.inputs[0])
    links.new(scale.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], sky.inputs["Color"])
    links.new(ray.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(environment.outputs[0], mix.inputs[1])
    links.new(sky.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs["Surface"])
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -.3
    for name, color, metallic, roughness, emission in (
        ("SignalJade", (.078, .27, .22, 1), .64, .51, 0),
        ("BeaconLight", (.078, .39, .33, 1), .19, .33, 1.4),
    ):
        material = bpy.data.materials[name]
        surface = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        surface.inputs["Base Color"].default_value = color
        surface.inputs["Metallic"].default_value = metallic
        surface.inputs["Roughness"].default_value = roughness
        surface.inputs["Emission Color"].default_value = color
        surface.inputs["Emission Strength"].default_value = emission


master = open_file(SOURCE / FILES[0])
master.frame_set(1)
report = {
    "removed_zero_area_plumage_faces": polish_plumage(bpy.data.objects["PelicanPlumage"]),
    "new_uvs": texture_uvs(master),
    "baked_static_transforms": bake_static_transforms(master),
}
grade_preview(master)
for name in LANDSCAPE:
    bpy.data.collections[name].asset_mark()
asset_collection(master, "Nautilus_Rig", "Asset | Nautilus")
asset_collection(master, "06 | Pelican Express", "Asset | Pelican Express")
bpy.ops.file.pack_all()
save(STAGE / FILES[0])

for name, source_fps, collections in (
    (FILES[1], 30, ("Asset | Nautilus",)),
    (FILES[2], 20, ("Asset | Pelican Express",)),
    (FILES[3], 30, (*LANDSCAPE, "Asset | Nautilus")),
):
    scene = open_file(SOURCE / name)
    retime_scene(scene, source_fps)
    preview_root = bpy.data.objects.get("Nautilus" if name != FILES[2] else "PelicanExpress")
    placement = preview_root.matrix_world.copy() if preview_root else Matrix.Identity(4)
    keep = {o for o in scene.collection.objects if o.type in {"CAMERA", "LIGHT"} or o.name == "PreviewFloor"}
    for obj in list(scene.objects):
        if obj not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)
    for child in list(scene.collection.children):
        scene.collection.children.unlink(child)
    with bpy.data.libraries.load(str(STAGE / FILES[0]), link=True) as (src, dest):
        dest.collections = list(collections)
    for collection in dest.collections:
        if collection.name.startswith("Asset |"):
            inst = bpy.data.objects.new(collection.name.split(" | ")[1], None)
            inst.instance_type = "COLLECTION"
            inst.instance_collection = collection
            scene.collection.objects.link(inst)
            inst.matrix_world = placement
        else:
            scene.collection.children.link(collection)
    bpy.data.libraries[0].filepath = "//../ShanhaiEchoes.blend" if "/" in name else "//ShanhaiEchoes.blend"
    bpy.data.orphans_purge(do_recursive=True)
    scene.frame_set(1)
    save(STAGE / name)


def measure(scene):
    instances = Counter()
    tris = 0
    scene.frame_set(1)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for instance in depsgraph.object_instances:
        obj = instance.object
        if obj.type != "MESH" or obj.hide_render:
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        tris += len(mesh.loop_triangles)
        if obj.name.startswith("MachRing_"):
            instances["mach_rings"] += 1
    return dict(fps=scene.render.fps, triangles=tris, mach_rings=instances["mach_rings"],
                libraries=[lib.filepath for lib in bpy.data.libraries])


report["files"] = {}
for name in FILES:
    scene = open_file(STAGE / name)
    report["files"][name] = measure(scene)
    assert scene.render.fps == 24
    assert report["files"][name]["triangles"] <= 500000
    if name != FILES[2]:
        assert report["files"][name]["mach_rings"] == 5

scene = open_file(STAGE / FILES[2])
rig = next(c for c in bpy.data.collections if c.name == "Asset | Pelican Express")
def pedal_position(frame):
    scene.frame_set(int(frame), subframe=frame % 1)
    for instance in bpy.context.evaluated_depsgraph_get().object_instances:
        if instance.is_instance and instance.object.name.startswith("NearPedal"):
            return instance.matrix_world.translation.copy()
    raise ValueError(f"Missing linked pedal from {rig.name}")

first, half, repeat = (pedal_position(frame) for frame in (1, 24.4, 47.8))
report["crank"] = {"revolution_seconds": 46.8 / 24, "first_frame": 1, "repeat_frame": 47.8,
                   "half_cycle_displacement_m": (first - half).length,
                   "repeat_displacement_m": (first - repeat).length}
assert (first - half).length > .03 and (first - repeat).length < .002, report["crank"]
(WORK / "blender-validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
