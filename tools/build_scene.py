"""Procedural mountain landscape + mechanical nautilus for the VR course design.
usage: blender -b -P build_scene.py -- <out.blend> <out.png>
"""
import bpy, bmesh, math, random, sys, os
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out_blend, out_png = argv[0], argv[1]
os.makedirs(os.path.dirname(out_blend), exist_ok=True)
random.seed(20261123)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
coll = bpy.context.collection

# ---------------------------------------------------------------- noise helpers
def hash_grid(ix, iz, seed):
    n = np.sin(ix * 127.1 + iz * 311.7 + seed * 74.7) * 43758.5453
    return n - np.floor(n)

def value_noise(x, z, seed=0):
    ix, iz = np.floor(x).astype(int), np.floor(z).astype(int)
    fx, fz = x - ix, z - iz
    ux, uz = fx * fx * (3 - 2 * fx), fz * fz * (3 - 2 * fz)
    a = hash_grid(ix, iz, seed); b = hash_grid(ix + 1, iz, seed)
    c = hash_grid(ix, iz + 1, seed); d = hash_grid(ix + 1, iz + 1, seed)
    return (a * (1 - ux) + b * ux) * (1 - uz) + (c * (1 - ux) + d * ux) * uz

def fbm(x, z, octaves=5, seed=0):
    total, amp, freq = 0.0, 1.0, 1.0
    norm = 0.0
    for o in range(octaves):
        total = total + amp * value_noise(x * freq, z * freq, seed + o * 13)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm

# ---------------------------------------------------------------- height field
SIZE = 200.0          # 200 m x 200 m (course requirement)
GRID = 200            # 1 m cells -> 201x201 verts, 80k tris
xs = np.linspace(-SIZE / 2, SIZE / 2, GRID + 1)
zs = np.linspace(-SIZE / 2, SIZE / 2, GRID + 1)
X, Z = np.meshgrid(xs, zs)

def height(x, z):
    base = fbm(x * 0.012 + 10, z * 0.012 + 10, 5, 1) * 26.0
    ridge = np.exp(-(((x + 42) ** 2) / (2 * 46.0 ** 2) + ((z - 8) ** 2) / (2 * 52.0 ** 2))) * 44.0
    ridge2 = np.exp(-(((x - 58) ** 2) / (2 * 38.0 ** 2) + ((z + 46) ** 2) / (2 * 40.0 ** 2))) * 30.0
    h = base + ridge + ridge2
    # stream valley: sinuous channel carved into the terrain
    stream_z = 26.0 * np.sin(x / 34.0) + 6.0
    d = np.abs(z - stream_z)
    valley = np.clip(1.0 - d / 16.0, 0.0, 1.0) ** 2
    h = h * (1.0 - 0.72 * valley) - 6.5 * valley
    # flatten a plateau for the viewpoint terrace
    t = np.clip(1.0 - np.sqrt((x - 18) ** 2 + (z - 34) ** 2) / 22.0, 0.0, 1.0) ** 2
    h = h * (1 - t) + 21.0 * t
    return h

H = height(X, Z)
H = H - H.min()

# ---------------------------------------------------------------- terrain mesh
verts = [(float(X[i][j]), float(Z[i][j]), float(H[i][j])) for i in range(GRID + 1) for j in range(GRID + 1)]
faces = []
for i in range(GRID):
    for j in range(GRID):
        a = i * (GRID + 1) + j
        b = a + 1
        c = a + (GRID + 1)
        d = c + 1
        faces.append((a, b, d, c))
me = bpy.data.meshes.new("TerrainMesh")
me.from_pydata(verts, [], faces)
me.update()
terrain = bpy.data.objects.new("Terrain", me)
coll.objects.link(terrain)

# vertex colours: grass / mud / rock by height and slope
col = me.color_attributes.new(name="terrain", type='FLOAT_COLOR', domain='POINT')
GRASS = np.array([0.16, 0.32, 0.14]); MUD = np.array([0.34, 0.26, 0.16]); ROCK = np.array([0.30, 0.30, 0.32])
for idx, v in enumerate(me.vertices):
    h = v.co.z
    r = np.array([0.42, 0.40, 0.38])
    c = GRASS * (1 - min(h / 40.0, 1)) + r * min(h / 40.0, 1)
    if h < 4.0:
        c = MUD
    col.data[idx].color = (float(c[0]), float(c[1]), float(c[2]), 1.0)

mat_terrain = bpy.data.materials.new("TerrainMat")
mat_terrain.use_nodes = True
nt = mat_terrain.node_tree
nt.nodes.clear()
o = nt.nodes.new("ShaderNodeOutputMaterial")
p = nt.nodes.new("ShaderNodeBsdfPrincipled")
vc = nt.nodes.new("ShaderNodeVertexColor")
vc.layer_name = "terrain"
p.inputs["Roughness"].default_value = 0.92
p.inputs["Base Color"].default_value = (0.20, 0.32, 0.18, 1.0)
nt.links.new(vc.outputs["Color"], p.inputs["Base Color"])
nt.links.new(p.outputs["BSDF"], o.inputs["Surface"])
me.materials.append(mat_terrain)

# ---------------------------------------------------------------- water plane in the valley
wm = bpy.data.meshes.new("WaterMesh")
bpy.ops.mesh.primitive_plane_add(size=SIZE, location=(0, 0, 1.2))
water = bpy.context.object
water.name = "Stream"
wmat = bpy.data.materials.new("WaterMat")
wmat.use_nodes = True
wp = wmat.node_tree.nodes.get("Principled BSDF")
wp.inputs["Base Color"].default_value = (0.05, 0.18, 0.22, 1)
wp.inputs["Roughness"].default_value = 0.08
wp.inputs["Metallic"].default_value = 0.2
water.data.materials.append(wmat)
water.scale = (0.62, 0.62, 1)

# ---------------------------------------------------------------- rock variants (10)
def make_rock(name, seed, scale):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(0, 0, 0))
    ob = bpy.context.object
    ob.name = name
    rnd = np.random.default_rng(seed)
    for v in ob.data.vertices:
        d = 1.0 + 0.32 * (rnd.random() - 0.5) + 0.16 * math.sin(v.co.x * 3.1 + seed)
        v.co *= d
        v.co.z *= 0.62
    ob.scale = (scale, scale * 0.82, scale)
    m = bpy.data.materials.new(name + "Mat")
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (0.24, 0.23, 0.21, 1)
    bs.inputs["Roughness"].default_value = 0.85
    ob.data.materials.append(m)
    return ob

rocks = [make_rock(f"Rock_{i}", 11 * i + 3, 1.2 + i * 0.35) for i in range(10)]

# ---------------------------------------------------------------- 5 plant prototypes
def make_tree(name, kind):
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.22, depth=4.2, location=(0, 2.1, 0))
    trunk = bpy.context.object
    trunk.name = name
    tm = bpy.data.materials.new(name + "Bark")
    tm.use_nodes = True
    tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.11, 0.07, 1)
    trunk.data.materials.append(tm)
    parts = [trunk]
    if kind == "tree":
        bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=2.4, radius2=0.5, depth=5.4, location=(0, 5.6, 0))
        crown = bpy.context.object
    elif kind == "shrub":
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.5, location=(0, 1.6, 0))
        crown = bpy.context.object
    elif kind == "grass":
        bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.5, radius2=0.0, depth=1.1, location=(0, 0.55, 0))
        crown = bpy.context.object
    elif kind == "fern":
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=1.1, radius2=0.05, depth=1.4, location=(0, 0.7, 0))
        crown = bpy.context.object
        crown.rotation_euler = (0, 0, 0.4)
    else:  # vine
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.09, depth=6.0, location=(0, 3.0, 0))
        crown = bpy.context.object
        crown.rotation_euler = (0.25, 0, 0)
    crown.name = name + "Crown"
    cm = bpy.data.materials.new(name + "Leaf")
    cm.use_nodes = True
    cm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.12, 0.34, 0.16, 1)
    cm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.75
    cm.blend_method = 'BLEND' if hasattr(cm, "blend_method") else None
    crown.data.materials.append(cm)
    parts.append(crown)
    for ob in parts:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = trunk
    bpy.ops.object.join()
    ob = bpy.context.object
    ob.name = name
    return ob

plants = [make_tree(f"Plant_{n}", k) for n, k in
          zip(["Oak", "Shrub", "GrassTuft", "Fern", "Vine"], ["tree", "shrub", "grass", "fern", "vine"])]

# move prototypes far away, then scatter 320 instances over the terrain
proto_coll = bpy.data.collections.new("PlantPrototypes")
coll.children.link(proto_coll)
for ob in plants:
    for c in ob.users_collection:
        c.objects.unlink(ob)
    proto_coll.objects.link(ob)
    ob.location = (0, -400, 0)

scatter = terrain  # particle system lives on the emitter itself
scatter.modifiers.new("Instancer", 'PARTICLE_SYSTEM')
pssys = scatter.particle_systems[0]
ps = pssys.settings
ps.type = 'EMITTER'
ps.count = 320
ps.emit_from = 'FACE'
ps.use_emit_random = True
ps.lifetime = 10000
ps.render_type = 'COLLECTION'
ps.instance_collection = proto_coll
ps.use_collection_pick_random = True
ps.effector_weights.gravity = 0.0

# ---------------------------------------------------------------- mechanical nautilus
def nautilus(center=(0, 0, 0), turns=3.2, segments=220, scale=1.0):
    bm = bmesh.new()
    ring_prev = None
    for s in range(segments + 1):
        t = s / segments
        theta = t * turns * math.tau
        r = 0.05 * math.exp(0.62 * theta)
        cx = r * math.cos(theta)
        cy = r * math.sin(theta)
        cz = 0.0
        tube = r * 0.42
        ring = []
        for k in range(14):
            ang = k / 14 * math.tau
            vx = cx + math.cos(theta) * tube * math.cos(ang) * 0.9
            vy = cy + math.sin(theta) * tube * math.cos(ang) * 0.9
            vz = cz + tube * math.sin(ang) * 0.85
            ring.append(bm.verts.new((vx * scale + center[0], vy * scale + center[1], vz * scale + center[2])))
        if ring_prev:
            for k in range(14):
                k2 = (k + 1) % 14
                bm.faces.new((ring_prev[k], ring_prev[k2], ring[k2], ring[k]))
        ring_prev = ring
    bm.normal_update()
    me = bpy.data.meshes.new("NautilusMesh")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Nautilus", me)
    coll.objects.link(ob)
    m = bpy.data.materials.new("BrassMat")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.72, 0.58, 0.28, 1)
    b.inputs["Metallic"].default_value = 0.95
    b.inputs["Roughness"].default_value = 0.28
    ob.data.materials.append(m)
    return ob

shell = nautilus(center=(16, 30, 26), turns=3.2, segments=200, scale=1.05)
shell.rotation_euler = (math.radians(90), 0, math.radians(18))

# ---------------------------------------------------------------- light / camera / world
sun_data = bpy.data.lights.new("Sun", 'SUN')
sun_data.energy = 1.5
sun_data.angle = math.radians(2.5)
sun = bpy.data.objects.new("Sun", sun_data)
sun.rotation_euler = (math.radians(58), 0, math.radians(38))
coll.objects.link(sun)

world = bpy.data.worlds.new("Sky")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.62, 0.86, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.4
scene.world = world

cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 40
cam = bpy.data.objects.new("Cam", cam_data)
cam.location = (-128, -148, 104)
coll.objects.link(cam)
scene.camera = cam

target = bpy.data.objects.new("CamTarget", None)
target.location = (0, 0, 26)
coll.objects.link(target)
has_track = any(c.type == 'TRACK_TO' for c in cam.constraints)
if not has_track:
    tc = cam.constraints.new('TRACK_TO')
    tc.target = target
    tc.track_axis = 'TRACK_NEGATIVE_Z'
    tc.up_axis = 'UP_Y'

scene.render.resolution_x = 960
scene.render.resolution_y = 640
try:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
except TypeError:
    scene.render.engine = 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 24
try:
    scene.view_settings.look = "AgX - Base Contrast"
except Exception:
    pass

bpy.ops.wm.save_as_mainfile(filepath=out_blend)
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)

tri = sum(len(p.vertices) - 2 for p in me.polygons)
print(f"OK terrain_verts={len(me.vertices)} terrain_tris={tri} rocks=10 plants=5 instances=320 nautilus_faces={len(shell.data.polygons)}")
