"""Render the six authored views and four cinematic inserts from the staged master."""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "Process/VisualPolish"
STILLS = ROOT / "Media/Renders/Polished"
SCENE = bpy.context.scene


def setup(samples, engine="CYCLES"):
    SCENE.render.engine = engine
    SCENE.render.resolution_x = 1920
    SCENE.render.resolution_y = 1080
    SCENE.render.resolution_percentage = 100
    SCENE.render.image_settings.media_type = "IMAGE"
    SCENE.render.image_settings.file_format = "PNG"
    SCENE.render.image_settings.color_mode = "RGB"
    SCENE.render.image_settings.compression = 15
    SCENE.render.use_sequencer = False
    SCENE.render.use_persistent_data = True
    if engine == "CYCLES":
        SCENE.cycles.samples = samples
        SCENE.cycles.use_denoising = True
        cycles = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA"):
            try:
                cycles.compute_device_type = backend
                cycles.refresh_devices()
                for device in cycles.devices:
                    device.use = device.type == backend
                if any(device.use for device in cycles.devices):
                    SCENE.cycles.device = "GPU"
                    break
            except (RuntimeError, TypeError):
                continue
    else:
        SCENE.eevee.taa_render_samples = samples

    layer = SCENE.view_layers[0]
    layer.use_pass_mist = True
    mist = SCENE.world.mist_settings
    mist.start, mist.depth, mist.falloff = 38, 330, "QUADRATIC"
    composite = bpy.data.node_groups.new("Ink-wash aerial perspective", "CompositorNodeTree")
    SCENE.compositing_node_group = composite
    composite.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    nodes, links = composite.nodes, composite.links
    images = nodes.new("CompositorNodeRLayers")
    color = nodes.new("ShaderNodeMix")
    color.data_type = "RGBA"
    color.inputs[7].default_value = (.21, .30, .29, 1)
    opacity = nodes.new("ShaderNodeMath")
    opacity.operation = "MULTIPLY"
    opacity.inputs[1].default_value = .70
    output = nodes.new("NodeGroupOutput")
    links.new(images.outputs["Mist"], opacity.inputs[0])
    links.new(opacity.outputs[0], color.inputs[0])
    image = images.outputs["Image"]
    if engine != "CYCLES":
        denoise = nodes.new("CompositorNodeDenoise")
        links.new(image, denoise.inputs["Image"])
        image = denoise.outputs["Image"]
    links.new(image, color.inputs[6])
    links.new(color.outputs[2], output.inputs["Image"])


def stills():
    STILLS.mkdir(parents=True, exist_ok=True)
    views_path = ROOT / "Blender/Landscape/CameraViews.json"
    views = json.loads(views_path.read_text(encoding="utf-8-sig"))
    camera = bpy.data.objects.new("Authored still camera", bpy.data.cameras.new("Authored still camera"))
    SCENE.collection.objects.link(camera)
    ship = bpy.data.objects["Nautilus"]
    hero_view = next(view for view in views if view["name"] == "Nautilus")
    target = Vector(hero_view["target"])
    hero_frame = 1
    nearest = float("inf")
    for frame in range(1, SCENE.frame_end + 1, 6):
        SCENE.frame_set(frame)
        distance = (ship.matrix_world.translation - target).length_squared
        if distance < nearest:
            nearest, hero_frame = distance, frame
    SCENE.timeline_markers.clear()
    SCENE.camera = camera
    evidence = []
    for index, view in enumerate(views[:6], 1):
        frame = hero_frame if view["name"] == "Nautilus" else 97
        SCENE.frame_set(frame)
        camera.location = view["camera"]
        camera.rotation_euler = (Vector(view["target"]) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.lens = view["lens"]
        path = STILLS / f"{index:02d}_{view['name'].lower()}.png"
        SCENE.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        evidence.append({"view": view["name"], "source_frame": frame, "file": path.name})
    (WORK / "stills.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")


def shots(test=False):
    inserts = (("river", 37), ("pelican", 265), ("armillary", 745), ("nautilus", 963))
    for label, start in (inserts[:1] if test else inserts):
        directory = WORK / ("cinematic-test" if test else "cinematic-final") / label
        directory.mkdir(parents=True, exist_ok=True)
        SCENE.frame_start, SCENE.frame_end = start, start + (2 if test else 47)
        SCENE.render.filepath = str(directory / "frame_")
        bpy.ops.render.render(animation=True)


def report_stills():
    folder = WORK / "report-scenes"
    folder.mkdir(parents=True, exist_ok=True)
    plan = json.loads((ROOT / "Process/Walkthrough/shot_list.json").read_text(encoding="utf-8-sig"))
    for shot in plan["stills"]:
        SCENE.frame_set(shot["frame"])
        SCENE.camera = bpy.data.objects[shot["camera"]]
        SCENE.render.filepath = str(folder / shot["image"])
        bpy.ops.render.render(write_still=True)


mode = sys.argv[sys.argv.index("--") + 1]
if mode == "stills":
    setup(32)
    stills()
elif mode == "report-stills":
    setup(32)
    report_stills()
elif mode in ("shots", "shot-test"):
    setup(24, "BLENDER_EEVEE")
    shots(mode == "shot-test")
else:
    raise ValueError(mode)
