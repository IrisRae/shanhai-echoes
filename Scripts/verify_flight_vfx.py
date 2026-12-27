"""Measure the baked flight, the five aft shock cells and the hero camera framing."""
import json
import math
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from flight_sample import load_ground

ROOT=Path(__file__).resolve().parents[1]


def verify(scene):
    ship=scene.objects["Nautilus"]
    nozzle=scene.objects["MachNozzle"]
    rings=sorted((o for o in nozzle.children if o.name.startswith("MachRing_")),key=lambda o:o.name)
    assert len(rings)==5
    camera=next(o for o in scene.objects if o.name.startswith("SHOT 05"))
    ground=load_ground()
    clip=json.loads((ROOT/"Process/Nautilus/flight_sample.json").read_text(encoding="utf-8"))
    measurements=[]
    norm=Vector((0,-1,0))
    meshes=[o for o in ship.children_recursive if o.type=="MESH"]
    clearance=float("inf")
    align=1.
    path_length=0.
    previous=None
    max_deviation=0.
    positions=[]
    for sample in clip["samples"]:
        scene.frame_set(1+round(24*sample["t"]))
        raw=sample["position"]
        expected=Vector((raw[0],raw[2],raw[1]))
        actual=ship.matrix_world.translation.copy()
        max_deviation=max(max_deviation,(actual-expected).length)
        if previous is not None:
            path_length+=(actual-previous).length
        previous=actual
        positions.append(actual)
        if round(sample["t"]*8)%4:continue
        for obj in meshes:
            for corner in obj.bound_box:
                p=obj.matrix_world@Vector(corner)
                clearance=min(clearance,p.z-ground(p.x,p.y))
    for i in range(1,len(positions)-1):
        delta=positions[i+1]-positions[i-1]
        scene.frame_set(1+3*i)
        a=ship.matrix_world.to_quaternion()@norm
        if delta.length>.001:
            align=min(align,a.dot(delta.normalized()))
    previous=scene.frame_current
    for t in (0,12,22,37,39.5,42,44.5,46.75,55,65.75):
        scene.frame_set(1+round(24*t))
        p=ship.matrix_world.translation
        nozz=nozzle.matrix_world.translation
        centers=[ring.matrix_world.translation for ring in rings]
        axis=(centers[-1]-nozz).normalized()
        aft=-axis.dot(ship.matrix_world.to_quaternion()@norm)
        record=dict(t=t,frame=scene.frame_current,position_unity_m=[round(v,3) for v in (p.x,p.z,p.y)],
                    nozzle_axis_opposes_bow_dot=round(aft,6),ring1_radius_scale=round(rings[0].scale.x,5))
        if 37<=t<47:
            corners=[ring.matrix_world@Vector(q) for ring in rings for q in ring.bound_box]
            ndc=[world_to_camera_view(scene,camera,q) for q in corners]
            extent=[min(q.x for q in ndc),min(q.y for q in ndc),max(q.x for q in ndc),max(q.y for q in ndc)]
            assert min(extent[:2])>.02 and max(extent[2:])<.98 and min(q.z for q in ndc)>0,extent
            record["ring_bounds_normalized"]=list(map(lambda v:round(v,4),extent))
        assert aft>.99
        measurements.append(record)
    scene.frame_set(1)
    measured=dict(seed=clip["seed"],sample_count=len(positions),length_s=66,travel_m=round(path_length,3),
        interpolation_sample_hz=8,clearance_probe_hz=2,min_mesh_box_corner_ground_clearance_m=round(clearance,3),
        min_heading_dot=round(align,6),max_expected_position_error_m=round(max_deviation,6),
        local_nozzle_blender_xyz_m=list(nozzle.location),rings=[r.name for r in rings],
        ring_offsets_m=[round(r.location.y,3) for r in rings],samples=measurements)
    assert clearance>2 and align>.98 and max_deviation<.005 and path_length>100,measured
    (ROOT/"Process/Nautilus/flight_vfx_validation.json").write_text(json.dumps(measured,indent=2),encoding="utf-8")
    print("Flight verified",clearance,align,path_length,flush=True)
