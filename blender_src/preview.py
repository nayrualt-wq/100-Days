# Render quick workbench previews of exported GLBs.
# blender --background --factory-startup --python preview.py -- <models_dir> <out_dir> name:camx,camy,camz:tx,ty,tz ...
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MD, OD = argv[0], argv[1]
for spec in argv[2:]:
    name, cam, tgt = spec.split(":")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(MD, name + ".glb"))
    sc = bpy.context.scene
    camd = bpy.data.cameras.new("c"); camd.lens = 28
    co = bpy.data.objects.new("c", camd); sc.collection.objects.link(co)
    co.location = Vector([float(v) for v in cam.split(",")])
    d = Vector([float(v) for v in tgt.split(",")]) - co.location
    co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.camera = co
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_cavity = True
    sc.display.shading.show_shadows = True
    sc.render.resolution_x = 900; sc.render.resolution_y = 600
    sc.render.filepath = os.path.join(OD, "prev_" + name + ".png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name)
