# Render the 1024x1024 app icon: the pickup's headlights in a dark garage with "100 DAYS".
# blender --background --factory-startup --python make_icon.py -- <pickup.glb> <out.png>
import bpy, sys, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
glb, out = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x = sc.render.resolution_y = 1024
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Punchy"
w = bpy.data.worlds.new("W")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.01, 0.009, 1)
sc.world = w

bpy.ops.import_scene.gltf(filepath=glb)
# 3/4 front view of the truck (front faces -Y)
cam_d = bpy.data.cameras.new("C")
cam_d.lens = 42
cam = bpy.data.objects.new("C", cam_d)
sc.collection.objects.link(cam)
cam.location = (3.6, -6.2, 1.35)
tgt = Vector((0.1, -0.6, 0.95))
cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
sc.camera = cam

def light(name, kind, loc, energy, color, size=1.0, rot=None):
    d = bpy.data.lights.new(name, kind)
    d.energy = energy
    d.color = color
    if hasattr(d, "shadow_soft_size"):
        d.shadow_soft_size = size
    o = bpy.data.objects.new(name, d)
    sc.collection.objects.link(o)
    o.location = loc
    if rot:
        o.rotation_euler = rot
    return o

# cold moonlight rim, warm bulb overhead, headlight glow
light("Key", "AREA", (-3, 2, 5), 900, (0.55, 0.65, 1.0), 4)
light("Bulb", "POINT", (1.5, -1.5, 3.2), 600, (1.0, 0.72, 0.42), 0.3)
for x in (0.72, -0.72):
    light("HL", "POINT", (x, -2.85, 1.04), 160, (1.0, 0.93, 0.75), 0.08)
# floor
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
fl = bpy.context.object
m = bpy.data.materials.new("Floor")
m.use_nodes = True
b = m.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.05, 0.045, 0.04, 1)
b.inputs["Roughness"].default_value = 0.35
fl.data.materials.append(m)

# title text
def text(body, size, loc, col, emit):
    bpy.ops.object.text_add(location=(0, 0, 0))
    t = bpy.context.object
    t.data.body = body
    t.data.size = size
    t.data.align_x = "CENTER"
    t.data.extrude = 0.02
    t.parent = cam
    t.location = loc
    t.rotation_euler = (0, 0, 0)
    mt = bpy.data.materials.new("T")
    mt.use_nodes = True
    p = mt.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = col
    p.inputs["Emission Color"].default_value = col
    p.inputs["Emission Strength"].default_value = emit
    t.data.materials.append(mt)

text("100", 0.5, (0, 0.47, -2.2), (0.95, 0.78, 0.45, 1), 2.5)
text("DAYS", 0.26, (0, -0.56, -2.2), (0.8, 0.08, 0.05, 1), 3.0)
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print("ICON", out)
