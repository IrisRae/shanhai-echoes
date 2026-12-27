"""Build the connectome neural cloud in Blender and render a preview.
usage: blender -b -P build_neural.py -- <layout.json> <out.blend> <preview.png>
"""
import bpy, json, math, sys, os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
layout_path, out_blend, out_png = argv[0], argv[1], argv[2]
data = json.load(open(layout_path, "r", encoding="utf-8"))
nodes, links = data["nodes"], data["links"]

# ---- palette per superclass (bio-luminescent sci-fi) ----
PALETTE = {
    "cb_intrinsic":       (0.30, 0.95, 1.00),
    "cb_sensory":         (0.55, 1.00, 0.85),
    "cb_motor":           (1.00, 0.72, 0.35),
    "cb_endocrine":       (1.00, 0.55, 0.85),
    "cb_efferent":        (1.00, 0.62, 0.70),
    "cb_sensory_tbc":     (0.60, 1.00, 0.95),
    "ol_intrinsic":       (0.35, 0.70, 1.00),
    "ol_sensory":         (0.65, 0.90, 1.00),
    "visual_projection":  (0.75, 0.85, 1.00),
    "visual_centrifugal": (0.85, 0.90, 1.00),
    "descending_neuron":  (1.00, 0.95, 0.60),
    "ascending_neuron":   (0.90, 1.00, 0.75),
    "sensory_ascending":  (0.75, 1.00, 0.80),
    "vnc_intrinsic":      (1.00, 0.60, 0.45),
    "vnc_sensory":        (1.00, 0.75, 0.55),
    "vnc_motor":          (1.00, 0.50, 0.40),
    "ENS":                (1.00, 0.85, 0.40),
}
DEFAULT_COLOR = (0.75, 0.85, 0.95)
R = 0.0042  # neuron radius (m)

# ---- clear scene ----
bpy.ops.wm.read_factory_settings(use_empty=True)

# ---- octahedron neuron mesh ----
verts, faces, colors = [], [], []
OCTA = [(R,0,0),(-R,0,0),(0,R,0),(0,-R,0),(0,0,R),(0,0,-R)]
OCTA_F = [(0,2,4),(2,1,4),(1,3,4),(3,0,4),(2,0,5),(1,2,5),(3,1,5),(0,3,5)]
for nd in nodes:
    base = len(verts)
    x, y, z = nd["p"]
    verts.extend([(x+dx, y+dy, z+dz) for (dx, dy, dz) in OCTA])
    faces.extend([tuple(base + i for i in f) for f in OCTA_F])
    c = PALETTE.get(nd["cls"], DEFAULT_COLOR)
    for _ in range(6):
        colors.append(c)

mesh = bpy.data.meshes.new("NeuralCloudMesh")
mesh.from_pydata(verts, [], faces)
mesh.update()
cloud = bpy.data.objects.new("NeuralCloud", mesh)
bpy.context.collection.objects.link(cloud)

attr = mesh.color_attributes.new(name="col", type='FLOAT_COLOR', domain='POINT')
for i, c in enumerate(colors):
    attr.data[i].color = (c[0], c[1], c[2], 1.0)

mat = bpy.data.materials.new("NeuronEmission")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
emit = nt.nodes.new("ShaderNodeEmission")
vcol = nt.nodes.new("ShaderNodeVertexColor")
vcol.layer_name = "col"
emit.inputs["Strength"].default_value = 6.0
nt.links.new(vcol.outputs["Color"], emit.inputs["Color"])
nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
cloud.data.materials.append(mat)

# ---- synapse edges as a separate object (for viewport / Unity LineRenderer) ----
ev = [(tuple(nodes[s]["p"]), tuple(nodes[t]["p"])) for s, t, _ in links]
e_mesh = bpy.data.meshes.new("SynapseMesh")
e_mesh.from_pydata([v for pair in ev for v in pair], [(2*i, 2*i+1) for i in range(len(ev))], [])
e_mesh.update()
edges = bpy.data.objects.new("Synapses", e_mesh)
bpy.context.collection.objects.link(edges)
e_mat = bpy.data.materials.new("SynapseEmission")
e_mat.use_nodes = True
ent = e_mat.node_tree
ent.nodes.clear()
eo = ent.nodes.new("ShaderNodeOutputMaterial")
ee = ent.nodes.new("ShaderNodeEmission")
ee.inputs["Color"].default_value = (0.25, 0.75, 1.0, 0.06)
ee.inputs["Strength"].default_value = 1.2
ent.links.new(ee.outputs["Emission"], eo.inputs["Surface"])
e_mesh.materials.append(e_mat)

# ---- camera + world ----
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 62
cam = bpy.data.objects.new("Cam", cam_data)
cam.location = (0.0, 0.80, 1.45)
bpy.context.collection.objects.link(cam)
bpy.context.scene.camera = cam

world = bpy.data.worlds.new("W")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.008, 0.02, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
bpy.context.scene.world = world

scene = bpy.context.scene
try:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
except TypeError:
    scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 720
scene.render.resolution_y = 720
scene.render.film_transparent = False
if hasattr(scene.eevee, "taa_render_samples"):
    scene.eevee.taa_render_samples = 32

os.makedirs(os.path.dirname(out_blend), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)
print(f"OK verts={len(verts)} faces={len(faces)} edges={len(ev)} -> {out_blend} / {out_png}")
