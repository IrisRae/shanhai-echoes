"""Build the mechanical Nautilus asset and bake its Blender preview controls."""
import json
import math
from pathlib import Path
import random
import sys
from zipfile import ZipFile

import bpy
from mathutils import Matrix, Vector


PROJECT = Path(__file__).resolve().parent.parent
SOURCE = PROJECT.parent.parent / "Downloads" / "calibration-lab-main.zip"
if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1:
    SOURCE = Path(sys.argv[sys.argv.index("--") + 1])
HULL_ENTRY = "calibration-lab-main/styles/calibration-lab/sample/hull.glb"
SIGNAL = PROJECT / "Unity" / "Assets" / "Resources" / "NautilusSignal.json"
LAYOUT = PROJECT / "01_graph" / "layout.json"
TAU = 2 * math.pi


def surface(name, color, metallic, roughness, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Emission Color"].default_value = (*color, 1)
    shader.inputs["Emission Strength"].default_value = emission
    return mat, shader.inputs["Emission Strength"]


def group_meshes(name, objects, root, collection):
    vertices = []
    faces = []
    materials = []
    polygon_materials = []
    for obj in objects:
        mesh = obj.data
        slots = []
        source_materials = list(mesh.materials) or [bpy.data.materials["Nautilus | brushed graphite"]]
        for mat in source_materials:
            if mat not in materials:
                materials.append(mat)
            slots.append(materials.index(mat))
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in mesh.vertices)
        for polygon in mesh.polygons:
            faces.append([offset + index for index in polygon.vertices])
            polygon_materials.append((slots[min(polygon.material_index, len(slots) - 1)], polygon.use_smooth))
    merged = make_mesh(name, vertices, faces, materials, root, collection)
    for polygon, (material_index, smooth) in zip(merged.data.polygons, polygon_materials):
        polygon.material_index = material_index
        polygon.use_smooth = smooth
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    return merged


def make_mesh(name, vertices, faces, materials, parent, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.parent = parent
    for mat in materials:
        mesh.materials.append(mat)
    return obj


def hull_bounds(objects):
    points = [obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box]
    return (
        Vector([min(point[i] for point in points) for i in range(3)]),
        Vector([max(point[i] for point in points) for i in range(3)]),
    )


def add_tube(vertices, faces, material_ids, points, radii, sides, material_index):
    offset = len(vertices)
    for i, (point, radius) in enumerate(zip(points, radii)):
        tangent = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        normal = tangent.cross(Vector((0, 0, 1)))
        if normal.length_squared < 0.001:
            normal = tangent.cross(Vector((0, 1, 0)))
        normal.normalize()
        binormal = tangent.cross(normal)
        for side in range(sides):
            a = TAU * side / sides
            vertices.append(point + radius * (math.cos(a) * normal + math.sin(a) * binormal))
    for ring in range(len(points) - 1):
        for side in range(sides):
            following = (side + 1) % sides
            a = offset + ring * sides
            b = a + sides
            faces.append((a + side, a + following, b + following, b + side))
            material_ids.append(material_index[ring] if isinstance(material_index, list) else material_index)
    end = offset + (len(points) - 1) * sides
    faces.append(tuple(offset + side for side in reversed(range(sides))))
    faces.append(tuple(end + side for side in range(sides)))
    cap_index = material_index[-1] if isinstance(material_index, list) else material_index
    material_ids.extend((cap_index, cap_index))


def create_arm(index, front, low, high, root, collection, materials):
    side = -1 if index < 4 else 1
    row = index % 4
    mount = Vector((side * (0.29 + row * 0.27), front + 0.75 + 0.13 * row,
                    low + (high - low) * (0.43 - 0.049 * row)))
    vertices = []
    faces = []
    material_ids = []
    points = []
    radii = []
    rings = 39
    for ring in range(rings):
        t = ring / (rings - 1)
        spread = (0.39 + 0.34 * row) * math.sin(t * 1.8)
        swept_tip = 0.32 * math.sin(t * TAU * 0.64)
        points.append(Vector((
            side * (spread - 0.24 * t ** 3),
            -(3.02 - 0.18 * row) * t + swept_tip,
            -(0.36 + 0.16 * row) * t + (0.20 + 0.074 * row) * math.sin(t * TAU * 0.78),
        )))
        rib = 1.0 + (0.22 if ring % 3 == 0 else 0.0)
        radii.append((0.185 - row * 0.012) * (1.0 - t) ** 0.65 * rib + 0.023)
    bands = [1 if j % 3 == 0 else 0 for j in range(rings - 1)]
    add_tube(vertices, faces, material_ids, points, radii, 11, bands)
    rail_points = [point + Vector((0, 0, radii[j] * 0.93)) for j, point in enumerate(points)]
    add_tube(vertices, faces, material_ids, rail_points, [0.021] * rings, 6, 2)

    arm = make_mesh(f"Arm_{index + 1:02d}", vertices, faces, materials, root, collection)
    arm.location = mount
    for polygon, index in zip(arm.data.polygons, material_ids):
        polygon.material_index = index
        polygon.use_smooth = len(polygon.vertices) == 4
    return arm


def create_signal_core(front, low, high, root, collection, materials):
    vertices = []
    faces = []
    ids = []
    center_z = low + (high - low) * 0.48
    for radius, thickness, y, material in (
        (0.59, 0.091, front + 0.53, 1),
        (0.46, 0.044, front + 0.49, 2),
        (0.32, 0.031, front + 0.48, 0),
    ):
        points = [
            Vector((radius * math.cos(a * TAU / 48), y, center_z + radius * math.sin(a * TAU / 48)))
            for a in range(49)
        ]
        add_tube(vertices, faces, ids, points, [thickness] * len(points), 8, material)
    for i in range(8):
        angle = TAU * i / 8
        direction = Vector((math.cos(angle), 0, math.sin(angle)))
        center = Vector((0, front + 0.49, center_z))
        add_tube(vertices, faces, ids, [center + direction * d for d in (0.18, 0.37, 0.52)],
                 [0.028, 0.023, 0.018], 6, 2)
    core = make_mesh("Signal_Core", vertices, faces, materials, root, collection)
    for polygon, index in zip(core.data.polygons, ids):
        polygon.material_index = index
        polygon.use_smooth = len(polygon.vertices) == 4
    return core


def create_mach_rings(root, collection, signal):
    nozzle = bpy.data.objects.new("MachNozzle", None)
    collection.objects.link(nozzle)
    nozzle.parent = root
    # Terminal lip of jet__thruster_02_nozzle in the unmodified source mesh.
    nozzle.location = (.393, 4.70, -1.05)
    nozzle.empty_display_size = .32
    nozzle["tail_axis"] = "local +Y, opposite the -Y bow"
    for i, (distance, radius) in enumerate(((.30,.36),(1.10,.47),(2.00,.55),(2.95,.60),(4.0,.62))):
        vertices, faces, ids = [], [], []
        hue = ((.29,.96,1.0),(.12,.72,1.0),(.34,.57,1.0),(.56,.47,1.0),(.74,.54,1.0))[i]
        mat, light = surface(f"Mach_Signal_{i+1:02d}",hue,.12,.28,2.5)
        edge, _ = surface(f"Mach_HotLip_{i+1:02d}",(.76,.97,1),.05,.3,3.1)
        # Annular luminous waist and three thin curved filaments connect the shock cells.
        def circle(y, r, thickness, material_id):
            points = [Vector((r*math.cos(TAU*j/48),y,r*math.sin(TAU*j/48))) for j in range(49)]
            add_tube(vertices,faces,ids,points,[thickness]*49,8,material_id)
        circle(0,radius,.071-i*.003,0)
        circle(-.068,radius*.94,.032,1)
        for j in range(3):
            points=[]
            for k in range(11):
                t=k/10
                theta=TAU*j/3+.12*math.sin(t*math.pi)+.25*i
                rad=radius*(1-.59*math.sin(math.pi*t))
                points.append(Vector((rad*math.cos(theta),t*(.64+.06*i),rad*math.sin(theta))))
            add_tube(vertices,faces,ids,points,[.016]*len(points),5,0)
        ring=make_mesh(f"MachRing_{i+1:02d}",vertices,faces,[mat,edge],nozzle,collection)
        ring.location=(0,distance,0)
        for poly,index in zip(ring.data.polygons,ids):
            poly.material_index=index
            poly.use_smooth=True
        for j in range(0,len(signal["frames"])+1,2):
            sample=signal["frames"][(j-2*i)%len(signal["frames"])]
            f=1+round(30*j/signal["sampleHz"])
            wave=.78+.22*sample["glow"]
            light.default_value=(2+5*sample["glow"])*(1-.075*i)
            light.keyframe_insert(data_path="default_value",frame=f)
            mat.diffuse_color=tuple(channel*wave for channel in hue)+(1,)
            mat.keyframe_insert(data_path="diffuse_color",frame=f)
            amplitude=.94+.12*sample["pulse"]
            ring.scale=(amplitude,1,amplitude)
            ring.keyframe_insert(data_path="scale",frame=f)
    return nozzle


def create_neural_cloud(root, collection, asset_dir):
    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    neurons = layout["nodes"]
    links = layout["links"]
    assert len(neurons) == 6000 and len(links) == 60000
    assert all(0 <= a < len(neurons) and 0 <= b < len(neurons) for a, b, _ in links)
    anchor = bpy.data.objects.new("NeuralCloudAnchor", None)
    collection.objects.link(anchor)
    anchor.parent = root
    anchor.location = (0, 0.54, 0.17)
    anchor.empty_display_size = 0.28
    anchor["dataset"] = "MaleCNS v1.0, CC BY 4.0, 6000 of 166700 neurons"
    anchor["edges_in_sample"] = 60000
    anchor["visible_edge_count"] = 3072
    center = Vector(layout["center"])
    # The local plane of the spiral is YZ. The original visual lobes
    # span its length and remain visible from both sides of the shell.
    centered = [(Vector(node["p"]) - center) * 2.45 for node in neurons]
    places = [Vector((p.z, -p.x, p.y)) for p in centered]

    palette = [
        surface("Neural_Cyan", (.028, .61, .84), .03, .38, 3.5),
        surface("Neural_Ice", (.13, .84, .92), .02, .37, 3.6),
        surface("Neural_Jade", (.032, .65, .37), .02, .40, 3.0),
        surface("Neural_Saffron", (.98, .39, .055), .02, .40, 3.9),
        surface("Neural_Pink", (.90, .16, .37), .02, .40, 3.4),
    ]
    kind = {"cb_intrinsic": 0, "ol_intrinsic": 0, "ol_sensory": 1, "visual_projection": 1,
            "visual_centrifugal": 1, "cb_sensory": 2, "sensory_ascending": 2, "vnc_sensory": 2,
            "vnc_motor": 3, "cb_motor": 3, "descending_neuron": 3, "cb_endocrine": 4, "cb_efferent": 4}
    vertices, faces, material_ids = [], [], []
    offsets = ((1,1,1), (1,-1,-1), (-1,1,-1), (-1,-1,1))
    for i, (point, cell) in enumerate(zip(places, neurons)):
        radius = .0084 + .0085 * min(1, math.log1p(cell["deg"]) / 8)
        start = len(vertices)
        vertices.extend(point + radius * Vector(d) for d in offsets)
        faces.extend(tuple(start + k for k in face) for face in ((0,2,1), (0,1,3), (0,3,2), (1,2,3)))
        material_ids.extend([kind.get(cell["cls"], 2)] * 4)
    nodes = make_mesh("Neural_Nodes", vertices, faces, [p[0] for p in palette], anchor, collection)
    nodes.data.polygons.foreach_set("material_index", material_ids)

    def unity_coords(point):
        x, y, z = point
        return {"x": round(x, 5), "y": round(z, 5), "z": round(y, 5)}

    selected = random.Random(411).sample(links, 3072)
    ends = [unity_coords(places[index]) for a, b, _ in selected for index in (a, b)]
    edge_output = SIGNAL.parent / "NeuralEdges.json"
    visible_edges = [{"source": neurons[a]["id"], "target": neurons[b]["id"], "weight": w}
                     for a, b, w in selected]
    edge_output.write_text(json.dumps({"endpoints": ends, "edges": visible_edges}, separators=(",", ":")) + "\n", encoding="utf-8")
    (asset_dir / "neural_sources.json").write_text(json.dumps({
        "dataset": "MaleCNS v1.0",
        "credits": "FlyEM (HHMI Janelia), University of Cambridge, MRC Laboratory of Molecular Biology and Google Research",
        "license": "CC BY 4.0",
        "citation": "Berg S, Beckett IR, Costa M, et al. Sexual dimorphism in the complete Drosophila male central nervous system connectome. Cell. 2026;189(18):5504-5526.e15. doi:10.1016/j.cell.2026.08.015.",
        "dataset_site": "https://male-cns.janelia.org/download/",
        "neuron_count_full": 166700, "edge_count_full": 25088107,
        "edge_count_scope": "Nonzero weighted directed connections in the fly.ai computation graph.",
        "neuron_count_layout": len(neurons), "edge_count_layout": len(links), "edge_count_drawn": len(selected),
        "visible_edge_sampling_seed": 411,
        "layout_input": "01_graph/layout.json",
        "node_axes": "Layout centered, rotated to preserve anatomical directions on shell side view, scaled by 2.45",
        "anchor_blender_m": list(anchor.location),
        "signal": "Offline fly.ai connectome LIF reproduction, synthesized visual stimulus, sampled at 10 Hz. Controls are artistic mappings of activity."
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Two crossed thin ribbons per connection keep the graph visible at
    # oblique angles. A moving UV pulse uses the same cached signal envelope.
    vertices, faces, uv = [], [], []
    for i, (a, b, _) in enumerate(selected):
        start, end = places[a], places[b]
        d = end - start
        if d.length_squared < 1e-7:
            continue
        d.normalize()
        v = d.cross(Vector((1, 0, 0)))
        if v.length_squared < .01:
            v = d.cross(Vector((0, 1, 0)))
        v.normalize()
        u = d.cross(v)
        phase = (i * .618034) % 1
        for n in (u * .0011, v * .0011):
            offset = len(vertices)
            vertices.extend((start + n, start - n, end - n, end + n))
            faces.append((offset, offset + 1, offset + 2, offset + 3))
            uv.extend((0, phase, 0, phase, 1, phase, 1, phase))
    material, _ = surface("Neural_TravelingPulse", (.055, .63, .7), 0, .5, 1.0)
    nt = material.node_tree
    emission = nt.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (.016, .71, .78, 1)
    nt.links.new(emission.outputs[0], nt.nodes.get("Material Output").inputs["Surface"])
    tex = nt.nodes.new("ShaderNodeTexCoord")
    separate = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tex.outputs["UV"], separate.inputs[0])
    where = nt.nodes.new("ShaderNodeMath")
    where.operation = "ADD"
    nt.links.new(separate.outputs["X"], where.inputs[0])
    nt.links.new(separate.outputs["Y"], where.inputs[1])
    time = nt.nodes.new("ShaderNodeValue")
    movement = time.outputs[0].driver_add("default_value").driver
    movement.type = "SCRIPTED"
    movement.expression = "-frame/52"
    shift = nt.nodes.new("ShaderNodeMath")
    shift.operation = "ADD"
    nt.links.new(where.outputs[0], shift.inputs[0])
    nt.links.new(time.outputs[0], shift.inputs[1])
    phase = nt.nodes.new("ShaderNodeMath")
    phase.operation = "PINGPONG"
    phase.inputs[1].default_value = .5
    nt.links.new(shift.outputs[0], phase.inputs[0])
    sharp = nt.nodes.new("ShaderNodeMath")
    sharp.operation = "POWER"
    sharp.inputs[1].default_value = 5
    boosted = nt.nodes.new("ShaderNodeMath")
    boosted.operation = "MULTIPLY_ADD"
    boosted.inputs[1].default_value = 2
    boosted.inputs[2].default_value = .12
    nt.links.new(phase.outputs[0], sharp.inputs[0])
    nt.links.new(sharp.outputs[0], boosted.inputs[0])
    nt.links.new(boosted.outputs[0], emission.inputs["Strength"])
    ribbons = make_mesh("Neural_AnimatedSynapses", vertices, faces, [material], anchor, collection)
    ribbons.data.uv_layers.new(name="TravelAndPhase").data.foreach_set("uv", uv)
    ribbons["offline_animation_only"] = True
    return ribbons, boosted.inputs[1]


def animate_readout(arms, emission, signal, scene, propagation):
    scene.render.fps = 30
    scene.frame_start = 1
    samples = signal["frames"]
    sample_hz = signal["sampleHz"]
    duration = len(samples) / sample_hz
    scene.frame_end = round(duration * scene.render.fps)
    for index, sample in enumerate([*samples, samples[0]]):
        t = index / sample_hz
        frame = 1 + round(t * scene.render.fps)
        for i, arm in enumerate(arms):
            phase = TAU * 9 * t / duration - (i % 4) * 0.77
            side = -1 if i < 4 else 1
            arm.rotation_euler.x = math.sin(phase) * (0.079 + 0.14 * sample["pulse"])
            arm.rotation_euler.y = side * 0.046 * math.cos(phase)
            arm.rotation_euler.z = 0.13 * sample["turn"] + side * (0.03 + 0.11 * sample["pulse"])
            arm.keyframe_insert(data_path="rotation_euler", frame=frame, group="Baked neural signals")
        emission.default_value = 1.05 + 4.6 * sample["glow"]
        emission.keyframe_insert(data_path="default_value", frame=frame)
        propagation.default_value = 62.0 + 440.0 * sample["pulse"]
        propagation.keyframe_insert(data_path="default_value", frame=frame)
    scene.timeline_markers.new("MaleCNS cached signals, 10 Hz", frame=1)
    scene.frame_set(1)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16

    collection = bpy.data.collections.new("Nautilus_Rig")
    scene.collection.children.link(collection)
    root = bpy.data.objects.new("Nautilus", None)
    collection.objects.link(root)
    root.empty_display_type = "ARROWS"
    root.empty_display_size = 1.4
    root["reference_heading"] = "Blender -Y, Z up"
    root["rig_source"] = "Calibration Lab, MIT, Star Dinosaur (2026)"
    root["signal_source"] = "MaleCNS v1.0, local fly.ai digital simulation, CC BY 4.0"
    root["signal_period_seconds"] = 12.0

    asset_dir = PROJECT / "Process" / "Nautilus"
    asset_dir.mkdir(parents=True, exist_ok=True)
    hull_file = asset_dir / "hull.glb"
    with ZipFile(SOURCE) as archive:
        for entry in (HULL_ENTRY, "calibration-lab-main/LICENSE", "calibration-lab-main/CREDITS.md",
                      "calibration-lab-main/LICENSE-THIRD-PARTY"):
            (asset_dir / Path(entry).name).write_bytes(archive.read(entry))
    with ZipFile(PROJECT.parent / "fly.ai-main.zip") as archive:
        (asset_dir / "fly.ai-LICENSE").write_bytes(archive.read("fly.ai-main/LICENSE"))
    bpy.ops.import_scene.gltf(filepath=str(hull_file))
    imported = [obj for obj in scene.objects if obj.type == "MESH"]
    if not imported:
        raise RuntimeError(f"No hull meshes imported from {hull_file}")

    old_to_new = Matrix.Rotation(math.pi / 2, 4, "Z")
    for obj in imported:
        obj.matrix_world = old_to_new @ obj.matrix_world
    bpy.context.view_layer.update()
    lo, hi = hull_bounds(imported)
    scale = 5.35 / (hi.x - lo.x)
    center = (lo + hi) / 2
    transform = Matrix.Scale(scale, 4) @ Matrix.Translation(-center)
    for obj in imported:
        obj.matrix_world = transform @ obj.matrix_world
    bpy.context.view_layer.update()
    lo, hi = hull_bounds(imported)

    armor, _ = surface("Nautilus | basalt ceramic", (0.07, 0.109, 0.128), 0.68, 0.34)
    lite, _ = surface("Nautilus | champagne titanium", (0.38, 0.285, 0.171), 0.78, 0.27)
    bronze, _ = surface("Nautilus | weathered brass", (0.32, 0.125, 0.051), 0.84, 0.31)
    steel, _ = surface("Nautilus | brushed graphite", (0.154, 0.195, 0.214), 0.79, 0.33)
    dark, _ = surface("Nautilus | cavity black", (0.018, 0.031, 0.039), 0.58, 0.43)
    lens, _ = surface("Nautilus | iris glass", (0.024, 0.188, 0.152), 0.40, 0.19, 0.46)
    aqua, emission = surface("Nautilus | teal signal", (0.024, 0.75, 0.53), 0.29, 0.23, 1.05)
    replacements = {
        "white": lite, "titanium": steel, "ceramic": armor, "steel": steel,
        "brass": bronze, "ceramic.002": dark, "liner": dark, "accent": aqua,
    }
    for obj in imported:
        for slot in obj.material_slots:
            previous = slot.material.name if slot.material else ""
            slot.material = replacements.get(previous, steel)
            if "iris_glow" in obj.name:
                slot.material = aqua
            elif "pupil_lens" in obj.name:
                slot.material = lens

    groups = {name: [obj for obj in imported if obj.name.partition("__")[0] == name]
              for name in ("shell", "core", "eye", "hood", "jet")}
    for name, parts in groups.items():
        section = group_meshes(f"Hull_{name.title()}", parts, root, collection)
        if name in {"shell", "core", "hood"}:
            modifier = section.modifiers.new("Hull retopology budget", "DECIMATE")
            modifier.ratio = {"shell": .52, "core": .46, "hood": .48}[name]
            bpy.context.view_layer.objects.active = section
            bpy.ops.object.modifier_apply(modifier=modifier.name)

    new_materials = (dark, bronze, aqua)
    arms = [create_arm(i, lo.y, lo.z, hi.z, root, collection, new_materials) for i in range(8)]
    create_signal_core(lo.y, lo.z, hi.z, root, collection, new_materials)
    synapses, propagation = create_neural_cloud(root, collection, asset_dir)
    with SIGNAL.open(encoding="utf-8") as stream:
        signal = json.load(stream)
    create_mach_rings(root, collection, signal)
    animate_readout(arms, emission, signal, scene, propagation)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in collection.objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.context.view_layer.update()
    blend_dir = PROJECT / "Blender"
    export_dir = PROJECT / "Unity" / "Assets" / "Art"
    blend_dir.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    meshes = [obj for obj in collection.objects if obj.type == "MESH"]
    for obj in meshes:
        obj.data.calc_loop_triangles()
    mesh_bounds = hull_bounds(meshes)
    eyes = bpy.data.objects["Hull_Eye"]
    eye_lo, eye_hi = hull_bounds([eyes])
    hull_front = (eye_lo.y + eye_hi.y) / 2
    assert hull_front < -0.65, "The eyes must face the Blender -Y axis."
    angles = []
    for frame in (1, 76, 151, 226, 360):
        scene.frame_set(frame)
        angles.append([frame, *[round(value, 4) for value in arms[0].rotation_euler]])
    assert len({tuple(sample[1:]) for sample in angles}) >= 4, "Arm rig does not animate."
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_dir / "Nautilus.blend"), compress=True)
    synapses.select_set(False)
    bpy.ops.export_scene.fbx(
        filepath=str(export_dir / "Nautilus.fbx"), use_selection=True,
        object_types={"EMPTY", "MESH"}, bake_anim=False, axis_forward="-Z", axis_up="Y",
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL", use_mesh_modifiers=True,
        add_leaf_bones=False, use_triangles=True,
    )

    report = {
        "heading": "-Y",
        "up": "+Z",
        "hull_width_m": round(hi.x - lo.x, 3),
        "eye_midpoint_y_m": round(hull_front, 3),
        "rest_pose_bounds_m": [[round(value, 3) for value in bound] for bound in mesh_bounds],
        "mesh_count": len(meshes),
        "vertex_count": sum(len(obj.data.vertices) for obj in meshes),
        "face_count": sum(len(obj.data.polygons) for obj in meshes),
        "triangle_count": sum(len(obj.data.loop_triangles) for obj in meshes),
        "triangle_count_fbx": sum(len(obj.data.loop_triangles) for obj in meshes if obj != synapses),
        "visible_neurons": 6000,
        "visible_synapses": 3072,
        "signal_samples": len(signal["frames"]),
        "arm_sample_angles_rad": angles,
        "blender_version": bpy.app.version_string,
    }
    (asset_dir / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()

