# Convert the user's pickup-truck.blend into the game's truck_body.glb.
# blender --background pickup-truck.blend --python import_pickup.py -- <out_glb>
#
# The source truck faces +Y with the driver on its left (-X). Game assets face -Y,
# so everything is turned 180 deg about Z (driver ends up at +X = Godot +X, the left).
# Scale is already real-world (wheel radius ~0.41 m), so it is kept 1:1; the
# Godot side fits its wheels/collision/camera to this geometry.
import bpy, sys, math
from mathutils import Vector, Matrix

out = sys.argv[sys.argv.index("--") + 1]

# material name -> game library name ("Orig_" = keep the source material as-is)
MAT_MAP = {
    "Material_0": "Orig_PickupExterior",
    "Cab trim - dark graphite": "BlackPlastic",
    "Dashboard - charcoal": "DashVinyl",
    "Door interior - warm burgundy": "Orig_DoorCard",
    "Gauge faces and rubber": "GaugeFace",
    "Glass - transparent": "Glass",
    "Interior brushed metal": "Chrome",
    "Seat fabric - slate": "SeatFabric",
    "Instrument marks": "Orig_InstrumentMarks",
    "Seat stitching": "Orig_Stitching",
    "Radio indicators": "Orig_RadioIndicators",
    "Grille emblem gold": "Orig_Emblem",
}
for m in bpy.data.materials:
    if m.name in MAT_MAP:
        m.name = MAT_MAP[m.name]
pe = bpy.data.materials.get("Orig_PickupExterior")
if pe:
    pe.use_backface_culling = False  # seen from inside the cab too

sc = bpy.context.scene
# bake the parent transform (scale 5.785, -90 deg) and modifiers into world-space meshes
for o in list(sc.objects):
    if o.type == "MESH":
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
dg = bpy.context.evaluated_depsgraph_get()
for o in list(sc.objects):
    if o.type != "MESH":
        continue
    ev = o.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    me.transform(o.matrix_world)
    o.modifiers.clear()
    o.data = me
    o.matrix_world = Matrix.Identity(4)

# driver eye position from the file's DriverView empty
dv = sc.objects.get("DriverView")
eye = dv.matrix_world.translation.copy() if dv else Vector((-0.42, 0.03, 1.73))
for o in list(sc.objects):
    if o.type != "MESH":
        bpy.data.objects.remove(o)

turn = Matrix.Rotation(math.pi, 4, "Z")
root = bpy.data.objects.new("PickupBody", None)
sc.collection.objects.link(root)


def add_empty(name, loc, parent=root, rot=None):
    e = bpy.data.objects.new(name, None)
    sc.collection.objects.link(e)
    e.parent = parent
    e.location = loc
    if rot:
        e.rotation_euler = rot
    return e


# steering wheel parts -> a pivot whose local Z is the column axis (Godot local Y)
sw_parts = [o for o in sc.objects if o.name.startswith("Steering wheel")]
rim = sc.objects.get("Steering wheel rim")
for o in sc.objects:
    if o.type == "MESH":
        o.data.transform(turn)
pivot = None
if rim:
    vs = [v.co for v in rim.data.vertices]
    c = sum(vs, Vector()) / len(vs)
    # rim normal = direction of least spread (smallest bbox extent)
    ext = [max(v[i] for v in vs) - min(v[i] for v in vs) for i in range(3)]
    ax = ext.index(min(ext))
    normal = Vector([1.0 if i == ax else 0.0 for i in range(3)])
    if ax == 1:
        normal = Vector((0, 1, 0))  # point back toward the driver (so turning left spins it left)
    q = Vector((0, 0, 1)).rotation_difference(normal)
    pivot = add_empty("SteeringPivot", c, rot=q.to_euler())
    inv = pivot.matrix_world.inverted()
    bpy.context.view_layer.update()
    inv = pivot.matrix_world.inverted()
    for o in sw_parts:
        o.data.transform(inv)
        o.parent = pivot

# wheels: origin at their centre so they can spin under VehicleWheel3D
for o in sc.objects:
    if o.type == "MESH" and o.name.startswith("Wheel"):
        vs = [v.co for v in o.data.vertices]
        mn = Vector([min(v[i] for v in vs) for i in range(3)])
        mx = Vector([max(v[i] for v in vs) for i in range(3)])
        c = (mn + mx) / 2
        # centre on the tyre's axis: use the tyre height for Z/Y, mean X
        o.data.transform(Matrix.Translation(-c))
        o.location = c
        print("WHEEL", o.name, tuple(round(x, 3) for x in c), "r", round((mx.z - mn.z) / 2, 3), "w", round(mx.x - mn.x, 3))

for o in sc.objects:
    if o.type == "MESH" and o.parent is None:
        o.parent = root

eye_t = turn @ eye
add_empty("DriverView", eye_t)
# headlight anchors at the front corners (body front face, lamp height)
body = sc.objects.get("ExteriorBody")
if body:
    vs = [v.co for v in body.data.vertices]
    front = min(v.y for v in vs)
    add_empty("HeadlightL", Vector((0.72, front + 0.05, 1.04)))
    add_empty("HeadlightR", Vector((-0.72, front + 0.05, 1.04)))
    mn = Vector([min(v[i] for v in vs) for i in range(3)])
    mx = Vector([max(v[i] for v in vs) for i in range(3)])
    print("BODY min", tuple(round(x, 3) for x in mn), "max", tuple(round(x, 3) for x in mx))
print("EYE", tuple(round(x, 3) for x in eye_t))
if pivot:
    print("PIVOT", tuple(round(x, 3) for x in pivot.location))

bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True,
                          export_yup=True, export_image_format="AUTO", export_extras=False)
print("EXPORTED", out)
