"""Rebuild the local Pelican Express SVG character in Blender and bake its ride cycle."""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parent.parent
SCALE = 0.0041
FPS = 20
CYCLE_FRAMES = 39
CYCLE_COUNT = 25
WHEEL_RADIUS = 76 * SCALE
WHEEL_TURNS = 31


def coord(horizontal, vertical, width=0):
    return Vector((width, (horizontal - 717) * SCALE, (563 - vertical) * SCALE))


def surface(name, color, metal=0.0, roughness=0.46):
    rgb = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*linear, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = material.diffuse_color
    shader.inputs['Metallic'].default_value = metal
    shader.inputs['Roughness'].default_value = roughness
    return material


def pivot(name, parent=None, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    obj.empty_display_size = 0.075
    return obj


class Geometry:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.material_indices = []
        self.materials = []

    def rings(self, rings, material, *, cyclic=False):
        first = len(self.vertices)
        count = len(rings[0])
        self.vertices.extend(point for ring in rings for point in ring)
        if material not in self.materials:
            self.materials.append(material)
        index = self.materials.index(material)
        for i in range(len(rings) if cyclic else len(rings) - 1):
            start = first + i * count
            end = first + ((i + 1) % len(rings)) * count
            for j in range(count):
                k = (j + 1) % count
                self.faces.append((start + j, start + k, end + k, end + j))
                self.material_indices.append(index)
        if not cyclic:
            end = first + (len(rings) - 1) * count
            self.faces.extend((tuple(reversed(range(first, first + count))), tuple(range(end, end + count))))
            self.material_indices.extend((index, index))

    def tube(self, centers, radii, material, sides=10):
        centers = [Vector(value) for value in centers]
        rings = []
        for i, center in enumerate(centers):
            tangent = (centers[min(i + 1, len(centers) - 1)] - centers[max(0, i - 1)]).normalized()
            perpendicular = tangent.cross(Vector((1, 0, 0))).normalized()
            if perpendicular.length_squared < 0.1:
                perpendicular = tangent.cross(Vector((0, 1, 0))).normalized()
            other = tangent.cross(perpendicular)
            radius = radii[i] if isinstance(radii, (tuple, list)) else radii
            rings.append([center + radius * (perpendicular * math.cos(a) + other * math.sin(a))
                          for a in (math.tau * j / sides for j in range(sides))])
        self.rings(rings, material)

    def ellipsoid(self, center, axes, material, *, sides=20, bands=12, pitch=0.0):
        center = Vector(center)
        across, length, height = axes
        rings = []
        for i in range(bands + 1):
            latitude = -1.569 + 3.138 * i / bands
            ring = []
            for j in range(sides):
                angle = math.tau * j / sides
                x = across * math.cos(latitude) * math.cos(angle)
                y = length * math.cos(latitude) * math.sin(angle)
                z = height * math.sin(latitude)
                ring.append(center + Vector((x, y * math.cos(pitch) - z * math.sin(pitch),
                                             y * math.sin(pitch) + z * math.cos(pitch))))
            rings.append(ring)
        self.rings(rings, material)

    def profile(self, sections, material, sides=24):
        rings = []
        for horizontal, vertical, half_width, half_height in sections:
            center = coord(horizontal, vertical)
            rings.append([center + Vector((half_width * math.cos(a), 0, -half_height * math.sin(a)))
                          for a in (math.tau * j / sides for j in range(sides))])
        self.rings(rings, material)

    def arc(self, center, radius, thickness, material, start=0.0, end=math.tau, steps=56, sides=10):
        center = Vector(center)
        closed = math.isclose(end - start, math.tau)
        rings = []
        for i in range(steps if closed else steps + 1):
            angle = start + (end - start) * i / steps
            radial = Vector((0, math.cos(angle), math.sin(angle)))
            rings.append([center + radial * (radius + thickness * math.cos(b))
                          + Vector((thickness * math.sin(b), 0, 0))
                          for b in (math.tau * j / sides for j in range(sides))])
        self.rings(rings, material, cyclic=closed)

    def mesh(self, name, parent, origin=(0, 0, 0)):
        origin = Vector(origin)
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([Vector(v) - origin for v in self.vertices], [], self.faces)
        for material in self.materials:
            mesh.materials.append(material)
        for face, index in zip(mesh.polygons, self.material_indices):
            face.material_index = index
            face.use_smooth = len(face.vertices) == 4
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.parent = parent
        return obj


def build_bicycle(root, m):
    rear, front = coord(573, 487), coord(861, 487)
    crank = coord(704, 472)
    seat = coord(635, 355)
    seat_tube = coord(653, 380)
    neck_top, neck_bottom = coord(799, 357), coord(807, 385)
    wheels = []
    frame = Geometry()
    for label, center in [('Rear', rear), ('Front', front)]:
        wheel = pivot('Wheel_' + label, root, center)
        model = Geometry()
        model.arc(center, 0.2946, 0.017, m['tire'])
        model.arc(center + Vector((0.011, 0, 0)), 0.282, 0.006, m['cream'])
        model.arc(center - Vector((0.011, 0, 0)), 0.282, 0.006, m['cream'])
        model.arc(center, 0.268, 0.010, m['steel'])
        for i in range(24):
            angle = math.tau * i / 24
            radial = Vector((0, math.cos(angle), math.sin(angle)))
            tangent = Vector((0, -math.sin(angle), math.cos(angle)))
            model.tube((center + Vector((0.024 * (-1) ** i, 0, 0)) + tangent * 0.020,
                        center + radial * 0.267), 0.0019, m['steel'], sides=5)
        model.tube((center - Vector((0.052, 0, 0)), center + Vector((0.052, 0, 0))),
                   0.031, m['brass'])
        model.mesh('WheelMesh_' + label, wheel, center)
        wheels.append(wheel)
        frame.arc(center, 0.326, 0.012, m['teal'], start=0.25, end=3.05, steps=30)
        frame.arc(center + Vector((0.001, 0, 0.003)), 0.334, 0.004, m['brass'],
                  start=0.29, end=3.00, steps=30, sides=6)
    for a, b, radius, material in [(seat_tube, neck_top, .024, 'teal'),
                                    (neck_bottom, crank, .028, 'teal'),
                                    (crank, seat_tube, .023, 'teal'),
                                    (neck_bottom, neck_top, .033, 'teal'),
                                    (seat_tube, seat, .014, 'steel'),
                                    (neck_top, coord(792, 313), .017, 'steel')]:
        frame.tube((a, b), radius, m[material])
    for side in (-1, 1):
        offset = Vector((side * .047, 0, 0))
        frame.tube((rear + offset, seat_tube), .012, m['teal'])
        frame.tube((rear + offset, crank + offset * .55), .014, m['teal'])
        frame.tube((neck_bottom, coord(823, 430) + offset, front + offset), .016, m['teal'])
        frame.tube((front + offset, coord(913, 428) + offset * .6), .005, m['steel'], sides=6)
        frame.tube((rear + offset, coord(498, 400) + offset * 1.7, coord(607, 400) + offset * 1.7,
                    rear + offset), .008, m['steel'], sides=8)
        frame.tube((coord(792, 313), coord(804, 304, side * .12), coord(788, 307, side * .27)),
                   .013, m['steel'])
        frame.tube((coord(788, 307, side * .19), coord(785, 309, side * .28)), .023, m['tire'])
        frame.ellipsoid(coord(538, 410, side * .14), (.073, .19, .128), m['canvas'], sides=20)
        frame.ellipsoid(coord(537, 397, side * .181), (.051, .185, .074), m['leather'], sides=16, bands=8)
        badge = coord(531, 410, side * .218)
        frame.ellipsoid(badge, (.008, .054, .027), m['cream'], sides=16, bands=8)
        x, y, z = badge
        frame.tube(((x + side * .007, y - .038, z + .012), (x + side * .01, y, z - .009),
                    (x + side * .007, y + .038, z + .012)), .0026, m['leather'], sides=6)
    frame.ellipsoid(seat, (.110, .113, .032), m['leather'])
    frame.ellipsoid(coord(639, 482, .048), (.029, .275, .042), m['teal'], pitch=.055)
    frame.ellipsoid(crank + Vector((.074, 0, 0)), (.021, .058, .058), m['brass'], bands=10)
    frame.tube((neck_top, coord(812, 341), coord(816, 336)), .008, m['steel'], sides=8)
    frame.ellipsoid(coord(815, 335), (.036, .047, .037), m['brass'])
    frame.ellipsoid(coord(825, 335), (.027, .020, .028), m['cream'])
    frame.ellipsoid(coord(785, 302, .16), (.034, .034, .024), m['brass'])
    frame.mesh('CourierBicycle', root)
    return wheels


def build_bird(root, m):
    bird = pivot('PelicanBody', root)
    body = Geometry()
    body.profile([(481, 278, .009, .008), (505, 286, .061, .067), (543, 293, .155, .115),
                  (582, 291, .226, .165), (622, 290, .255, .205), (661, 282, .251, .225),
                  (700, 269, .193, .204), (731, 270, .095, .141), (749, 273, .013, .026)], m['plumage'])
    body.tube([coord(x, y) for x, y in [(672, 274), (691, 244), (698, 215), (700, 190),
                                       (714, 165), (726, 154)]],
              (.195, .171, .134, .111, .125, .114), m['plumage'], sides=28)
    body.ellipsoid(coord(728, 156), (.135, .151, .117), m['plumage'], sides=28)
    body.profile([(741, 203, .088, .090), (761, 213, .120, .142), (788, 227, .119, .146),
                  (822, 230, .105, .123), (867, 225, .067, .078), (917, 217, .035, .042),
                  (949, 213, .012, .019), (957, 212, .003, .007)], m['pouch'])
    body.profile([(743, 174, .111, .035), (770, 179, .121, .039), (803, 186, .112, .033),
                  (850, 196, .075, .028), (906, 207, .052, .023), (951, 212, .024, .018),
                  (961, 216, .010, .018), (957, 223, .005, .008)], m['beak'])
    body.ellipsoid(coord(713, 121), (.142, .195, .106), m['teal'], pitch=.14)
    body.ellipsoid(coord(722, 135), (.150, .191, .023), m['tire'], pitch=.16)
    body.ellipsoid(coord(751, 132), (.137, .120, .017), m['teal'], pitch=-.09)
    body.ellipsoid(coord(736, 115, .105), (.018, .037, .021), m['brass'], pitch=.20)
    body.ellipsoid(coord(703, 220), (.147, .136, .031), m['canvas'], pitch=-.18)
    body.ellipsoid(coord(678, 221, .109), (.044, .046, .038), m['scarf'])
    for side in (-1, 1):
        body.ellipsoid(coord(735, 157, side * .111), (.033, .055, .042), m['cream'])
        body.ellipsoid(coord(740, 156, side * .139), (.0095, .022, .024), m['tire'], bands=8)
        body.ellipsoid(coord(743, 153, side * .147), (.0035, .006, .006), m['cream'], sides=10, bands=6)
        body.ellipsoid(coord(774, 176, side * .105), (.009, .022, .006), m['pouch'], pitch=-.20)
        body.ellipsoid(coord(650, 282, side * .205), (.071, .26, .125), m['cream'], pitch=-.23)
        body.tube([coord(670, 279, side * .227), coord(717, 280, side * .251),
                   coord(754, 299, side * .260), coord(789, 306, side * .253)],
                  (.084, .067, .039, .019), m['plumage'], sides=14)
        for i in range(5):
            body.ellipsoid(coord(649 - i * 14, 317 - i * 8, side * (.228 - i * .019)),
                           (.022, .108, .027), m['feather'], pitch=-.26, sides=14, bands=8)
        for i in range(4):
            start = coord(535 - i * 11, 281 - i * 4, side * (.092 + i * .014))
            body.ellipsoid(start, (.022, .117 - i * .013, .025), m['tail'],
                           pitch=-.38 - .07 * i, sides=14, bands=8)
    body.mesh('PelicanPlumage', bird)

    knot = coord(677, 218, .109)
    scarf = pivot('ScarfRibbons', bird, knot)
    tails = Geometry()
    tails.tube([knot, coord(648, 208, .158), coord(605, 192, .178), coord(559, 191, .169)],
               (.038, .033, .027, .012), m['scarf'], sides=12)
    tails.tube([knot, coord(647, 223, .147), coord(610, 219, .145), coord(568, 228, .131)],
               (.035, .026, .021, .010), m['canvas'], sides=12)
    tails.mesh('ScarfRibbonMesh', scarf, knot)
    return bird, scarf


def build_leg(root, m, side):
    label = 'Near' if side > 0 else 'Far'
    results = []
    for name, radii, material in [('Thigh', (.027, .020), 'beak'), ('Shin', (.019, .012), 'pouch'),
                                   ('Crank', (.013, .013), 'steel')]:
        obj = pivot(label + name, root)
        obj.rotation_mode = 'QUATERNION'
        geometry = Geometry()
        geometry.tube(((0, 0, 0), (0, 0, 1)), radii, m[material], sides=10)
        geometry.mesh(label + name + 'Mesh', obj)
        results.append(obj)
    pedal = pivot(label + 'Pedal', root)
    geometry = Geometry()
    geometry.ellipsoid((0, 0, -.004), (.062, .081, .013), m['tire'], sides=14, bands=8)
    geometry.tube(((-side * .006, -12 * SCALE, 14 * SCALE), (0, -.023, .029),
                   (0, .017, .021)), (.015, .023, .025), m['beak'], sides=12)
    geometry.ellipsoid((0, .010, .020), (.045, .059, .019), m['beak'], sides=16, bands=8)
    for i in range(3):
        geometry.ellipsoid(((i - 1) * .024, .055, .015), (.014, .031, .010),
                           m['beak'], sides=10, bands=6)
    geometry.mesh(label + 'PedalFootMesh', pedal)
    return (*results, pedal)


def link(segment, start, end, frame):
    delta = end - start
    rotation = delta.to_track_quat('Z', 'Y')
    if segment.rotation_quaternion.dot(rotation) < 0:
        rotation.negate()
    segment.location = start
    segment.rotation_quaternion = rotation
    segment.scale.z = delta.length
    for channel in ('location', 'rotation_quaternion', 'scale'):
        segment.keyframe_insert(channel, frame=frame, group='Pedal linkage')


def bake(wheels, bird, scarf, legs):
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
    for step in range(CYCLE_FRAMES * CYCLE_COUNT + 1):
        frame = step + 1
        phase = .23 + math.tau * step / CYCLE_FRAMES
        bob = 1.65 * math.sin(2 * phase - .65)
        bird.location.z = -bob * SCALE
        bird.keyframe_insert('location', index=2, frame=frame)
        motion = math.tau * step / (CYCLE_FRAMES * CYCLE_COUNT)
        scarf.rotation_euler.x = math.radians(2.3 * math.sin(motion * 34) + .8 * math.sin(motion * 52))
        scarf.keyframe_insert('rotation_euler', index=0, frame=frame)
        for wheel in wheels:
            wheel.rotation_euler.x = -WHEEL_TURNS * motion
            wheel.keyframe_insert('rotation_euler', index=0, frame=frame)
        for side, (thigh, shin, crank, pedal) in legs:
            angle = phase + (math.pi if side < 0 else 0)
            px, py = 704 + 31 * math.cos(angle), 472 + 31 * math.sin(angle)
            ax, ay = px - 12, py - 14
            hx, hy = (671, 336 + bob) if side > 0 else (650, 333 + bob)
            dx, dy = ax - hx, ay - hy
            distance = math.hypot(dx, dy)
            along = (75 ** 2 - 107 ** 2 + distance ** 2) / (2 * distance)
            offset = math.sqrt(max(0, 75 ** 2 - along ** 2))
            kx = hx + (along * dx - offset * dy) / distance
            ky = hy + (along * dy + offset * dx) / distance
            knee = coord(kx, ky, side * .147)
            ankle = coord(ax, ay, side * .167)
            pedal.location = coord(px, py, side * .173)
            pedal.keyframe_insert('location', frame=frame)
            link(thigh, coord(hx, hy, side * .120), knee, frame)
            link(shin, knee, ankle, frame)
            link(crank, coord(704, 472, side * .104), pedal.location, frame)


def setup_preview(scene):
    stage = Geometry()
    floor_material = surface('Preview floor', '7E9E89', roughness=.92)
    stage.ellipsoid((0, 0, -.064), (200, 200, .062), floor_material, sides=32, bands=4)
    stage.mesh('PreviewFloor', None)
    bpy.ops.object.camera_add(location=(4.45, 2.38, 2.45))
    camera = bpy.context.object
    camera.rotation_euler = (Vector((0, .04, .92)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 3.18
    scene.camera = camera
    for position, energy, color, size in [((3, 1, 5), 650, (1, .86, .64), 4),
                                           ((-2, -1, 3), 340, (.65, .84, 1), 3),
                                           ((-.5, 3, 4), 410, (1, .94, .81), 2.5)]:
        bpy.ops.object.light_add(type='AREA', location=position)
        light = bpy.context.object
        light.data.energy = energy
        light.data.color = color
        light.data.shape = 'DISK'
        light.data.size = size
        light.rotation_euler = (Vector((0, 0, .72)) - light.location).to_track_quat('-Z', 'Y').to_euler()
    if scene.world is None:
        scene.world = bpy.data.worlds.new('Courier Studio')
    scene.world.color = (.32, .32, .32)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.context.preferences.filepaths.save_version = 0
    scene.unit_settings.system = 'METRIC'
    scene.render.fps = FPS
    scene.frame_end = CYCLE_FRAMES * CYCLE_COUNT + 1
    m = {name: surface('Courier_' + name, color, metal, roughness) for name, color, metal, roughness in [
        ('teal', '357F73', .54, .35), ('tire', '263E39', .03, .76), ('steel', 'B1BEAF', .73, .30),
        ('brass', 'E3AE58', .63, .33), ('cream', 'F6E8C6', .0, .59), ('plumage', 'FBEFD8', .0, .57),
        ('feather', 'D6D5B8', .0, .71), ('tail', '5B7265', .0, .70), ('beak', 'F0B94C', .0, .53),
        ('pouch', 'E6A770', .0, .58), ('scarf', 'AE422F', .0, .77), ('canvas', 'D36C4A', .0, .80),
        ('leather', '794E36', .0, .66),
    ]}
    root = pivot('PelicanExpress')
    wheels = build_bicycle(root, m)
    bird, scarf = build_bird(root, m)
    legs = [(side, build_leg(root, m, side)) for side in (-1, 1)]
    bake(wheels, bird, scarf, legs)
    scene.frame_set(1)
    model_objects = [root, *root.children_recursive]
    meshes = [o for o in model_objects if o.type == 'MESH']
    for obj in meshes:
        obj.data.calc_loop_triangles()
    triangle_count = sum(len(obj.data.loop_triangles) for obj in meshes)
    assert triangle_count < 45000, triangle_count
    assert all(obj.animation_data and obj.animation_data.action for obj in [bird, scarf, *wheels])
    print('PELICAN: exporting baked animation', flush=True)
    for obj in model_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = root
    art = ROOT / 'Unity' / 'Assets' / 'Art'
    art.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.fbx(filepath=str(art / 'PelicanExpress.fbx'), use_selection=True,
                             object_types={'EMPTY', 'MESH'}, axis_forward='-Z', axis_up='Y',
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS',
                             bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                             bake_anim_force_startend_keying=True, bake_anim_simplify_factor=.10)

    setup_preview(scene)
    scene.frame_set(10)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 3
    scene.view_settings.view_transform = 'AgX'
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'Blender' / 'PelicanExpress.blend'), compress=True)
    process = ROOT / 'Process' / 'PelicanExpress'
    process.mkdir(parents=True, exist_ok=True)
    stats = {'source': 'pelican-express.html', 'meshes': len(meshes), 'triangles': triangle_count,
             'frame_rate': FPS, 'cycle_seconds': CYCLE_FRAMES / FPS,
             'clip_seconds': CYCLE_FRAMES * CYCLE_COUNT / FPS, 'wheel_radius_m': WHEEL_RADIUS,
             'travel_speed_mps': WHEEL_RADIUS * math.tau * WHEEL_TURNS / (CYCLE_FRAMES * CYCLE_COUNT / FPS)}
    (process / 'model_audit.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
    if args.preview:
        scene.render.filepath = str(process / 'preview.png')
        bpy.ops.render.render(write_still=True)
    print('PELICAN: complete', json.dumps(stats), flush=True)


if __name__ == '__main__':
    main()
