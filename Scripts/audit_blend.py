"""Read-only scene audit. Run Blender background on a saved file, then -P this script -- result.json."""
import bpy
import json
import math
import sys
from collections import Counter
from pathlib import Path
from mathutils import Vector

scene = bpy.context.scene
scene.frame_set(scene.frame_start)
deps = bpy.context.evaluated_depsgraph_get()
totals = Counter()
catalog = {}
bounds = {}
for inst in deps.object_instances:
    ob = inst.object
    if ob.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'} or ob.hide_render:
        continue
    key = ob.original.name
    if key not in catalog:
        mesh = ob.to_mesh()
        if mesh is None:
            continue
        mesh.calc_loop_triangles()
        catalog[key] = dict(triangles=len(mesh.loop_triangles), vertices=len(mesh.vertices),
                            edges=len(mesh.edges), instances=0,
                            materials=[slot.name for slot in ob.material_slots])
        ob.to_mesh_clear()
    entry = catalog[key]
    entry['instances'] += 1
    totals['meshInstances'] += 1
    totals['trianglesIncludingInstances'] += entry['triangles']
    if entry['triangles'] == 0:
        totals['edgeOnlyInstances'] += 1
    if any(token in key.lower() for token in ('terrain','nautilus','shell','river','ground','platform')):
        corners = [inst.matrix_world @ Vector(c) for c in ob.bound_box]
        if all(math.isfinite(v) for corner in corners for v in corner):
            bounds.setdefault(key, dict(minimum=[min(p[k] for p in corners) for k in range(3)],
                                        maximum=[max(p[k] for p in corners) for k in range(3)]))
result = dict(file=Path(bpy.data.filepath).name, blender=bpy.app.version_string, frame=scene.frame_current,
              scope="Evaluated viewport dependency graph, render-enabled mesh/curve instances at first frame. Edge-only line geometry contributes zero triangles. Excludes lights/cameras.",
              totals=dict(totals), bounds=bounds, objects=catalog,
              images=[dict(name=i.name, size=list(i.size), packed=bool(i.packed_file),
                           exists=bool(i.packed_file) or (bool(i.filepath) and Path(bpy.path.abspath(i.filepath)).is_file()))
                      for i in bpy.data.images if i.source=='FILE'],
              cameras=[o.name for o in scene.objects if o.type=='CAMERA'])
path = Path(sys.argv[sys.argv.index('--') + 1])
path.parent.mkdir(exist_ok=True, parents=True)
path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(result['file'], result['totals'])
