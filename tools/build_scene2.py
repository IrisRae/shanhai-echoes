"""Procedural mountain landscape + mechanical nautilus (v2, Z-up, procedural shading).
usage: blender -b -P build_scene2.py -- <out.blend> <out.png>
"""
import bpy, bmesh, math, random, sys, os
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out_blend, out_png = argv[0], argv[1]
os.makedirs(os.path.dirname(out_blend), exist_ok=True)
random.seed(20261123)
rng = np.random.default_rng(20261123)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
root = bpy.context.collection

# ------------------------------------------------------------------ noise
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
    total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        total = total + amp * value_noise(x * freq, z * freq, seed + o * 13)
        norm += amp; amp *= 0.5; freq *= 2.03
    return total / norm

# ------------------------------------------------------------------ terrain
SIZE, GRID = 200.0, 200
xs = np.linspace(-SIZE/2, SIZE/2, GRID + 1)
zs = np.linspace(-SIZE/2, SIZE/2, GRID + 1)
X, Z = np.meshgrid(xs, zs)

def height(x, z):
    base = fbm(x * 0.012 + 10, z * 0.012 + 10, 5, 1) * 24.0
    ridge = np.exp(-(((x + 42) ** 2) / (2 * 46.0 ** 2) + ((z - 8) ** 2) / (2 * 52.0 ** 2))) * 46.0
    ridge2 = np.exp(-(((x - 58) ** 2) / (2 * 38.0 ** 2) + ((z + 46) ** 2) / (2 * 40.0 ** 2))) * 30.0
    h = base + ridge + ridge2
    stream_z = 26.0 * np.sin(x / 34.0) + 6.0
    d = np.abs(z - stream_z)
    valley = np.clip(1.0 - d / 16.0, 0.0, 1.0) ** 2
    h = h * (1.0 - 0.72 * valley) - 6.5 * valley
    t = np.clip(1.0 - np.sqrt((x - 18) ** 2 + (z - 34) ** 2) / 22.0, 0.0, 1.0) ** 2
    h = h * (1 - t) + 21.0 * t
    return h

H = height(X, Z)
H = H - H.min()
PLATEAU = float(height(np.array(18.0), np.array(34.0)) - H.min())

verts = [(float(X[i][j]), float(Z[i][j]), float(H[i][j])) for i in range(GRID + 1) for j in range(GRID + 1)]
faces = []
for i in range(GRID):
    for j in range(GRID):
        a = i * (GRID + 1) + j
        faces.append((a, a + 1, a + GRID + 2, a + GRID + 1))
me = bpy.data.meshes.new("TerrainMesh")
me.from_pydata(verts, [], faces)
me.update()
terrain = bpy.data.objects.new("Terrain", me)
root.objects.link(terrain)

# ------------------------------------------------------------------ terrain material (procedural: height + slope)
mat = bpy.data.materials.new("TerrainMat")
mat.use_nodes = True
nt = mat.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
out = nt.nodes.new("ShaderNodeOutputMaterial");   out.location = (900, 0)
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled");   bsdf.location = (650, 0)
geo = nt.nodes.new("ShaderNodeNewGeometry");       geo.location = (-1000, 200)
sep = nt.nodes.new("ShaderNodeSeparateXYZ");       sep.location = (-800, 240)
slorange = nt.nodes.new("ShaderNodeMapRange");     slorange.location = (-620, 300)
slorange.inputs["From Min"].default_value = 0.0
slorange.inputs["From Max"].default_value = 70.0
ramp_h = nt.nodes.new("ShaderNodeValToRGB");       ramp_h.location = (-420, 300)
# slope from normal.z
nsep = nt.nodes.new("ShaderNodeSeparateXYZ");      nsep.location = (-800, -60)
smap = nt.nodes.new("ShaderNodeMapRange");         smap.location = (-620, -60)
smap.inputs["From Min"].default_value = 0.55   # steep
smap.inputs["From Max"].default_value = 0.97   # flat
ramp_s = nt.nodes.new("ShaderNodeValToRGB");       ramp_s.location = (-420, -60)
mix1 = nt.nodes.new("ShaderNodeMixRGB");           mix1.location = (-160, 120)
mix1.blend_type = 'MIX'
noise = nt.nodes.new("ShaderNodeTexNoise");        noise.location = (-620, 520)
noise.inputs["Scale"].default_value = 26.0
noise.inputs["Detail"].default_value = 5.0
ramp_n = nt.nodes.new("ShaderNodeValToRGB");       ramp_n.location = (-420, 520)
ramp_n.color_ramp.elements[0].position = 0.35
ramp_n.color_ramp.elements[1].position = 0.62
mix2 = nt.nodes.new("ShaderNodeMixRGB");           mix2.location = (120, 260)
mix2.blend_type = 'MULTIPLY'
mix2.inputs["Fac"].default_value = 0.05
bump = nt.nodes.new("ShaderNodeBump");             bump.location = (380, -200)
bump.inputs["Strength"].default_value = 0.35
bump.inputs["Distance"].default_value = 0.6

nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], slorange.inputs["Value"])
nt.links.new(slorange.outputs["Result"], ramp_h.inputs["Fac"])
nt.links.new(geo.outputs["Normal"], nsep.inputs["Vector"])
nt.links.new(nsep.outputs["Z"], smap.inputs["Value"])
nt.links.new(smap.outputs["Result"], ramp_s.inputs["Fac"])
nt.links.new(noise.outputs["Fac"], ramp_n.inputs["Fac"])
nt.links.new(ramp_h.outputs["Color"], mix1.inputs["Color1"])
nt.links.new(ramp_s.outputs["Color"], mix1.inputs["Color2"])
nt.links.new(ramp_n.outputs["Color"], mix2.inputs["Color1"])
nt.links.new(mix1.outputs["Color"], mix2.inputs["Color2"])
nt.links.new(mix2.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

# palette: wet mud at the valley floor -> grass -> rock -> snow on the peaks
cr = ramp_h.color_ramp
cr.elements[0].position = 0.0;  cr.elements[0].color = (0.10, 0.08, 0.06, 1)
cr.elements[1].position = 1.0;  cr.elements[1].color = (0.80, 0.82, 0.80, 1)
for pos, col in ((0.14, (0.08, 0.17, 0.07, 1)), (0.40, (0.13, 0.26, 0.10, 1)),
                 (0.62, (0.18, 0.29, 0.13, 1)), (0.83, (0.31, 0.30, 0.27, 1))):
    e = cr.elements.new(pos); e.color = col
r = ramp_s.color_ramp
r.elements[0].position = 0.0; r.elements[0].color = (0.19, 0.18, 0.16, 1)   # steep rock
r.elements[1].position = 1.0; r.elements[1].color = (0.30, 0.31, 0.28, 1)   # flat gravel
mix1.inputs["Fac"].default_value = 0.55
bsdf.inputs["Roughness"].default_value = 0.95
me.materials.append(mat)

# ------------------------------------------------------------------ water strip in the valley
bpy.ops.mesh.primitive_plane_add(size=SIZE, location=(0, 0, 1.4))
water = bpy.context.object
water.name = "Stream"
water.scale = (1.0, 0.085, 1)
wmat = bpy.data.materials.new("WaterMat")
wmat.use_nodes = True
wp = wmat.node_tree.nodes.get("Principled BSDF")
wp.inputs["Base Color"].default_value = (0.05, 0.16, 0.19, 1)
wp.inputs["Roughness"].default_value = 0.05
wp.inputs["Metallic"].default_value = 0.35
water.data.materials.append(wmat)

# ------------------------------------------------------------------ rock variants (10 x ~320 tris)
rock_coll = bpy.data.collections.new("RockPrototypes")
def make_rock(i):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(0, 0, 0))
    ob = bpy.context.object
    ob.name = f"Rock_{i}"
    r = np.random.default_rng(100 + i)
    for v in ob.data.vertices:
        f = 1.0 + 0.34 * (r.random() - 0.5) + 0.18 * math.sin(v.co.x * 3.7 + i)
        v.co *= f
        v.co.z *= 0.66
    for p in ob.data.polygons:
        p.use_smooth = False
    m = bpy.data.materials.new(f"RockMat_{i}")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.20 + 0.02 * i, 0.19 + 0.02 * i, 0.17 + 0.01 * i, 1)
    b.inputs["Roughness"].default_value = 0.88
    ob.data.materials.append(m)
    for c in ob.users_collection:
        c.objects.unlink(ob)
    rock_coll.objects.link(ob)
    return ob

rocks = [make_rock(i) for i in range(10)]

# ------------------------------------------------------------------ 5 plant prototypes
plant_coll = bpy.data.collections.new("PlantPrototypes")
def make_plant(name, kind):
    bpy.ops.mesh.primitive_cylinder_add(vertices=7, radius=0.18, depth=4.0, location=(0, 0, 2.0))
    trunk = bpy.context.object
    trunk.name = name
    tm = bpy.data.materials.new(name + "Bark"); tm.use_nodes = True
    tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.10, 0.07, 0.05, 1)
    trunk.data.materials.append(tm)
    if kind == "tree":
        bpy.ops.mesh.primitive_cone_add(vertices=9, radius1=2.3, radius2=0.35, depth=5.6, location=(0, 0, 6.0))
    elif kind == "shrub":
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.4, location=(0, 0, 1.6))
    elif kind == "grass":
        bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.45, radius2=0.0, depth=1.0, location=(0, 0, 0.5))
    elif kind == "fern":
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=1.0, radius2=0.05, depth=1.3, location=(0, 0, 0.65))
    else:
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.07, depth=5.5, location=(0, 0, 2.7))
    crown = bpy.context.object
    crown.name = name + "Crown"
    cm = bpy.data.materials.new(name + "Leaf"); cm.use_nodes = True
    cb = cm.node_tree.nodes["Principled BSDF"]
    cb.inputs["Base Color"].default_value = (0.08, 0.26, 0.11, 1)
    cb.inputs["Roughness"].default_value = 0.8
    crown.data.materials.append(cm)
    bpy.context.view_layer.objects.active = trunk
    trunk.select_set(True); crown.select_set(True)
    bpy.ops.object.join()
    ob = bpy.context.object
    ob.name = name
    for c in ob.users_collection:
        c.objects.unlink(ob)
    plant_coll.objects.link(ob)
    return ob

plants = [make_plant(n, k) for n, k in
          zip(["Oak", "Shrub", "GrassTuft", "Fern", "Vine"], ["tree", "shrub", "grass", "fern", "vine"])]

# instancing: prototypes live in collections that are NOT linked to the view layer,
# so only their instanced copies are evaluated (and their local transform stays identity)
def scatter(coll, count, seed_name, size_random=(0.6, 1.6), rot=(0, 0)):
    terrain.modifiers.new(seed_name, 'PARTICLE_SYSTEM')
    ps = terrain.particle_systems[-1].settings
    ps.type = 'EMITTER'; ps.count = count; ps.emit_from = 'FACE'
    ps.use_emit_random = True; ps.lifetime = 10000
    ps.render_type = 'COLLECTION'; ps.instance_collection = coll
    ps.use_collection_pick_random = True
    ps.particle_size = 1.0
    ps.size_random = 0.45
    ps.effector_weights.gravity = 0.0
    ps.normal_factor = 0.0

scatter(plant_coll, 320, "Plants")
scatter(rock_coll, 46, "Rocks")

# ------------------------------------------------------------------ mechanical nautilus (normalised to ~3.2 m)
def nautilus(target_diameter=3.2, turns=2.6, segments=240, rings=16):
    rmax = 0.05 * math.exp(0.62 * turns * math.tau)
    s = target_diameter / (2 * rmax)
    bm = bmesh.new()
    prev = None
    for i in range(segments + 1):
        t = i / segments
        theta = t * turns * math.tau
        r = 0.05 * math.exp(0.62 * theta)
        cx, cy = r * math.cos(theta), r * math.sin(theta)
        tube = r * 0.44
        ring = []
        for k in range(rings):
            ang = k / rings * math.tau
            vx = cx + math.cos(theta) * tube * math.cos(ang) * 0.92
            vy = cy + math.sin(theta) * tube * math.cos(ang) * 0.92
            vz = tube * math.sin(ang) * 0.86
            ring.append(bm.verts.new((vx * s, vy * s, vz * s)))
        if prev:
            for k in range(rings):
                k2 = (k + 1) % rings
                bm.faces.new((prev[k], prev[k2], ring[k2], ring[k]))
        prev = ring
    bm.normal_update()
    mesh = bpy.data.meshes.new("NautilusMesh")
    bm.to_mesh(mesh); bm.free()
    ob = bpy.data.objects.new("Nautilus", mesh)
    root.objects.link(ob)
    m = bpy.data.materials.new("Brass")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.62, 0.47, 0.22, 1)
    b.inputs["Metallic"].default_value = 0.92
    b.inputs["Roughness"].default_value = 0.30
    mesh.materials.append(m)
    return ob

shell = nautilus()
shell.location = (18, 34, PLATEAU + 1.4)
shell.rotation_euler = (math.radians(90), 0, math.radians(24))

# ------------------------------------------------------------------ light, sky, camera
sd = bpy.data.lights.new("Sun", 'SUN'); sd.energy = 3.2; sd.angle = math.radians(2.0)
sd.color = (1.0, 0.95, 0.86)
sun = bpy.data.objects.new("Sun", sd)
sun.rotation_euler = (math.radians(52), 0, math.radians(35))
root.objects.link(sun)

world = bpy.data.worlds.new("Sky")
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.32, 0.50, 0.72, 1)
bg.inputs[1].default_value = 0.55
scene.world = world

cam_data = bpy.data.cameras.new("Cam"); cam_data.lens = 50
cam = bpy.data.objects.new("Cam", cam_data)
cam.location = (-148, -168, 118)
root.objects.link(cam)
scene.camera = cam
tgt = bpy.data.objects.new("CamTarget", None)
tgt.location = (2, 0, 26)
root.objects.link(tgt)
tc = cam.constraints.new('TRACK_TO')
tc.target = tgt; tc.track_axis = 'TRACK_NEGATIVE_Z'; tc.up_axis = 'UP_Y'

scene.render.resolution_x = 1000
scene.render.resolution_y = 640
try:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
except TypeError:
    scene.render.engine = 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 32
try:
    scene.view_settings.look = "AgX - Base Contrast"
except Exception:
    pass

bpy.ops.wm.save_as_mainfile(filepath=out_blend)
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)

tris = sum(len(p.vertices) - 2 for p in me.polygons)
print(f"OK terrain_tris={tris} rocks={len(rocks)} plants={len(plants)} plant_inst=320 rock_inst=46 "
      f"shell_faces={len(shell.data.polygons)} plateau_z={PLATEAU:.1f} hmax={H.max():.1f}")
