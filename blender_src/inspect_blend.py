# Print the structure of a .blend: objects, hierarchy, bounds, materials, textures.
# blender --background <file.blend> --python inspect_blend.py
import bpy
from mathutils import Vector

sc = bpy.context.scene
print("=== SCENE", sc.name, "unit scale", sc.unit_settings.scale_length, "objects", len(sc.objects))


def world_bounds(objs):
    mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != "MESH":
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    return mn, mx


def walk(o, depth=0):
    b = ""
    if o.type == "MESH":
        mn, mx = world_bounds([o])
        b = "dims=(%.2f,%.2f,%.2f) ctr=(%.2f,%.2f,%.2f) verts=%d mats=%s" % (
            mx.x - mn.x, mx.y - mn.y, mx.z - mn.z, (mx.x + mn.x) / 2, (mx.y + mn.y) / 2, (mx.z + mn.z) / 2,
            len(o.data.vertices), [s.material.name if s.material else None for s in o.material_slots])
    mods = [m.type for m in o.modifiers]
    print("  " * depth + f"- {o.name} [{o.type}] loc={tuple(round(v, 3) for v in o.location)} rot={tuple(round(v, 2) for v in o.rotation_euler)} scale={tuple(round(v, 3) for v in o.scale)} {b} mods={mods}")
    for c in o.children:
        walk(c, depth + 1)


for o in sc.objects:
    if o.parent is None:
        walk(o)

mn, mx = world_bounds(list(sc.objects))
print("=== TOTAL BOUNDS min", tuple(round(v, 3) for v in mn), "max", tuple(round(v, 3) for v in mx))
print("=== MATERIALS")
for m in bpy.data.materials:
    texs = []
    if m.node_tree:
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                texs.append(f"{n.image.name} packed={bool(n.image.packed_file)} path={n.image.filepath}")
    print(" ", m.name, "users", m.users, texs)
print("=== IMAGES")
for i in bpy.data.images:
    print(" ", i.name, i.size[:], "packed", bool(i.packed_file), i.filepath)
