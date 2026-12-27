"""Photograph the existing neural nodes and animated ribbons without the outer housing."""
from pathlib import Path

import bpy
from mathutils import Vector

root=Path(__file__).resolve().parents[1]
bpy.ops.wm.open_mainfile(filepath=str(root/"Blender/Nautilus.blend"))
scene=bpy.context.scene
anchor=scene.objects["NeuralCloudAnchor"]
nodes=scene.objects["Neural_Nodes"]
ribbons=scene.objects["Neural_AnimatedSynapses"]
assert nodes.parent==ribbons.parent==anchor and anchor["visible_edge_count"]==3072
for obj in scene.objects:
    if obj.type=="MESH":
        obj.hide_render=obj!=nodes and obj!=ribbons
scene.frame_set(71)
center=anchor.matrix_world.translation
data=bpy.data.cameras.new("Neural cutaway")
camera=bpy.data.objects.new("Neural cutaway",data)
scene.collection.objects.link(camera)
scene.camera=camera
camera.location=center+Vector((5,.38,.50))
camera.rotation_euler=(center-camera.location).to_track_quat("-Z","Y").to_euler()
data.type="ORTHO"
aspect=1.3333333
bpy.context.view_layer.update()
inverse=camera.rotation_euler.to_quaternion().inverted()
coords=[inverse@(obj.matrix_world@Vector(q)-center) for obj in (nodes,ribbons) for q in obj.bound_box]
data.ortho_scale=2.12*max(max(abs(p.x),abs(p.y)*aspect) for p in coords)
world=bpy.data.worlds.new("Graph studio")
scene.world=world
world.use_nodes=True
world.node_tree.nodes.clear()
bg=world.node_tree.nodes.new("ShaderNodeBackground")
out=world.node_tree.nodes.new("ShaderNodeOutputWorld")
world.node_tree.links.new(bg.outputs[0],out.inputs["Surface"])
bg.inputs["Color"].default_value=(.005,.013,.022,1)
bg.inputs["Strength"].default_value=.7
scene.render.engine="CYCLES"
scene.cycles.device="CPU"
scene.cycles.samples=5
scene.cycles.use_denoising=False
scene.render.threads_mode="FIXED"
scene.render.threads=4
scene.render.resolution_x,scene.render.resolution_y=1280,960
scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG"
scene.render.image_settings.color_mode="RGB"
scene.view_settings.view_transform="AgX"
scene.view_settings.exposure=-.8
scene.render.filepath=str(root/"Process/Nautilus/neural_cutaway.png")
bpy.ops.render.render(write_still=True)
