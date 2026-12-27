"""Build and render the 66-second Blender camera tour. All coordinates are in metres."""
import argparse
import bisect
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
LAND = ROOT / "Blender/Landscape"
COMBINED = ROOT / "Blender/ShanhaiEchoes.blend"
PROCESS = ROOT / "Process/Walkthrough"
MEDIA = ROOT / "Media"
FPS = 24
LENGTH = 66


def frame(second):
    return 1 + round(second * FPS)


def retime(owner, source_fps, loop=True):
    animation = owner.animation_data
    if not animation or not animation.action:
        return
    action = animation.action
    slot = animation.action_slot
    animation.action = None
    track = animation.nla_tracks.new()
    strip = track.strips.new("Source timing", 1, action)
    if slot:
        strip.action_slot = slot
    strip.scale = FPS / source_fps
    if loop:
        strip.repeat = math.ceil(frame(LENGTH) / max(1, strip.frame_end - strip.frame_start))


def attach_pelican(scene):
    with bpy.data.libraries.load(str(ROOT / "Blender/PelicanExpress.blend"), link=False) as (src, dest):
        dest.objects = [name for name in src.objects if name != "PreviewFloor" and not name.startswith(("Camera", "Area", "Sun", "Light"))]
    loaded = {obj.name: obj for obj in dest.objects if obj}
    rider = loaded["PelicanExpress"]
    collection = bpy.data.collections.new("06 | Pelican Express")
    scene.collection.children.link(collection)
    for obj in loaded.values():
        ancestor = obj
        while ancestor and ancestor != rider:
            ancestor = ancestor.parent
        if ancestor == rider:
            collection.objects.link(obj)
            retime(obj, 20)
    return rider


def key(obj, prop, value, at):
    setattr(obj, prop, value)
    obj.keyframe_insert(prop, frame=at, group="Cinematic movement")


def create_camera(scene, name, lens):
    data = bpy.data.cameras.new(name)
    data.lens, data.clip_start, data.clip_end = lens, .045, 1200
    camera = bpy.data.objects.new(name, data)
    scene.collection.objects.link(camera)
    return camera


def camera_key(camera, sec, eye, focus):
    eye = Vector(eye)
    key(camera, "location", eye, frame(sec))
    rot = (Vector(focus) - eye).to_track_quat("-Z", "Y").to_euler()
    rot.make_compatible(camera.rotation_euler)
    key(camera, "rotation_euler", rot, frame(sec))


def add_shot(scene, index, name, lens, poses):
    cam = create_camera(scene, f"SHOT {index:02} | {name}", lens)
    for sec, eye, focus in poses:
        camera_key(cam, sec, eye, focus)
    marker = scene.timeline_markers.new(f"{index:02} | {name}", frame=frame(poses[0][0]))
    marker.camera = cam
    return cam


def route_sample(points, cumulative, distance):
    distance = min(max(0, distance), cumulative[-1] - 1e-6)
    index = min(bisect.bisect_right(cumulative, distance) - 1, len(points) - 2)
    vec = points[index + 1] - points[index]
    f = (distance - cumulative[index]) / vec.length
    return points[index] + f * vec, vec.normalized()


def refresh_nautilus(scene):
    old = scene.objects["Nautilus"]
    anchor, rotation = old.location.copy(), old.rotation_euler.copy()
    old_group = old.users_collection[0]
    for obj in list(old_group.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(old_group)
    with bpy.data.libraries.load(str(ROOT / "Blender/Nautilus.blend"), link=False) as (src,dest):
        dest.collections=["Nautilus_Rig"]
    group=dest.collections[0]
    scene.collection.children.link(group)
    ship=group.objects["Nautilus"]
    ship.location, ship.rotation_euler=anchor, rotation
    return ship


def bake_flight(scene, ship):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from flight_sample import make_sample, load_ground
    clip=make_sample()
    (ROOT/"Process/Nautilus/flight_sample.json").write_text(json.dumps(clip,indent=1),encoding="utf-8")
    points=[Vector((s["position"][0],s["position"][2],s["position"][1])) for s in clip["samples"]]
    previous=ship.rotation_euler.copy()
    camera_poses=[]
    ground=load_ground()
    for i,(s,p) in enumerate(zip(clip["samples"],points)):
        t=s["t"]
        velocity=points[min(i+1,len(points)-1)]-points[max(i-1,0)]
        tangent=velocity.normalized()
        rotation=tangent.to_track_quat("-Y","Z").to_euler()
        rotation.make_compatible(previous)
        key(ship,"rotation_euler",rotation,frame(t))
        key(ship,"location",p,frame(t))
        previous=rotation
        if 37<=t<=47 and (i%2==0):
            f=Vector((tangent.x,tangent.y,0)).normalized()
            side=Vector((f.y,-f.x,0))
            eye=p+side*23.5-f*9+Vector((0,0,6.8))
            eye.z=max(eye.z,ground(eye.x,eye.y)+4)
            focus=p-f*1.55+Vector((0,0,-.85))
            camera_poses.append((t,eye,focus))
    ship["flight_sample_seed"]=clip["seed"]
    return camera_poses


def prepare():
    bpy.ops.wm.open_mainfile(filepath=str(LAND / "Landscape.blend"))
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    nautilus=refresh_nautilus(scene)
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, frame(LENGTH) - 1
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    PROCESS.mkdir(parents=True, exist_ok=True)
    (MEDIA / "Renders").mkdir(parents=True, exist_ok=True)
    rider = attach_pelican(scene)
    route = json.loads((LAND / "export/Route.json").read_text(encoding="utf-8-sig"))
    points = [Vector((p["x"], p["z"], p["y"] + .012)) for p in route["bikeRoute"]]
    cumulative = [0.0]
    for a, b in zip(points, points[1:]):
        cumulative.append(cumulative[-1] + (b - a).length)
    spec = json.loads((ROOT / "Process/PelicanExpress/model_audit.json").read_text(encoding="utf-8-sig"))
    speed = spec["travel_speed_mps"]
    for idx, p in enumerate(points):
        tang = points[min(len(points) - 1, idx + 1)] - points[max(0, idx - 1)]
        at = frame(cumulative[idx] / speed)
        key(rider, "rotation_euler", (0, 0, -math.atan2(tang.x, tang.y)), at)
        key(rider, "location", p, at)

    for obj in [*nautilus.children_recursive,*bpy.data.materials,*(m.node_tree for m in bpy.data.materials if m.node_tree)]:
        retime(obj, 30)
    flyby=bake_flight(scene,nautilus)
    scene.timeline_markers.clear()
    cards = []
    def shot(name, lens, poses, still_second, slug):
        cam = add_shot(scene, len(cards)+1, name, lens, poses)
        cards.append({"camera":cam.name, "frame":frame(still_second), "image":slug + ".png"})
        return cam
    shots0 = shot("River gate", 34, [(0,(-31,-74,32),(1,-2,12)), (8,(-25,-62,25),(2,8,11))], 4, "01_river_gate")
    poses=[]
    for t in range(8,19):
        p, tangent = route_sample(points, cumulative, t * speed)
        u = (t-8)/10
        side = Vector((tangent.y,-tangent.x,0))
        eye = p + side * (3.9 + .3*u) + tangent * (1.72 - .9*u) + Vector((0,0,2.8 + .2*u))
        focus = p + tangent*.10 + Vector((0,0,.96))
        poses.append((t, eye, focus))
    shot("Pelican Express", 32, poses, 12, "02_pelican_express")
    shot("Across the tidal walk", 32, [(18,(-2.9,-52,3.55),(-5.8,-27,3.5)),
         (28,(-5.1,-36,3.4),(-5,-12,5.5))], 22, "03_boardwalk")
    shot("Celestial instrument", 38, [(28,(-19,-42,8),(-6.6,-26,4.4)),
         (37,(-14,-39,6),(-6.6,-26,4.6))], 33, "04_armillary")
    shot("Nautilus | Mach rings", 31, flyby, 42, "05_nautilus")
    shot("Summit pavilion", 41, [(47,(1,13,11.5),(18,40,6.9)),
         (56,(8.5,23,10.1),(18,40,6.9))], 53, "06_pavilion")
    shot("Karst horizon", 30, [(56,(-7,23,26),(8,-12,12)),
         (66,(-19,29,42),(3,-31,11))], 62, "07_karst_horizon")
    scene.frame_set(1)
    scene.camera = shots0
    scene.render.resolution_x, scene.render.resolution_y = 1920,1080
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.use_sequencer = False
    scene.render.use_compositing = False
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 6
    scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene["Presentation"] = "Blender cinematic camera tour. Desktop and XR input are implemented in the Unity project."
    if any(im.source == "FILE" and not im.packed_file for im in bpy.data.images):
        bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(COMBINED), compress=True)
    report = {"source":"Blender cinematic camera tour", "duration_seconds":LENGTH, "fps":FPS,
              "resolution":[1920,1080],"frames":scene.frame_end,"bike_route_points":len(points),
              "bike_speed_mps":speed, "stills":cards}
    (PROCESS / "shot_list.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("WALKTHROUGH SAVED", COMBINED, flush=True)


def render(mode, engine, scale, sample_count, test_frames, shot_number=0):
    if Path(bpy.data.filepath) != COMBINED:
        bpy.ops.wm.open_mainfile(filepath=str(COMBINED))
    scene = bpy.context.scene
    scene.render.resolution_percentage = scale
    if engine == "EEVEE":
        for candidate in ("CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                scene.render.engine = candidate
            except TypeError:
                continue
            if candidate != "CYCLES":
                break
        engine = scene.render.engine
    else:
        scene.render.engine = engine
    if engine == "CYCLES":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = backend
                prefs.refresh_devices()
                eligible = [d for d in prefs.devices if d.type == backend]
                if eligible:
                    for device in prefs.devices:
                        device.use = device.type == backend
                    scene.cycles.device = "GPU"
                    print("WALKTHROUGH GPU",backend,eligible[0].name,flush=True)
                    break
            except (TypeError, RuntimeError):
                continue
        scene.cycles.samples = sample_count
        scene.cycles.use_denoising = True
        scene.render.use_persistent_data = True
    elif engine.startswith("BLENDER_EEVEE"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = sample_count
    elif engine == "BLENDER_WORKBENCH":
        shade = scene.display.shading
        shade.light,shade.color_type = "STUDIO","MATERIAL"
        shade.show_shadows, shade.show_cavity = True,True
        shade.cavity_type = "WORLD"
        shade.cavity_ridge_factor, shade.cavity_valley_factor = 1.1,.75
        shade.show_specular_highlight = True
        shade.background_type = "VIEWPORT"
        shade.background_color = (.48,.62,.64)
        scene.display.render_aa = "FXAA"
    cards = json.loads((PROCESS / "shot_list.json").read_text(encoding="utf-8"))["stills"]
    if shot_number:
        cards=cards[shot_number-1:shot_number]
    if mode in ("preview","stills"):
        folder = PROCESS / "previews" if mode == "preview" else MEDIA / "Renders"
        folder.mkdir(parents=True, exist_ok=True)
        scene.render.image_settings.media_type = "IMAGE"
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        for entry in cards:
            time0 = time.monotonic()
            scene.frame_set(entry["frame"])
            scene.camera = scene.objects[entry["camera"]]
            scene.render.filepath = str(folder / entry["image"])
            bpy.ops.render.render(write_still=True)
            print("WALKTHROUGH STILL", entry["image"], round(time.monotonic() - time0, 2), flush=True)
    elif mode == "movie":
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from verify_flight_vfx import verify
        verify(scene)
        scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format,scene.render.ffmpeg.codec = "MPEG4","H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
        scene.render.use_file_extension = False
        tmp = PROCESS / "blender_walkthrough.in-progress.mp4"
        if test_frames:
            scene.frame_end = test_frames
            tmp = PROCESS / ("benchmark-" + engine + ".mp4")
        scene.render.filepath = str(tmp)
        scene.frame_set(1)
        bpy.ops.render.render(animation=True)
        if not test_frames:
            tmp.replace(MEDIA / "blender_walkthrough.mp4")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["assemble","preview","stills","movie"])
    ap.add_argument("--engine", default="CYCLES")
    ap.add_argument("--scale",type=int,default=100)
    ap.add_argument("--samples",type=int,default=6)
    ap.add_argument("--test-frames",type=int,default=0)
    ap.add_argument("--shot",type=int,choices=range(1,8),default=0)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if args.mode == "assemble":
        prepare()
    else:
        render(args.mode, args.engine, args.scale, args.samples, args.test_frames, args.shot)
