"""Inspect collections, animation and image dependencies in the four project sources."""
import json
from pathlib import Path

import bpy


root = Path(__file__).resolve().parents[1]
paths = ["ShanhaiEchoes.blend", "Nautilus.blend", "PelicanExpress.blend", "Landscape/Landscape.blend"]
report = {}
for name in paths:
    bpy.ops.wm.open_mainfile(filepath=str(root / "Blender" / name))
    scene = bpy.context.scene
    report[name] = {
        "fps": scene.render.fps / scene.render.fps_base,
        "range": [scene.frame_start, scene.frame_end],
        "collections": {c.name: [len(c.objects), len(c.all_objects), [x.name for x in c.children]]
                        for c in [scene.collection, *bpy.data.collections]},
        "animations": [(o.name, o.animation_data.action.name if o.animation_data.action else None,
                        [(s.name, s.frame_start, s.frame_end, s.scale, s.repeat)
                         for t in o.animation_data.nla_tracks for s in t.strips])
                       for o in scene.objects if o.animation_data],
        "pelican_materials": [m.name for m in bpy.data.objects["PelicanPlumage"].data.materials]
            if "PelicanPlumage" in bpy.data.objects else [],
        "lights": [(o.name, o.data.type, o.data.energy) for o in scene.objects if o.type == "LIGHT"],
        "engine": scene.render.engine,
        "images": [(i.name, str(i.filepath), bool(i.packed_file)) for i in bpy.data.images if i.source == "FILE"],
        "camera": scene.camera.name if scene.camera else None,
    }
(root / "Process/VisualPolish/blend-structure.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
