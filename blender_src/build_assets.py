# 100 DAYS - Blender asset builder.
# blender --background --factory-startup --python build_assets.py -- <out_dir> [asset ...]
# Blender is Z-up with the "front" of every asset facing -Y; the glTF exporter
# converts to Godot's Y-up where the front faces +Z.  (Godot (x, y, z) = Blender (x, z, -y))
# Materials are exported by NAME only; the game replaces them with its PBR library.
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
ONLY = set(argv[1:])
os.makedirs(OUT, exist_ok=True)
CUTTERS = []
R = math.radians


# =================================================================== utils ==
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    CUTTERS.clear()


def M(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def smooth_obj(o, angle=40):
    me = o.data
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=R(angle))
    except Exception:
        pass


def link(name, bm, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), smooth=True, angle=40):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if isinstance(mat, (list, tuple)):
        for m in mat:
            me.materials.append(M(m))
    else:
        me.materials.append(M(mat))
    if parent is not None:
        o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    if smooth:
        smooth_obj(o, angle)
    return o


def new_bm():
    bm = bmesh.new()
    bm.loops.layers.uv.new()
    return bm


def bevel(o, w, seg=2):
    md = o.modifiers.new("Bevel", "BEVEL")
    md.width = w
    md.segments = seg
    md.limit_method = "ANGLE"
    try:
        md.harden_normals = True
    except Exception:
        pass
    return o


def box(name, size, loc, mat, bev=0.0, parent=None, rot=(0, 0, 0), seg=2):
    bm = new_bm()
    bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    o = link(name, bm, mat, parent, loc, rot, smooth=bev > 0)
    if bev > 0:
        bevel(o, bev, seg)
    return o


def box_mm(name, mn, mx, mat, bev=0.0, parent=None, seg=2):
    """box from min/max corners (in parent space)"""
    size = [mx[i] - mn[i] for i in range(3)]
    loc = [(mx[i] + mn[i]) / 2 for i in range(3)]
    return box(name, size, loc, mat, bev, parent, seg=seg)


def cyl(name, r, depth, loc, mat, rot=(0, 0, 0), seg=24, r2=None, parent=None, bev=0.0, caps=True):
    bm = new_bm()
    bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=seg, radius1=r,
                          radius2=r if r2 is None else r2, depth=depth, calc_uvs=True)
    o = link(name, bm, mat, parent, loc, rot)
    if bev > 0:
        bevel(o, bev, 2)
    return o


def sphere(name, r, loc, mat, scale=(1, 1, 1), parent=None, seg=24, rings=16):
    bm = new_bm()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r, calc_uvs=True)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    return link(name, bm, mat, parent, loc)


def torus(name, R_, r, loc, mat, rot=(0, 0, 0), parent=None, seg=32, sseg=12):
    bm = new_bm()
    verts = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ring = []
        for j in range(sseg):
            b = 2 * math.pi * j / sseg
            x = (R_ + r * math.cos(b)) * math.cos(a)
            y = (R_ + r * math.cos(b)) * math.sin(a)
            z = r * math.sin(b)
            ring.append(bm.verts.new((x, y, z)))
        verts.append(ring)
    for i in range(seg):
        for j in range(sseg):
            a = verts[i][j]; b = verts[(i + 1) % seg][j]
            c = verts[(i + 1) % seg][(j + 1) % sseg]; d = verts[i][(j + 1) % sseg]
            bm.faces.new((a, b, c, d))
    return link(name, bm, mat, parent, loc, rot)


def prism(name, pts2d, depth, axis, offset, mat, parent=None):
    """extrude a 2D polygon. axis 'y': polygon in XZ plane extruded along Y from offset."""
    bm = new_bm()
    v0 = []; v1 = []
    for (a, b) in pts2d:
        if axis == "y":
            v0.append(bm.verts.new((a, offset, b))); v1.append(bm.verts.new((a, offset + depth, b)))
        else:  # 'x': polygon in YZ plane
            v0.append(bm.verts.new((offset, a, b))); v1.append(bm.verts.new((offset + depth, a, b)))
    n = len(pts2d)
    bm.faces.new(v0[::-1]); bm.faces.new(v1)
    for i in range(n):
        bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm, mat, parent, smooth=False)


def tube(name, pts, r, mat, parent=None, seg=10):
    """chain of cylinders along points (pipes, frame rails, cords)"""
    objs = []
    for i in range(len(pts) - 1):
        a = Vector(pts[i]); b = Vector(pts[i + 1])
        d = b - a
        o = cyl(f"{name}_{i}", r, d.length + r * 0.5, (a + b) / 2, mat, seg=seg, parent=parent)
        o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        objs.append(o)
    return objs


def skin_limb(name, pts, radii, mat, parent=None, loc=(0, 0, 0), subdiv=2):
    """organic limb: vertex chain + skin modifier + subdivision"""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in pts], [(i, i + 1) for i in range(len(pts) - 1)], [])
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(M(mat))
    sk = o.modifiers.new("Skin", "SKIN")
    for i, r in enumerate(radii):
        rr = r if isinstance(r, (tuple, list)) else (r, r)
        me.skin_vertices[0].data[i].radius = rr
    me.skin_vertices[0].data[0].use_root = True
    sk.use_smooth_shade = True
    sd = o.modifiers.new("Sub", "SUBSURF")
    sd.levels = subdiv
    sd.render_levels = subdiv
    if parent is not None:
        o.parent = parent
    o.location = loc
    return o


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


def cut(o, cutter):
    md = o.modifiers.new("Cut", "BOOLEAN")
    md.operation = "DIFFERENCE"
    md.object = cutter
    try:
        md.solver = "EXACT"
    except Exception:
        pass
    if cutter not in CUTTERS:
        CUTTERS.append(cutter)
    return o


def noise_displace(o, strength, scale, seed=0):
    rnd = random.Random(seed)
    off = Vector((rnd.uniform(0, 100), rnd.uniform(0, 100), rnd.uniform(0, 100)))
    from mathutils import noise
    for v in o.data.vertices:
        p = v.co * (1.0 / scale) + off
        v.co += v.normal * noise.noise(p) * strength


def finalize_and_export(fname):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or o in CUTTERS or not o.modifiers:
            continue
        eo = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(eo, preserve_all_data_layers=True, depsgraph=dg)
        o.modifiers.clear()
        o.data = me
    for c in CUTTERS:
        bpy.data.objects.remove(c, do_unlink=True)
    CUTTERS.clear()
    path = os.path.join(OUT, fname)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True,
                              export_apply=False, export_materials="EXPORT",
                              export_animations=False, export_cameras=False, export_lights=False)
    print("EXPORTED", fname)


def want(n):
    return not ONLY or n in ONLY


# ================================================================== garage ==
# Interior: x -3.5..3.5, y 0 (door) .. 12.5 (back). Garage y 0..9, bedroom y 9..12.5.
def build_garage():
    reset()
    root = empty("Garage")
    T = 0.2; H = 3.0
    box_mm("Slab", (-3.9, -0.6, -0.25), (3.9, 12.9, 0.0), "Concrete", parent=root)
    box_mm("Apron", (-2.9, -1.6, -0.25), (2.9, -0.6, -0.03), "Concrete", 0.02, parent=root)
    box_mm("BedroomFloor", (-3.5, 9.05, 0.0), (3.5, 12.5, 0.02), "Carpet", parent=root)

    def wall(name, mn, mx, mat="Cinderblock"):
        return box_mm(name, mn, mx, mat, 0.01, parent=root, seg=1)

    # left wall (-x) with window at y 3.3..4.3, z 1.3..2.2
    wall("WallL_a", (-3.5 - T, -T, 0), (-3.5, 3.3, H))
    wall("WallL_b", (-3.5 - T, 4.3, 0), (-3.5, 12.5 + T, H))
    wall("WallL_c", (-3.5 - T, 3.3, 0), (-3.5, 4.3, 1.3))
    wall("WallL_d", (-3.5 - T, 3.3, 2.2), (-3.5, 4.3, H))
    # right wall (+x) with bedroom window y 10.2..11.2, z 1.1..2.0
    wall("WallR_a", (3.5, -T, 0), (3.5 + T, 10.2, H))
    wall("WallR_b", (3.5, 11.2, 0), (3.5 + T, 12.5 + T, H))
    wall("WallR_c", (3.5, 10.2, 0), (3.5 + T, 11.2, 1.1))
    wall("WallR_d", (3.5, 10.2, 2.0), (3.5 + T, 11.2, H))
    # back wall
    wall("WallBack", (-3.5 - T, 12.5, 0), (3.5 + T, 12.5 + T, H))
    # front wall around a 5m x 2.6m door opening
    wall("WallF_l", (-3.5 - T, -T, 0), (-2.5, 0, H))
    wall("WallF_r", (2.5, -T, 0), (3.5 + T, 0, H))
    wall("WallF_top", (-2.5, -T, 2.6), (2.5, 0, H))
    # door frame trim (wood) + door track rails
    box_mm("DoorTrimL", (-2.62, -0.26, 0), (-2.5, 0.02, 2.62), "WoodBeam", 0.01, parent=root)
    box_mm("DoorTrimR", (2.5, -0.26, 0), (2.62, 0.02, 2.62), "WoodBeam", 0.01, parent=root)
    box_mm("DoorTrimT", (-2.62, -0.26, 2.6), (2.62, 0.02, 2.72), "WoodBeam", 0.01, parent=root)
    for s in (-1, 1):
        x = s * 2.56
        box_mm(f"TrackV{s}", (x - 0.03, 0.02, 0.0), (x + 0.03, 0.08, 2.6), "Steel", parent=root)
        box_mm(f"TrackH{s}", (x - 0.03, 0.02, 2.62), (x + 0.03, 3.0, 2.68), "Steel", parent=root)
        tube(f"TrackHang{s}", [(x, 2.9, 2.68), (x, 2.9, 3.0)], 0.015, "Steel", parent=root)
    # gables (weathered siding)
    ridge = 4.1
    for nm, y0 in (("GableF", -T), ("GableB", 12.5)):
        prism(nm, [(-3.5 - T, H), (3.5 + T, H), (0, ridge)], T, "y", y0, "WoodSiding", parent=root)
    # corrugated roof sheets
    for side in (-1, 1):
        build_roof_sheet(root, side, H, ridge)
    # rafters / tie beams / ridge beam
    y = 0.0
    while y <= 12.6:
        for side in (-1, 1):
            a = Vector((side * 3.6, y, H - 0.02)); b = Vector((0, y, ridge - 0.12))
            d = b - a
            r = box(f"Rafter_{side}_{y:.1f}", (0.06, 0.16, d.length), (a + b) / 2, "WoodBeam", 0.006, parent=root)
            r.rotation_euler = (0, -side * math.atan2(abs(d.x), d.z), 0)
        y += 1.2
    for i, y in enumerate((1.8, 4.2, 6.6, 8.95)):
        box_mm(f"TieBeam{i}", (-3.5, y - 0.04, 2.84), (3.5, y + 0.04, 3.0), "WoodBeam", 0.006, parent=root)
    box_mm("RidgeBeam", (-0.05, -0.2, ridge - 0.3), (0.05, 12.7, ridge - 0.1), "WoodBeam", 0.006, parent=root)
    # bedroom partition (plywood on studs) with doorway x 1.8..2.8
    py0, py1 = 9.0, 9.1
    box_mm("Partition_a", (-3.5, py0, 0), (1.8, py1, H), "Plywood", 0.005, parent=root)
    box_mm("Partition_b", (2.8, py0, 0), (3.5, py1, H), "Plywood", 0.005, parent=root)
    box_mm("Partition_c", (1.8, py0, 2.1), (2.8, py1, H), "Plywood", 0.005, parent=root)
    for nm, mn, mx in (("DoorjambL", (1.72, py0 - 0.03, 0), (1.8, py1 + 0.03, 2.18)),
                       ("DoorjambR", (2.8, py0 - 0.03, 0), (2.88, py1 + 0.03, 2.18)),
                       ("DoorjambT", (1.72, py0 - 0.03, 2.1), (2.88, py1 + 0.03, 2.18))):
        box_mm(nm, mn, mx, "WoodBeam", 0.005, parent=root)
    box_mm("BedroomCeiling", (-3.5, 9.1, 2.62), (3.5, 12.5, 2.66), "Plywood", parent=root)
    # windows
    build_window(root, "WinL", (-3.6, 3.8, 1.75), 1.0, 0.9, axis="x")
    build_window(root, "WinR", (3.6, 10.7, 1.55), 1.0, 0.9, axis="x")
    # light fixtures
    for i, p in enumerate(((0.0, 3.0), (0.0, 6.6))):
        lamp(root, f"Bulb_{i}", (p[0], p[1], 2.84), 0.45)
    lamp(root, "Bulb_2", (-1.0, 10.8, 2.62), 0.25)
    # electrical conduit + junction boxes
    tube("Conduit", [(3.45, 5.4, 1.2), (3.45, 5.4, 2.8), (3.45, 3.0, 2.8), (0.3, 3.0, 2.82)], 0.012, "Steel", parent=root)
    box_mm("JBox", (3.38, 5.3, 1.1), (3.5, 5.5, 1.3), "Steel", 0.005, parent=root)
    box_mm("LightSwitch", (3.44, 8.6, 1.2), (3.5, 8.7, 1.35), "Grunge", 0.004, parent=root)
    # exterior gutter + fascia
    for s in (-1, 1):
        box_mm(f"Fascia{s}", (s * 3.95 - 0.03, -0.5, 2.85), (s * 3.95 + 0.03, 13.0, 3.0), "WoodSiding", parent=root)
        g = cyl(f"Gutter{s}", 0.06, 13.5, (s * 4.02, 6.25, 2.85), "Steel", rot=(R(90), 0, 0), seg=12)
        g.parent = root
    build_garage_props(root)
    finalize_and_export("garage.glb")


def build_roof_sheet(root, side, H, ridge):
    # corrugated sheet, corrugations run down the slope
    eave_x, eave_z = side * 4.0, H - 0.12
    top_x, top_z = 0.0, ridge + 0.02
    length = 13.6; y0 = -0.55
    bm = new_bm()
    nv = int(length / 0.019)
    rows = []
    slope = Vector((top_x - eave_x, 0, top_z - eave_z))
    nrm = Vector((-slope.z, 0, slope.x)).normalized()
    if nrm.z < 0:
        nrm = -nrm
    for k in range(2):
        base = Vector((eave_x, 0, eave_z)) + slope * k
        row = []
        for i in range(nv + 1):
            yy = y0 + length * i / nv
            off = 0.018 * math.sin(2 * math.pi * (yy / 0.076))
            p = base + Vector((0, yy, 0)) + nrm * off
            row.append(bm.verts.new(p))
        rows.append(row)
    for i in range(nv):
        f = bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = link(f"RoofSheet{side}", bm, "CorrugatedMetal", root, smooth=True, angle=80)
    sol = o.modifiers.new("Thick", "SOLIDIFY")
    sol.thickness = 0.006
    # ridge cap
    if side == 1:
        cap = box((f"RidgeCap"), (0.36, length, 0.02), (0, y0 + length / 2, ridge + 0.04), "CorrugatedMetal", parent=root)


def build_window(root, name, c, w, h, axis="x"):
    cx, cy, cz = c
    t = 0.08
    if axis == "x":
        box_mm(name + "_frameT", (cx - 0.1, cy - w / 2, cz + h / 2 - t), (cx + 0.1, cy + w / 2, cz + h / 2), "WoodBeam", 0.005, parent=root)
        box_mm(name + "_frameB", (cx - 0.14, cy - w / 2, cz - h / 2), (cx + 0.14, cy + w / 2, cz - h / 2 + t), "WoodBeam", 0.005, parent=root)
        box_mm(name + "_frameL", (cx - 0.1, cy - w / 2, cz - h / 2), (cx + 0.1, cy - w / 2 + t, cz + h / 2), "WoodBeam", 0.005, parent=root)
        box_mm(name + "_frameR", (cx - 0.1, cy + w / 2 - t, cz - h / 2), (cx + 0.1, cy + w / 2, cz + h / 2), "WoodBeam", 0.005, parent=root)
        box_mm(name + "_mullion", (cx - 0.03, cy - 0.02, cz - h / 2), (cx + 0.03, cy + 0.02, cz + h / 2), "WoodBeam", parent=root)
        box_mm(name + "_glass", (cx - 0.008, cy - w / 2 + t, cz - h / 2 + t), (cx + 0.008, cy + w / 2 - t, cz + h / 2 - t), "GlassDirty", parent=root)


def lamp(root, name, top, drop):
    x, y, z = top
    tube(name + "_cord", [(x, y, z), (x, y, z - drop)], 0.006, "BlackPlastic", parent=root, seg=6)
    cyl(name + "_socket", 0.025, 0.07, (x, y, z - drop - 0.03), "BlackPlastic", parent=root, seg=16)
    cyl(name + "_shade", 0.03, 0.12, (x, y, z - drop - 0.08), "Steel", r2=0.17, seg=28, parent=root, caps=False).rotation_euler = (R(180), 0, 0)
    b = sphere(name, 0.04, (x, y, z - drop - 0.1), "Bulb", scale=(1, 1, 1.3), parent=root)


def crate_box(root, name, mn, mx, mat="Cardboard"):
    return box_mm(name, mn, mx, mat, 0.012, parent=root)


def build_garage_props(root):
    rnd = random.Random(7)
    # --- workbench along left wall y 0.9..3.1
    x0, x1 = -3.5, -2.8
    box_mm("BenchTop", (x0, 0.9, 0.86), (x1, 3.1, 0.92), "WoodBeam", 0.01, parent=root)
    box_mm("BenchShelf", (x0 + 0.02, 0.95, 0.22), (x1 - 0.04, 3.05, 0.26), "Plywood", 0.005, parent=root)
    for (x, y) in ((x0 + 0.06, 0.96), (x1 - 0.06, 0.96), (x0 + 0.06, 3.04), (x1 - 0.06, 3.04), (x1 - 0.06, 2.0)):
        box_mm("BenchLeg", (x - 0.045, y - 0.045, 0), (x + 0.045, y + 0.045, 0.86), "WoodBeam", 0.006, parent=root)
    box_mm("Pegboard", (x0, 1.0, 1.0), (x0 + 0.02, 3.0, 1.9), "Cardboard", parent=root)
    # tools on pegboard
    box_mm("Saw", (x0 + 0.02, 1.2, 1.35), (x0 + 0.03, 1.75, 1.6), "Steel", parent=root)
    box_mm("SawHandle", (x0 + 0.02, 1.72, 1.4), (x0 + 0.05, 1.86, 1.6), "WoodBeam", 0.01, parent=root)
    box_mm("HammerHead", (x0 + 0.03, 2.05, 1.62), (x0 + 0.08, 2.2, 1.66), "DarkMetal", 0.004, parent=root)
    box_mm("HammerShaft", (x0 + 0.04, 2.11, 1.3), (x0 + 0.06, 2.14, 1.64), "WoodBeam", 0.004, parent=root)
    for i in range(5):
        box_mm(f"Wrench{i}", (x0 + 0.02, 2.4 + i * 0.09, 1.3), (x0 + 0.035, 2.43 + i * 0.09, 1.5 + i * 0.03), "Chrome", parent=root)
    torus("HoseCoil", 0.18, 0.025, (x0 + 0.06, 1.4, 1.1), "BlackPlastic", rot=(0, R(90), 0)).parent = root
    # vise + clutter on bench
    box_mm("Vise", (x1 - 0.25, 2.6, 0.92), (x1 - 0.05, 2.85, 1.05), "DarkMetal", 0.01, parent=root)
    cyl("Can1", 0.06, 0.12, (x0 + 0.25, 1.3, 0.98), "RedPaint", seg=18).parent = root
    cyl("Can2", 0.08, 0.16, (x0 + 0.4, 1.55, 1.0), "Steel", seg=18).parent = root
    crate_box(root, "BenchBox", (x0 + 0.05, 2.1, 0.92), (x0 + 0.45, 2.5, 1.12))
    # --- metal shelving along left wall y 5.4..7.4
    sx0, sx1 = -3.5, -3.0
    for (x, y) in ((sx0 + 0.03, 5.4), (sx1, 5.4), (sx0 + 0.03, 7.4), (sx1, 7.4)):
        box_mm("ShelfPost", (x - 0.02, y - 0.02, 0), (x + 0.02, y + 0.02, 2.0), "Steel", parent=root)
    for i, z in enumerate((0.15, 0.65, 1.15, 1.65, 1.98)):
        box_mm(f"Shelf{i}", (sx0, 5.38, z), (sx1 + 0.02, 7.42, z + 0.025), "Steel", parent=root)
        yy = 5.45
        while yy < 7.2 and z < 1.9:
            kind = rnd.random()
            w = rnd.uniform(0.25, 0.5); hgt = rnd.uniform(0.15, 0.4)
            if kind < 0.55:
                crate_box(root, f"Box{i}_{yy:.2f}", (sx0 + 0.04, yy, z + 0.025), (sx0 + 0.04 + rnd.uniform(0.3, 0.44), yy + w, z + 0.025 + hgt))
            elif kind < 0.8:
                for k in range(rnd.randint(1, 3)):
                    cyl(f"Paint{i}_{yy:.2f}_{k}", 0.08, 0.18, (sx0 + 0.15 + k * 0.0, yy + 0.09 + k * 0.17, z + 0.115), rnd.choice(["Steel", "RedPaint", "BarrelPaint"]), seg=18).parent = root
                w = 0.55
            else:
                box_mm(f"Jerry{i}_{yy:.2f}", (sx0 + 0.05, yy, z + 0.025), (sx0 + 0.4, yy + 0.18, z + 0.025 + 0.45 if z < 1.6 else z + 0.3), "RedPaint", 0.02, parent=root)
                w = 0.2
            yy += w + rnd.uniform(0.04, 0.12)
    # --- oil drums, back-left corner of garage
    for i, (x, y) in enumerate(((-3.05, 8.45), (-2.4, 8.5))):
        build_drum(root, f"Drum{i}", (x, y, 0), "BarrelPaint" if i == 0 else "Rust")
    # --- tyre stack near front right
    for i in range(3):
        tyre(root, f"Tyre{i}", (2.95, 1.3, 0.12 + i * 0.235), flat=True)
    tyre(root, "TyreLean", (3.3, 2.3, 0.36), flat=False)
    # --- rolling tool chest
    tc = (-3.42, 4.6)
    box_mm("ToolChest", (tc[0], tc[1], 0.1), (tc[0] + 0.5, tc[1] + 0.75, 1.0), "RedPaint", 0.015, parent=root)
    for i in range(5):
        z = 0.2 + i * 0.16
        box_mm(f"Drawer{i}", (tc[0] + 0.5, tc[1] + 0.04, z), (tc[0] + 0.51, tc[1] + 0.71, z + 0.13), "RedPaint", 0.004, parent=root)
        box_mm(f"DrawerHandle{i}", (tc[0] + 0.51, tc[1] + 0.2, z + 0.1), (tc[0] + 0.53, tc[1] + 0.55, z + 0.115), "Chrome", parent=root)
    for (dx, dy) in ((0.08, 0.08), (0.42, 0.08), (0.08, 0.67), (0.42, 0.67)):
        cyl("Caster", 0.045, 0.03, (tc[0] + dx, tc[1] + dy, 0.045), "Rubber", rot=(0, R(90), 0), seg=14).parent = root
    # --- broom + shovel leaning on front wall
    b = cyl("BroomStick", 0.014, 1.4, (-2.95, 0.25, 0.72), "WoodBeam", rot=(R(-10), 0, 0), seg=8); b.parent = root
    box("BroomHead", (0.3, 0.06, 0.08), (-2.95, 0.12, 0.05), "BlackPlastic", 0.01, parent=root)
    # --- floor stuff: oil pan, rags, extension cord coil
    cyl("OilPan", 0.3, 0.05, (0.4, 3.2, 0.025), "DarkMetal", r2=0.26, seg=28).parent = root
    torus("ExtCord", 0.16, 0.012, (2.6, 6.9, 0.012), "RedPaint", seg=24, sseg=6).parent = root
    # --- bedroom props: nightstand, crate table, chair, wall shelf
    box_mm("Nightstand", (-3.45, 9.25, 0), (-2.95, 9.7, 0.55), "WoodBeam", 0.01, parent=root)
    box_mm("NightstandDrawer", (-2.95, 9.3, 0.38), (-2.94, 9.65, 0.5), "WoodBeam", 0.004, parent=root)
    cyl("Candle", 0.03, 0.12, (-3.2, 9.5, 0.61), "Grunge", seg=12).parent = root
    for i in range(3):
        box_mm(f"Book{i}", (-3.4, 9.35 + i * 0.03, 0.55), (-3.15, 9.37 + i * 0.03, 0.58 + i * 0.02), rnd.choice(["RedPaint", "BarrelPaint", "Cardboard"]), parent=root)
    # crate table and chair
    cx, cy = 1.8, 11.7
    box_mm("CrateTable", (cx - 0.35, cy - 0.3, 0), (cx + 0.35, cy + 0.3, 0.6), "Plywood", 0.01, parent=root)
    for i in range(4):
        box_mm(f"CrateSlat{i}", (cx - 0.36, cy - 0.31, 0.05 + i * 0.14), (cx + 0.36, cy + 0.31, 0.12 + i * 0.14), "WoodBeam", 0.005, parent=root)
    cyl("Mug", 0.04, 0.1, (cx + 0.1, cy, 0.65), "Grunge", seg=16).parent = root
    box_mm("Radio", (cx - 0.25, cy - 0.1, 0.6), (cx - 0.02, cy + 0.08, 0.74), "BlackPlastic", 0.01, parent=root)
    ch = (cx - 0.1, cy - 0.75)
    box_mm("ChairSeat", (ch[0] - 0.22, ch[1] - 0.22, 0.43), (ch[0] + 0.22, ch[1] + 0.22, 0.47), "WoodBeam", 0.006, parent=root)
    for (dx, dy) in ((-0.19, -0.19), (0.19, -0.19), (-0.19, 0.19), (0.19, 0.19)):
        box_mm("ChairLeg", (ch[0] + dx - 0.02, ch[1] + dy - 0.02, 0), (ch[0] + dx + 0.02, ch[1] + dy + 0.02, 0.43), "WoodBeam", parent=root)
    box_mm("ChairBack", (ch[0] - 0.22, ch[1] - 0.24, 0.47), (ch[0] + 0.22, ch[1] - 0.2, 0.9), "WoodBeam", 0.006, parent=root)
    # wall shelf & coat hooks in bedroom (back wall)
    box_mm("WallShelf", (0.3, 12.3, 1.5), (1.4, 12.5, 1.53), "WoodBeam", 0.005, parent=root)
    for i in range(3):
        cyl(f"Jar{i}", 0.045, 0.13, (0.45 + i * 0.3, 12.4, 1.6), "GlassDirty", seg=14).parent = root
    box_mm("Jacket", (-0.2, 12.38, 1.0), (0.35, 12.5, 1.65), "Flannel", 0.04, parent=root)
    box_mm("Rug", (-1.6, 10.0, 0.02), (0.4, 11.6, 0.03), "Flannel", parent=root)


def build_drum(root, name, base, mat):
    x, y, z = base
    d = cyl(name, 0.29, 0.88, (x, y, z + 0.44), mat, seg=32)
    d.parent = root
    for k, zz in enumerate((0.3, 0.6)):
        torus(f"{name}_rib{k}", 0.29, 0.012, (x, y, z + zz), mat, seg=32, sseg=6).parent = root
    torus(f"{name}_rimT", 0.285, 0.015, (x, y, z + 0.875), mat, seg=32, sseg=6).parent = root
    cyl(f"{name}_cap", 0.03, 0.02, (x + 0.15, y, z + 0.89), "DarkMetal", seg=10).parent = root


def tyre(root, name, loc, flat=True, r=0.36, w=0.24):
    rot = (0, 0, 0) if flat else (0, R(90), R(10))
    t = torus(name, r - w * 0.25, w * 0.5, loc, "Rubber", rot=rot, seg=36, sseg=14, parent=root)
    t.scale = (1, 1, 0.95 if flat else 1)
    return t


# ============================================================= garage door ==
# Sectional door 5.0 x 2.6, origin at bottom centre, faces -Y (outside).
def build_garage_door():
    reset()
    root = empty("GarageDoor")
    n = 4; ph = 2.6 / n
    for i in range(n):
        z0 = i * ph
        p = box_mm(f"Panel{i}", (-2.48, -0.03, z0 + 0.004), (2.48, 0.03, z0 + ph - 0.004), "DoorMetal", 0.012, parent=root)
        # embossed raised rectangles on the outside face
        for k in range(8):
            x0 = -2.4 + k * 0.6
            box_mm(f"Emboss{i}_{k}", (x0 + 0.04, -0.045, z0 + 0.1), (x0 + 0.56, -0.03, z0 + ph - 0.1), "DoorMetal", 0.01, parent=root)
        # inside hinges & rollers
        for x in (-2.0, 0.0, 2.0):
            box_mm(f"Hinge{i}_{x}", (x - 0.05, 0.03, z0 + ph - 0.06), (x + 0.05, 0.05, z0 + ph + 0.06), "Steel", parent=root)
        for s in (-1, 1):
            cyl(f"Roller{i}{s}", 0.025, 0.06, (s * 2.53, 0.05, z0 + ph * 0.5), "Steel", rot=(0, R(90), 0), seg=12).parent = root
    box_mm("Handle", (-0.15, -0.08, 0.95), (0.15, -0.05, 1.0), "Chrome", 0.01, parent=root)
    box_mm("LockPlate", (-0.04, -0.06, 1.05), (0.04, -0.045, 1.15), "Chrome", 0.004, parent=root)
    box_mm("BottomSeal", (-2.48, -0.035, 0.0), (2.48, 0.035, 0.03), "Rubber", parent=root)
    finalize_and_export("garage_door.glb")


# =================================================================== truck ==
# Old 70s-style pickup. Origin on ground at the truck's centre, front = -Y.
WHEEL_R = 0.42
WHEEL_FRONT_Y = -1.62
WHEEL_REAR_Y = 1.78
TRACK_X = 0.84


def build_truck():
    reset()
    root = empty("Truck")
    P = "TruckPaint"
    # ladder frame
    for s in (-1, 1):
        box_mm(f"Rail{s}", (s * 0.45 - 0.05, -2.3, 0.36), (s * 0.45 + 0.05, 2.5, 0.5), "DarkMetal", 0.01, parent=root)
    for y in (-2.0, -0.5, 1.0, 2.3):
        box_mm("XMember", (-0.45, y - 0.05, 0.38), (0.45, y + 0.05, 0.48), "DarkMetal", parent=root)
    # axles, springs, diff, exhaust, gas tank, spare
    for y in (WHEEL_FRONT_Y, WHEEL_REAR_Y):
        cyl("Axle", 0.05, 1.6, (0, y, WHEEL_R), "DarkMetal", rot=(0, R(90), 0), seg=12).parent = root
    sphere("Diff", 0.16, (0, WHEEL_REAR_Y, WHEEL_R), "DarkMetal", scale=(1, 1.2, 1)).parent = root
    for s in (-1, 1):
        for y in (WHEEL_FRONT_Y, WHEEL_REAR_Y):
            box_mm("Leaf", (s * 0.45 - 0.04, y - 0.55, WHEEL_R + 0.02), (s * 0.45 + 0.04, y + 0.55, WHEEL_R + 0.08), "DarkMetal", 0.01, parent=root)
    tube("Exhaust", [(0.3, -1.2, 0.35), (0.6, 0.2, 0.3), (0.6, 2.6, 0.3)], 0.035, "Rust", parent=root)
    box_mm("GasTank", (-0.85, 0.25, 0.42), (-0.5, 1.0, 0.75), "DarkMetal", 0.03, parent=root)
    cyl("Spare", 0.36, 0.22, (0, 2.0, 0.28), "Rubber", rot=(0, 0, 0), seg=28).parent = root

    # ---- body
    # front clip: hood, fenders, grille
    hood = box_mm("Hood", (-0.86, -2.42, 1.0), (0.86, -0.95, 1.14), P, 0.05, parent=root, seg=3)
    box_mm("HoodLip", (-0.86, -2.47, 0.9), (0.86, -2.38, 1.12), P, 0.03, parent=root)
    fenders = []
    for s in (-1, 1):
        f = box_mm(f"FenderF{s}", (s * 0.6 if s > 0 else -1.0, -2.45, 0.55), (1.0 if s > 0 else -0.6, -0.95, 1.08), P, 0.05, parent=root, seg=3)
        fenders.append(f)
    box_mm("Radiator", (-0.6, -2.4, 0.55), (0.6, -2.2, 0.98), "DarkMetal", parent=root)
    box_mm("GrilleFrame", (-0.62, -2.5, 0.58), (0.62, -2.42, 1.0), "Chrome", 0.02, parent=root)
    for i in range(6):
        z = 0.63 + i * 0.06
        box_mm(f"GrilleBar{i}", (-0.56, -2.52, z), (0.56, -2.46, z + 0.025), "Chrome", 0.006, parent=root)
    for s in (-1, 1):
        x = s * 0.78
        cyl(f"HeadlightBezel{s}", 0.11, 0.06, (x, -2.47, 0.86), "Chrome", rot=(R(90), 0, 0), seg=28, bev=0.01).parent = root
        sphere(f"Headlight{s}", 0.095, (x, -2.5, 0.86), "Headlight", scale=(1, 0.35, 1)).parent = root
        cyl(f"Indicator{s}", 0.04, 0.03, (s * 0.5, -2.5, 0.53), "Taillight", rot=(R(90), 0, 0), seg=14).parent = root
    empty("HeadlightL", (-0.78, -2.6, 0.86), root)
    empty("HeadlightR", (0.78, -2.6, 0.86), root)
    box_mm("BumperF", (-1.0, -2.68, 0.42), (1.0, -2.52, 0.6), "Chrome", 0.04, parent=root, seg=3)
    box_mm("LicensePlateF", (-0.15, -2.69, 0.44), (0.15, -2.685, 0.58), "Grunge", parent=root)
    # cab
    cab_y0, cab_y1 = -0.95, 0.72
    # hollow lower cab: outer door skins, firewall, back wall
    for s in (-1, 1):
        box_mm(f"CabSide{s}", (0.92 if s > 0 else -0.98, cab_y0, 0.58), (0.98 if s > 0 else -0.92, cab_y1, 1.18), P, 0.025, parent=root)
    box_mm("Firewall", (-0.92, cab_y0, 0.58), (0.92, cab_y0 + 0.06, 1.15), "DarkMetal", parent=root)
    box_mm("CabRearLower", (-0.98, cab_y1 - 0.08, 0.58), (0.98, cab_y1, 1.18), P, 0.02, parent=root)
    box_mm("CabRoof", (-0.93, -0.42, 1.86), (0.93, cab_y1, 1.95), P, 0.05, parent=root, seg=3)
    box_mm("CabBack", (-0.98, cab_y1 - 0.08, 1.18), (0.98, cab_y1, 1.9), P, 0.03, parent=root)
    # pillars
    for s in (-1, 1):
        x = s * 0.92
        a = prism(f"APillar{s}", [(cab_y0 + 0.06, 1.18), (cab_y0 + 0.16, 1.18), (-0.36, 1.9), (-0.46, 1.9)], 0.07, "x", x - 0.035, P, parent=root)
        box_mm(f"BPillar{s}", (x - 0.04, 0.5, 1.18), (x + 0.04, 0.64, 1.9), P, 0.01, parent=root)
        box_mm(f"DoorSeam{s}", (x + s * 0.06 - 0.003, cab_y0 + 0.2, 0.62), (x + s * 0.06 + 0.003, cab_y0 + 0.22, 1.16), "BlackPlastic", parent=root)
        box_mm(f"DoorHandle{s}", (x + s * 0.06 - 0.015, 0.3, 1.08), (x + s * 0.06 + 0.015, 0.45, 1.11), "Chrome", 0.005, parent=root)
        # side mirror
        tube(f"MirrorArm{s}", [(s * 0.98, -0.75, 1.2), (s * 1.13, -0.75, 1.32)], 0.012, "Chrome", parent=root)
        box(f"Mirror{s}", (0.05, 0.14, 0.2), (s * 1.14, -0.75, 1.38), "Chrome", 0.02, parent=root)
    # glass
    ws = prism("Windshield", [(cab_y0 + 0.11, 1.18), (cab_y0 + 0.13, 1.18), (-0.40, 1.88), (-0.42, 1.88)], 1.78, "x", -0.89, "Glass", parent=root)
    for s in (-1, 1):
        prism(f"SideGlass{s}", [(cab_y0 + 0.16, 1.18), (0.5, 1.18), (0.5, 1.86), (-0.4, 1.86)], 0.01, "x", s * 0.93 - 0.005, "Glass", parent=root)
    box_mm("RearGlass", (-0.6, cab_y1 - 0.09, 1.35), (0.6, cab_y1 + 0.005, 1.78), "Glass", parent=root)
    build_truck_interior(root, cab_y0, cab_y1)
    # bed
    bed_y0, bed_y1 = 0.82, 2.62
    box_mm("BedFloor", (-0.9, bed_y0, 0.66), (0.9, bed_y1, 0.72), P, 0.01, parent=root)
    for i in range(6):
        x = -0.75 + i * 0.3
        box_mm(f"BedRib{i}", (x - 0.025, bed_y0, 0.72), (x + 0.025, bed_y1, 0.74), P, 0.005, parent=root)
    box_mm("BedFront", (-0.98, bed_y0 - 0.06, 0.6), (0.98, bed_y0, 1.22), P, 0.02, parent=root)
    rear_fenders = []
    for s in (-1, 1):
        side = box_mm(f"BedSide{s}", (s * 0.9 if s > 0 else -0.98, bed_y0, 0.55), (0.98 if s > 0 else -0.9, bed_y1, 1.22), P, 0.03, parent=root)
        box_mm(f"BedRail{s}", (s * 0.94 - 0.06, bed_y0, 1.2), (s * 0.94 + 0.06, bed_y1, 1.25), P, 0.02, parent=root)
        rear_fenders.append(side)
        box_mm(f"Taillight{s}", (s * 0.93 - 0.05, bed_y1, 0.88), (s * 0.93 + 0.05, bed_y1 + 0.03, 1.12), "Taillight", 0.01, parent=root)
        box_mm(f"MudFlap{s}", (s * 0.85 - 0.12, WHEEL_REAR_Y + 0.55, 0.2), (s * 0.85 + 0.12, WHEEL_REAR_Y + 0.57, 0.55), "Rubber", parent=root)
    empty("TaillightL", (-0.93, bed_y1 + 0.05, 1.0), root)
    empty("TaillightR", (0.93, bed_y1 + 0.05, 1.0), root)
    box_mm("Tailgate", (-0.9, bed_y1, 0.62), (0.9, bed_y1 + 0.06, 1.2), P, 0.02, parent=root)
    box_mm("BumperR", (-0.98, bed_y1 + 0.06, 0.45), (0.98, bed_y1 + 0.2, 0.6), "Chrome", 0.03, parent=root)
    box_mm("LicensePlateR", (-0.15, bed_y1 + 0.06, 0.65), (0.15, bed_y1 + 0.065, 0.8), "Grunge", parent=root)
    # stuff in the bed: old tarp, gas can, toolbox
    box_mm("BedToolbox", (-0.85, bed_y0 + 0.02, 0.74), (0.85, bed_y0 + 0.45, 1.05), "Steel", 0.02, parent=root)
    box_mm("GasCan", (0.35, 2.0, 0.74), (0.6, 2.18, 1.08), "RedPaint", 0.02, parent=root)
    # rocker panels / running boards
    for s in (-1, 1):
        box_mm(f"Rocker{s}", (s * 0.98 - 0.04, -0.95, 0.5), (s * 0.98 + 0.04, 0.82, 0.62), P, 0.02, parent=root)
        rust = box_mm(f"RockerRust{s}", (s * 0.99 - 0.03, -0.6, 0.5), (s * 0.99 + 0.03, 0.2, 0.56), "Rust", parent=root)
    # wheel arch cut-outs
    for y in (WHEEL_FRONT_Y, WHEEL_REAR_Y):
        c = cyl(f"ArchCut{y}", WHEEL_R + 0.08, 2.4, (0, y, WHEEL_R), "Rust", rot=(0, R(90), 0), seg=40)
        tgt = fenders if y == WHEEL_FRONT_Y else rear_fenders
        for f in tgt:
            cut(f, c)
        # dark inner wheel-well roof
        box_mm(f"WellRoof{y}", (-0.98, y - 0.45, WHEEL_R + 0.48), (0.98, y + 0.45, WHEEL_R + 0.52), "Rust", parent=root)
    finalize_and_export("truck_body.glb")


def gauge(root, name, x, z, r, y=-0.598):
    """round instrument: dark dial, tick marks, needle, chrome bezel. Faces the driver (+Y)."""
    cyl(name, r, 0.012, (x, y, z), "GaugeFace", rot=(R(90), 0, 0), seg=28).parent = root
    torus(name + "_bezel", r, 0.007, (x, y + 0.006, z), "Chrome", rot=(R(90), 0, 0), seg=28, sseg=6).parent = root
    for k in range(11):
        a = R(-135 + k * 27)
        tx, tz = math.sin(a) * r * 0.8, math.cos(a) * r * 0.8
        t = box(f"{name}_tick{k}", (0.003, 0.002, r * 0.18), (x + tx, y + 0.007, z + tz), "RoadPaintW", parent=root)
        t.rotation_euler = (0, a, 0)
    n = box(name + "_needle", (0.003, 0.003, r * 0.75), (x, y + 0.009, z), "Taillight", parent=root)
    n.rotation_euler = (0, R(-70), 0)
    n.location = (x + math.sin(R(-70)) * r * 0.37, y + 0.009, z + math.cos(R(-70)) * r * 0.37)


def build_truck_interior(root, cab_y0, cab_y1):
    """Driver sits on the LEFT (+X when facing -Y). Detailed because it is seen while driving."""
    DX = 0.42  # driver centre line
    P = "TruckPaint"
    # floor, transmission hump, mats
    box_mm("Floor", (-0.92, cab_y0, 0.55), (0.92, cab_y1, 0.62), "Rubber", parent=root)
    box_mm("Hump", (-0.16, cab_y0 + 0.05, 0.6), (0.16, 0.05, 0.74), "Rubber", 0.05, parent=root, seg=3)
    for s in (-1, 1):
        box_mm(f"FloorMat{s}", (s * 0.22 if s > 0 else -0.85, -0.8, 0.62), (0.85 if s > 0 else -0.22, -0.1, 0.632), "Carpet", 0.005, parent=root)
    # ---- dashboard
    box_mm("Dash", (-0.9, cab_y0 + 0.06, 0.95), (0.9, -0.6, 1.19), "BlackPlastic", 0.02, parent=root)
    box_mm("DashPad", (-0.9, cab_y0 + 0.04, 1.17), (0.9, -0.57, 1.26), "DashVinyl", 0.035, parent=root, seg=3)
    for i in range(6):
        x = -0.6 + i * 0.24
        box_mm(f"DefrostSlot{i}", (x - 0.08, -0.86, 1.258), (x + 0.08, -0.84, 1.262), "BlackPlastic", parent=root)
    box_mm("KneePanel", (-0.9, -0.74, 0.82), (0.9, -0.62, 0.96), "BlackPlastic", 0.015, parent=root)
    # instrument cluster in front of the driver
    box_mm("ClusterHood", (DX - 0.27, -0.68, 1.2), (DX + 0.27, -0.55, 1.29), "BlackPlastic", 0.03, parent=root, seg=3)
    box_mm("ClusterFace", (DX - 0.25, -0.62, 1.04), (DX + 0.25, -0.603, 1.235), "DarkMetal", 0.005, parent=root)
    gauge(root, "Speedo", DX - 0.09, 1.16, 0.062)
    gauge(root, "Tacho", DX + 0.09, 1.16, 0.062)
    gauge(root, "FuelGauge", DX - 0.2, 1.1, 0.03)
    gauge(root, "TempGauge", DX + 0.2, 1.1, 0.03)
    for i, col in enumerate(("Taillight", "Indicator", "Headlight")):
        sphere(f"WarnLamp{i}", 0.007, (DX - 0.03 + i * 0.03, -0.596, 1.08), col).parent = root
    # centre stack: radio, heater sliders, ashtray, lighter
    box_mm("Radio", (-0.15, -0.62, 1.02), (0.15, -0.598, 1.12), "BlackPlastic", 0.006, parent=root)
    box_mm("RadioTrim", (-0.15, -0.598, 1.105), (0.15, -0.594, 1.115), "Chrome", parent=root)
    box_mm("RadioDial", (-0.07, -0.597, 1.05), (0.07, -0.594, 1.09), "GaugeFace", parent=root)
    box_mm("RadioPointer", (0.01, -0.593, 1.052), (0.014, -0.592, 1.088), "Taillight", parent=root)
    for s in (-1, 1):
        cyl(f"RadioKnob{s}", 0.017, 0.025, (s * 0.11, -0.585, 1.07), "Chrome", rot=(R(90), 0, 0), seg=14, bev=0.003).parent = root
    box_mm("HeaterPanel", (-0.13, -0.62, 0.96), (0.13, -0.598, 1.0), "DarkMetal", 0.004, parent=root)
    for i in range(3):
        box_mm(f"HeaterLever{i}", (-0.08 + i * 0.07, -0.598, 0.972), (-0.06 + i * 0.07, -0.58, 0.99), "Chrome", 0.003, parent=root)
    box_mm("Ashtray", (-0.06, -0.745, 0.9), (0.06, -0.735, 0.94), "Chrome", 0.004, parent=root)
    cyl("Lighter", 0.012, 0.02, (0.12, -0.735, 0.92), "Chrome", rot=(R(90), 0, 0), seg=12).parent = root
    # vents
    for s in (-1, 1):
        vx = s * 0.74
        box_mm(f"Vent{s}", (vx - 0.08, -0.62, 1.06), (vx + 0.08, -0.6, 1.14), "BlackPlastic", 0.008, parent=root)
        for k in range(4):
            box_mm(f"VentSlat{s}_{k}", (vx - 0.07, -0.6, 1.07 + k * 0.018), (vx + 0.07, -0.59, 1.075 + k * 0.018), "DarkMetal", parent=root)
    # glovebox (passenger side)
    box_mm("Glovebox", (-0.62, -0.62, 0.98), (-0.2, -0.598, 1.13), "BlackPlastic", 0.01, parent=root)
    box_mm("GloveboxLatch", (-0.44, -0.598, 1.09), (-0.38, -0.59, 1.11), "Chrome", 0.003, parent=root)
    # ignition with key + keyring
    cyl("Ignition", 0.018, 0.02, (DX + 0.3, -0.6, 1.0), "Chrome", rot=(R(90), 0, 0), seg=14).parent = root
    box("Key", (0.012, 0.04, 0.025), (DX + 0.3, -0.575, 1.0), "Chrome", parent=root)
    torus("KeyRing", 0.018, 0.0025, (DX + 0.3, -0.555, 0.975), "Chrome", rot=(R(10), 0, 0), seg=16, sseg=5).parent = root
    # ---- steering: column, stalk, 3-spoke wheel (on the LEFT)
    cyl("Column", 0.035, 0.42, (DX, -0.56, 1.06), "BlackPlastic", rot=(R(-62), 0, 0), seg=14).parent = root
    cyl("ColumnShroud", 0.055, 0.12, (DX, -0.46, 1.13), "BlackPlastic", rot=(R(-62), 0, 0), seg=16, bev=0.01).parent = root
    tube("TurnStalk", [(DX + 0.04, -0.45, 1.14), (DX + 0.2, -0.43, 1.13)], 0.006, "Chrome", parent=root)
    sphere("TurnStalkTip", 0.012, (DX + 0.2, -0.43, 1.13), "BlackPlastic").parent = root
    sw = empty("SteeringPivot", (DX, -0.38, 1.2), root)
    sw.rotation_euler = (R(-62), 0, 0)
    torus("SteeringWheel", 0.195, 0.019, (0, 0, 0), "BlackPlastic", parent=sw, seg=48, sseg=12)
    for k in range(12):  # finger grips on the rim
        a = 2 * math.pi * k / 12
        sphere(f"RimGrip{k}", 0.021, (math.cos(a) * 0.195, math.sin(a) * 0.195, -0.002), "BlackPlastic", scale=(1, 1, 0.9), parent=sw, seg=10, rings=6)
    cyl("Hub", 0.055, 0.04, (0, 0, 0.02), "BlackPlastic", parent=sw, seg=24, bev=0.01)
    cyl("HornPad", 0.04, 0.012, (0, 0, 0.045), "Chrome", parent=sw, seg=24, bev=0.004)
    for a in (0, 180, 90):
        ar = R(a)
        sp = box(f"Spoke{a}", (0.15, 0.03, 0.012), (math.cos(ar) * 0.11, math.sin(ar) * 0.11, 0.01), "Chrome", 0.004, parent=sw)
        sp.rotation_euler = (0, 0, ar)
    # pedals
    for i, (px, w) in enumerate(((DX - 0.2, 0.08), (DX - 0.03, 0.09), (DX + 0.15, 0.05))):
        tube(f"PedalArm{i}", [(px, -0.74, 0.96), (px, -0.72, 0.76)], 0.008, "DarkMetal", parent=root)
        box(f"Pedal{i}", (w, 0.02, 0.07 if i < 2 else 0.12), (px, -0.71, 0.74), "Rubber", 0.006, parent=root).rotation_euler = (R(-25), 0, 0)
    # floor shifter with boot, handbrake lever
    cyl("ShiftBoot", 0.06, 0.12, (0.02, -0.38, 0.78), "Rubber", r2=0.02, seg=16).parent = root
    tube("Shifter", [(0.02, -0.38, 0.78), (0.06, -0.26, 1.08)], 0.011, "Chrome", parent=root)
    sphere("ShiftKnob", 0.034, (0.065, -0.255, 1.1), "BlackPlastic", seg=16, rings=10).parent = root
    tube("Handbrake", [(DX + 0.3, -0.66, 0.9), (DX + 0.3, -0.56, 0.9)], 0.012, "Steel", parent=root)
    box("HandbrakeGrip", (0.07, 0.03, 0.03), (DX + 0.3, -0.55, 0.9), "BlackPlastic", 0.008, parent=root)
    # ---- bench seat with tuck-and-roll pleats, seat belts
    box_mm("SeatBase", (-0.86, 0.02, 0.6), (0.86, 0.56, 0.84), "SeatFabric", 0.05, parent=root, seg=3)
    for i in range(9):
        x = -0.76 + i * 0.19
        cyl(f"SeatRoll{i}", 0.05, 0.48, (x, 0.28, 0.85), "SeatFabric", rot=(R(90), 0, 0), seg=14).parent = root
    box_mm("SeatBack", (-0.86, 0.5, 0.84), (0.86, 0.64, 1.48), "SeatFabric", 0.05, parent=root, seg=3)
    for i in range(6):
        z = 0.92 + i * 0.1
        c = cyl(f"BackRoll{i}", 0.05, 1.62, (0, 0.5, z), "SeatFabric", rot=(0, R(90), 0), seg=14)
        c.parent = root
    for s in (-1, 1):
        tube(f"Belt{s}", [(s * 0.88, 0.58, 1.62), (s * 0.84, 0.46, 1.2), (s * 0.82, 0.4, 0.9)], 0.009, "Tape", parent=root, seg=6)
        box(f"BeltBuckle{s}", (0.04, 0.012, 0.06), (s * 0.82, 0.4, 0.88), "Chrome", 0.004, parent=root)
    # ---- inner door panels: vinyl trim, armrest, pull, window crank, lock knob
    for s in (-1, 1):
        xi = s * 0.9
        box_mm(f"DoorTrim{s}", (xi - 0.02, cab_y0 + 0.22, 0.64), (xi + 0.02, 0.48, 1.16), "SeatFabric", 0.01, parent=root)
        box_mm(f"DoorTrimStrip{s}", (xi - 0.025, cab_y0 + 0.22, 0.98), (xi + 0.025, 0.48, 1.0), "Chrome", parent=root)
        box_mm(f"Armrest{s}", (xi - s * 0.09 - 0.03, -0.35, 0.92), (xi - s * 0.02 + 0.03, 0.12, 0.98), "SeatFabric", 0.02, parent=root)
        box_mm(f"WindowSill{s}", (xi - 0.04, cab_y0 + 0.16, 1.15), (xi + 0.06, 0.5, 1.2), "BlackPlastic", 0.01, parent=root)
        crank = (xi - s * 0.03, 0.15, 1.06)
        cyl(f"CrankHub{s}", 0.02, 0.03, crank, "Chrome", rot=(0, R(90), 0), seg=12).parent = root
        tube(f"CrankArm{s}", [crank, (crank[0] - s * 0.03, 0.22, 1.1)], 0.007, "Chrome", parent=root)
        cyl(f"CrankKnob{s}", 0.012, 0.04, (crank[0] - s * 0.05, 0.22, 1.1), "BlackPlastic", rot=(0, R(90), 0), seg=10).parent = root
        box_mm(f"DoorPull{s}", (xi - s * 0.05 - 0.015, -0.55, 1.04), (xi - s * 0.02 + 0.015, -0.42, 1.07), "Chrome", 0.006, parent=root)
        cyl(f"LockKnob{s}", 0.008, 0.05, (xi, 0.38, 1.22), "Chrome", seg=8).parent = root
    # ---- headliner, visors, dome light, mirror + air freshener
    box_mm("Headliner", (-0.9, -0.42, 1.82), (0.9, cab_y1 - 0.08, 1.86), "Headliner", 0.01, parent=root)
    for s in (-1, 1):
        v = box(f"SunVisor{s}", (0.42, 0.15, 0.02), (s * 0.43, -0.3, 1.8), "Headliner", 0.01, parent=root)  # folded up flat
        v.rotation_euler = (R(6), 0, 0)
        cyl(f"VisorRod{s}", 0.006, 0.42, (s * 0.43, -0.35, 1.815), "Chrome", rot=(0, R(90), 0), seg=8).parent = root
    box_mm("Receipt", (0.3, -0.36, 1.785), (0.4, -0.26, 1.79), "Grunge", parent=root)
    box_mm("DomeLight", (-0.08, 0.15, 1.8), (0.08, 0.3, 1.825), "Grunge", 0.008, parent=root)
    tube("MirrorStem", [(0.0, -0.4, 1.83), (0.0, -0.43, 1.76)], 0.008, "Chrome", parent=root)
    box_mm("RearView", (-0.13, -0.45, 1.7), (0.13, -0.42, 1.77), "BlackPlastic", 0.01, parent=root)
    box_mm("RearViewGlass", (-0.12, -0.42, 1.705), (0.12, -0.418, 1.765), "Chrome", parent=root)
    tube("FreshenerString", [(0.0, -0.43, 1.7), (0.0, -0.43, 1.6)], 0.0015, "Grunge", parent=root, seg=4)
    prism("Freshener", [(-0.03, 1.5), (0.03, 1.5), (0.0, 1.6)], 0.004, "y", -0.432, "PineNeedles", parent=root)
    # ---- clutter: map on the dash, flashlight + papers on the bench, coffee can
    m = box("DashMap", (0.3, 0.2, 0.006), (-0.55, -0.72, 1.265), "Cardboard", parent=root)
    m.rotation_euler = (0, 0, R(12))
    cyl("Flashlight", 0.02, 0.22, (-0.4, 0.25, 0.91), "BlackPlastic", rot=(0, R(90), R(25)), seg=12).parent = root
    box("Papers", (0.22, 0.28, 0.01), (-0.15, 0.25, 0.905), "Grunge", parent=root).rotation_euler = (0, 0, R(-8))
    cyl("CoffeeCan", 0.05, 0.12, (-0.55, -0.4, 0.69), "RedPaint", seg=16).parent = root
    # ---- outside bits visible from the seat: cowl grille, wipers, hood crease
    box_mm("Cowl", (-0.86, -0.99, 1.14), (0.86, -0.9, 1.19), "DarkMetal", 0.01, parent=root)
    for i in range(14):
        x = -0.78 + i * 0.12
        box_mm(f"CowlSlot{i}", (x - 0.04, -0.97, 1.19), (x + 0.04, -0.93, 1.195), "BlackPlastic", parent=root)
    for s in (-1, 1):
        w = box(f"Wiper{s}", (0.5, 0.012, 0.012), (s * 0.3 - 0.08, -0.9, 1.215), "BlackPlastic", parent=root)
        w.rotation_euler = (R(-30), 0, R(4))
        tube(f"WiperArm{s}", [(s * 0.3 - 0.3, -0.95, 1.2), (s * 0.3 + 0.1, -0.9, 1.22)], 0.006, "BlackPlastic", parent=root, seg=6)
    box_mm("HoodCrease", (-0.02, -2.4, 1.135), (0.02, -0.98, 1.15), P, 0.008, parent=root)


def build_truck_wheel():
    reset()
    root = empty("Wheel")
    r = WHEEL_R; w = 0.26
    # tyre with tread blocks; axis along X
    t = torus("Tyre", r - 0.11, 0.115, (0, 0, 0), "Rubber", rot=(0, R(90), 0), seg=48, sseg=16, parent=root)
    t.scale = (1.0, 1.0, 1.15)
    for i in range(28):
        a = 2 * math.pi * i / 28
        tb = box(f"Tread{i}", (w * 0.9, 0.06, 0.025), (0, math.cos(a) * (r - 0.005), math.sin(a) * (r - 0.005)), "Rubber", parent=root)
        tb.rotation_euler = (a + math.pi / 2, 0, 0)
    cyl("Rim", 0.24, 0.2, (0, 0, 0), "Steel", rot=(0, R(90), 0), seg=36, bev=0.01).parent = root
    cyl("RimDish", 0.2, 0.22, (0, 0, 0), "BarrelPaint", rot=(0, R(90), 0), seg=36).parent = root
    cyl("HubCap", 0.09, 0.26, (0, 0, 0), "Chrome", rot=(0, R(90), 0), seg=24, bev=0.01).parent = root
    for i in range(5):
        a = 2 * math.pi * i / 5
        cyl(f"Lug{i}", 0.012, 0.28, (0, math.cos(a) * 0.13, math.sin(a) * 0.13), "Chrome", rot=(0, R(90), 0), seg=8).parent = root
    finalize_and_export("truck_wheel.glb")


# =============================================================== generator ==
# Open-frame portable generator, ~0.95 x 0.62 x 0.7. Origin floor centre, front = -Y.
def build_generator():
    reset()
    root = empty("Generator")
    hx, hy, top = 0.46, 0.3, 0.68
    # tube frame
    for sx in (-1, 1):
        tube(f"FrameSide{sx}", [(sx * hx, -hy, 0.03), (sx * hx, -hy, top), (sx * hx, hy, top), (sx * hx, hy, 0.03), (sx * hx, -hy, 0.03)], 0.016, "DarkMetal", parent=root)
    for y in (-hy, hy):
        tube(f"FrameX{y}", [(-hx, y, 0.03), (hx, y, 0.03)], 0.016, "DarkMetal", parent=root)
    tube("Handle", [(-hx, -hy, top), (-hx - 0.12, -hy, top + 0.05), (-hx - 0.12, hy, top + 0.05), (-hx, hy, top)], 0.016, "DarkMetal", parent=root)
    for (x, y) in ((-hx + 0.05, -hy + 0.05), (hx - 0.05, -hy + 0.05), (-hx + 0.05, hy - 0.05), (hx - 0.05, hy - 0.05)):
        cyl("Foot", 0.035, 0.03, (x, y, 0.015), "Rubber", seg=12).parent = root
    # fuel tank
    box_mm("Tank", (-0.4, -0.25, 0.46), (0.4, 0.25, 0.65), "GenPaint", 0.05, parent=root, seg=3)
    cyl("FuelCap", 0.05, 0.04, (0.15, 0.05, 0.665), "BlackPlastic", seg=20, bev=0.005).parent = root
    cyl("FuelGauge", 0.035, 0.02, (-0.2, 0.0, 0.655), "Chrome", seg=20).parent = root
    # engine block + cylinder head + recoil starter
    box_mm("Engine", (-0.38, -0.18, 0.06), (0.02, 0.2, 0.42), "DarkMetal", 0.02, parent=root)
    for i in range(6):
        box_mm(f"Fin{i}", (-0.3, -0.12 + i * 0.05, 0.3), (-0.08, -0.105 + i * 0.05, 0.45), "DarkMetal", parent=root)
    cyl("Recoil", 0.12, 0.06, (-0.4, 0.02, 0.24), "GenPaint", rot=(0, R(90), 0), seg=28, bev=0.01).parent = root
    box("PullHandle", (0.03, 0.1, 0.03), (-0.45, 0.02, 0.24), "BlackPlastic", 0.008, parent=root)
    box_mm("AirFilter", (-0.36, -0.28, 0.18), (-0.12, -0.18, 0.38), "BlackPlastic", 0.02, parent=root)
    # alternator
    cyl("Alternator", 0.15, 0.32, (0.22, 0.02, 0.24), "GenPaint", rot=(0, R(90), 0), seg=32, bev=0.015).parent = root
    for i in range(8):
        a = 2 * math.pi * i / 8
        box(f"Vent{i}", (0.2, 0.015, 0.01), (0.26, 0.02 + math.cos(a) * 0.15, 0.24 + math.sin(a) * 0.15), "DarkMetal", parent=root).rotation_euler = (a, 0, 0)
    # muffler
    cyl("Muffler", 0.07, 0.26, (-0.15, 0.25, 0.3), "Rust", rot=(0, R(90), 0), seg=20, bev=0.01).parent = root
    box_mm("HeatShield", (-0.3, 0.27, 0.22), (0.0, 0.29, 0.38), "Steel", 0.005, parent=root)
    # control panel on the front
    box_mm("Panel", (0.05, -0.3, 0.08), (0.42, -0.26, 0.42), "BlackPlastic", 0.01, parent=root)
    for i, x in enumerate((0.12, 0.24)):
        box_mm(f"Outlet{i}", (x - 0.04, -0.32, 0.12), (x + 0.04, -0.3, 0.2), "Grunge", 0.005, parent=root)
    cyl("VoltMeter", 0.045, 0.02, (0.3, -0.31, 0.33), "Chrome", rot=(R(90), 0, 0), seg=20).parent = root
    box_mm("Breaker", (0.36, -0.32, 0.14), (0.4, -0.3, 0.2), "BlackPlastic", parent=root)
    box_mm("Switch", (0.12, -0.33, 0.28), (0.18, -0.3, 0.36), "RedPaint", 0.005, parent=root)
    sphere("Indicator", 0.016, (0.24, -0.31, 0.32), "Indicator").parent = root
    # battery bay on the right side, with cables
    box_mm("BatteryBay", (0.32, -0.18, 0.42), (0.46, 0.18, 0.46), "Steel", parent=root)
    tube("CableRed", [(0.3, -0.2, 0.2), (0.5, -0.2, 0.25), (0.55, 0.0, 0.1)], 0.01, "RedPaint", parent=root, seg=6)
    tube("CableBlack", [(0.3, -0.15, 0.18), (0.52, -0.1, 0.2), (0.6, 0.1, 0.05)], 0.01, "BlackPlastic", parent=root, seg=6)
    finalize_and_export("generator.glb")


# ================================================================= battery ==
def build_battery():
    reset()
    root = empty("Battery")
    box_mm("Case", (-0.14, -0.09, 0), (0.14, 0.09, 0.18), "BatteryPlastic", 0.01, parent=root)
    box_mm("Lid", (-0.145, -0.095, 0.17), (0.145, 0.095, 0.2), "BatteryPlastic", 0.008, parent=root)
    box_mm("Label", (-0.1, -0.096, 0.06), (0.1, -0.094, 0.13), "GenPaint", parent=root)
    cyl("TermPos", 0.013, 0.03, (0.1, 0.0, 0.215), "Copper", seg=12).parent = root
    cyl("TermNeg", 0.013, 0.03, (-0.1, 0.0, 0.215), "Steel", seg=12).parent = root
    cyl("CapPos", 0.018, 0.008, (0.1, 0.0, 0.203), "RedPaint", seg=12).parent = root
    tube("Strap", [(-0.13, 0, 0.2), (-0.08, 0, 0.27), (0.08, 0, 0.27), (0.13, 0, 0.2)], 0.008, "BlackPlastic", parent=root)
    finalize_and_export("battery.glb")


# ===================================================================== bed ==
# Single bed, 1.0 x 2.0, head at +Y. Origin floor centre.
def build_bed():
    reset()
    root = empty("Bed")
    # frame (old wooden)
    box_mm("RailL", (-0.52, -1.0, 0.18), (-0.46, 1.0, 0.36), "WoodBeam", 0.01, parent=root)
    box_mm("RailR", (0.46, -1.0, 0.18), (0.52, 1.0, 0.36), "WoodBeam", 0.01, parent=root)
    for (x, y, h) in ((-0.5, -1.0, 0.55), (0.5, -1.0, 0.55), (-0.5, 1.0, 1.0), (0.5, 1.0, 1.0)):
        box_mm("Post", (x - 0.04, y - 0.04, 0), (x + 0.04, y + 0.04, h), "WoodBeam", 0.012, parent=root)
    box_mm("Headboard", (-0.48, 0.97, 0.45), (0.48, 1.02, 0.92), "WoodBeam", 0.012, parent=root)
    box_mm("Footboard", (-0.48, -1.02, 0.3), (0.48, -0.97, 0.5), "WoodBeam", 0.012, parent=root)
    box_mm("Slats", (-0.46, -0.96, 0.28), (0.46, 0.96, 0.3), "Plywood", parent=root)
    # mattress: soft, bevelled, slightly sagging
    m = box_mm("Mattress", (-0.45, -0.95, 0.3), (0.45, 0.95, 0.5), "Mattress", 0.06, parent=root, seg=4)
    # pillow
    p = box("Pillow", (0.6, 0.35, 0.12), (0, 0.72, 0.56), "Mattress", 0.05, parent=root, seg=4)
    p.rotation_euler = (R(-8), 0, R(4))
    # rumpled flannel blanket (subdivided sheet, draped with noise)
    bm = new_bm()
    bmesh.ops.create_grid(bm, x_segments=24, y_segments=30, size=0.5, calc_uvs=True)
    bmesh.ops.scale(bm, vec=(1.2, 1.35, 1), verts=bm.verts)
    o = link("Blanket", bm, "Flannel", root, loc=(0.02, -0.28, 0.0))
    from mathutils import noise
    for v in o.data.vertices:
        x, y = v.co.x, v.co.y
        ax = abs(x)
        z = 0.515
        if ax > 0.46:  # hang over the sides
            z = 0.515 - (ax - 0.46) * 3.0
            v.co.x = math.copysign(0.47 + 0.02 * noise.noise((x * 3, y * 3, 1)), x)
        if y < -0.66:  # over the foot
            z = min(z, 0.515 - (-0.66 - y) * 2.5)
            v.co.y = max(y, -0.68)
        v.co.z = z + 0.03 * noise.noise((x * 4, y * 4, 0.3)) + 0.015 * noise.noise((x * 12, y * 12, 3))
    if True:
        # fold at the top edge
        for v in o.data.vertices:
            if v.co.y > 0.3:
                v.co.z += 0.02
    sol = o.modifiers.new("Thick", "SOLIDIFY"); sol.thickness = 0.02
    sd = o.modifiers.new("Sub", "SUBSURF"); sd.levels = 1
    finalize_and_export("bed.glb")


# ================================================================== zombie ==
# Hierarchical, joint-pivoted parts so the game can animate them procedurally.
def build_zombie():
    reset()
    root = empty("Zombie")
    hips = skin_limb("Hips", [(0, 0, -0.08), (0, 0, 0.04), (0, 0, 0.16)], [(0.15, 0.11), (0.17, 0.12), (0.155, 0.105)], "Denim", root, (0, 0, 0.95))
    spine = skin_limb("Spine", [(0, 0, -0.1), (0, 0, 0.02), (0, -0.01, 0.2), (0, 0.0, 0.36), (0, 0.01, 0.46)],
                      [(0.15, 0.1), (0.155, 0.105), (0.17, 0.11), (0.19, 0.115), (0.12, 0.08)], "ZombieShirt", hips, (0, 0, 0.1))
    spine.rotation_euler = (R(-14), 0, 0)  # hunched forward
    neck = skin_limb("Neck", [(0, 0, -0.06), (0, -0.02, 0.12)], [0.06, 0.05], "ZombieSkin", spine, (0, 0.0, 0.44))
    head = empty("Head", (0, -0.02, 0.1), neck)
    skull = sphere("Skull", 0.11, (0, 0.0, 0.11), "ZombieSkin", scale=(0.9, 1.05, 1.15), parent=head, seg=32, rings=20)
    noise_displace(skull, 0.008, 0.05, 3)
    jaw = sphere("Jaw", 0.075, (0, -0.04, 0.03), "ZombieSkin", scale=(1, 1.1, 0.7), parent=head)
    sphere("Nose", 0.02, (0, -0.105, 0.1), "ZombieSkin", scale=(0.8, 1, 1.2), parent=head)
    for s in (-1, 1):
        sphere(f"Eye{s}", 0.018, (s * 0.038, -0.09, 0.13), "Eye", parent=head)
        sphere(f"Ear{s}", 0.025, (s * 0.1, 0.0, 0.11), "ZombieSkin", scale=(0.4, 1, 1.3), parent=head)
        sphere(f"Brow{s}", 0.03, (s * 0.04, -0.085, 0.155), "ZombieSkin", scale=(1.3, 0.6, 0.5), parent=head)
    box("Mouth", (0.06, 0.02, 0.012), (0, -0.095, 0.05), "Blood", parent=head)
    hair = sphere("Hair", 0.112, (0.01, 0.015, 0.15), "Hair", scale=(0.92, 1.05, 0.95), parent=head, seg=24, rings=14)
    # strip the front/lower part of the hair cap so it reads as patchy hair
    bm = bmesh.new(); bm.from_mesh(hair.data)
    kill = [v for v in bm.verts if v.co.z < -0.01 or (v.co.y < -0.06 and v.co.z < 0.07)]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(hair.data); bm.free()
    noise_displace(hair, 0.012, 0.03, 9)
    for s, nm in ((-1, "L"), (1, "R")):
        sh = skin_limb(f"Arm{nm}", [(-s * 0.03, 0, 0.04), (0, 0, 0.0), (s * 0.02, 0, -0.31)], [(0.07, 0.065), (0.068, 0.062), (0.05, 0.048)], "ZombieShirt", spine, (s * 0.2, 0.0, 0.38))
        fa = skin_limb(f"Forearm{nm}", [(0, 0, 0.04), (0, 0, -0.27)], [0.046, 0.034], "ZombieSkin", sh, (s * 0.02, 0, -0.29))
        hand = skin_limb(f"Hand{nm}", [(0, 0, 0.03), (0, -0.01, -0.09), (0, -0.02, -0.15)], [(0.036, 0.018), (0.04, 0.015), (0.03, 0.012)], "ZombieSkin", fa, (0, 0, -0.26))
        th = skin_limb(f"Leg{nm}", [(0, 0, 0.1), (0, 0, -0.46)], [(0.095, 0.095), (0.062, 0.062)], "Denim", hips, (s * 0.1, 0, 0.02))
        sn = skin_limb(f"Shin{nm}", [(0, 0, 0.06), (0, 0.01, -0.43)], [0.062, 0.045], "Denim", th, (0, 0, -0.44))
        ft = skin_limb(f"Foot{nm}", [(0, 0.03, 0.02), (0, -0.05, -0.04), (0, -0.14, -0.05)], [(0.045, 0.04), (0.05, 0.035), (0.045, 0.025)], "Rubber", sn, (0, 0, -0.43))
        # torn sleeve cuff
        torus(f"Cuff{nm}", 0.05, 0.012, (0, 0, -0.27), "ZombieShirt", parent=sh, seg=16, sseg=6)
    finalize_and_export("zombie.glb")


# ============================================================= view model ==
# First-person lumberjack arm holding a baseball bat.
# Frame (after the game mirrors it): origin = camera, -Y forward, +X right, +Z up, +Y toward the camera.
# Pose: right hand low in the bottom-right corner, fist wrapped round the handle,
# bat rising up and leaning in toward the centre of the screen.
def build_viewmodel():
    reset()
    root = empty("ViewModel")
    G = Vector((0.23, -0.46, -0.25))                      # where the fist grips the handle
    d = Vector((-0.42, -0.2, 1.0)).normalized()           # bat axis: up, in toward centre, a bit forward
    xg = Vector((0, 1, 0)).cross(d).normalized()          # grip-frame X: out to the right
    yg = d.cross(xg).normalized()                         # grip-frame Y: toward the camera
    grip = empty("Grip", (0, 0, 0), root)
    m = Matrix((xg, yg, d)).transposed().to_4x4()
    m.translation = G
    grip.matrix_world = m

    def gp(x, y, z):  # grip-frame point -> camera frame
        return m @ Vector((x, y, z))

    # ---- bat along grip Z (handle at the fist, knob just below it)
    skin_limb("BatBarrel", [(0, 0, -0.085), (0, 0, 0.1), (0, 0, 0.34), (0, 0, 0.6), (0, 0, 0.74), (0, 0, 0.78)],
              [0.0165, 0.0175, 0.022, 0.033, 0.036, 0.03], "BatWood", grip)
    cyl("BatTape", 0.019, 0.2, (0, 0, 0.02), "Tape", parent=grip, seg=20)
    for k in range(6):
        torus(f"TapeWrap{k}", 0.0192, 0.0018, (0, 0, -0.06 + k * 0.034), "Tape", rot=(R(8), 0, 0), parent=grip, seg=20, sseg=4)
    cyl("BatKnob", 0.025, 0.018, (0, 0, -0.092), "BatWood", parent=grip, seg=20, bev=0.006)

    # ---- fist wrapped round the handle (palm on the outer/right side, fingers curl toward the camera)
    rb = 0.019                                            # handle radius under the hand
    skin_limb("Palm", [(0.035, -0.008, -0.035), (0.038, -0.006, 0.02), (0.034, -0.004, 0.07)],
              [(0.022, 0.034), (0.024, 0.036), (0.02, 0.03)], "SkinHuman", grip)
    fingers = [(0.062, 0.0105, 1.0), (0.04, 0.0112, 1.0), (0.018, 0.011, 0.97), (-0.004, 0.0098, 0.9)]
    for i, (z, fr, ln) in enumerate(fingers):
        rr = rb + fr
        pts = []
        for a in (5, 55, 105, 150, 185 * ln):
            ar = R(a)
            pts.append((math.cos(ar) * rr, math.sin(ar) * rr, z - 0.004 * (a / 90.0)))
        skin_limb(f"Finger{i}", pts, [fr * 1.15, fr * 1.05, fr, fr * 0.95, fr * 0.85], "SkinHuman", grip, subdiv=2)
        # knuckle bump on the back of the hand
        sphere(f"Knuckle{i}", fr * 1.25, (math.cos(R(15)) * (rr + 0.004), math.sin(R(15)) * rr, z), "SkinHuman", parent=grip, seg=12, rings=8)
    # thumb goes round the far side and rests over the index finger
    tr = rb + 0.012
    skin_limb("Thumb", [(0.04, -0.03, 0.03), (math.cos(R(-40)) * tr, math.sin(R(-40)) * tr, 0.06),
                        (math.cos(R(-100)) * tr, math.sin(R(-100)) * tr, 0.075), (math.cos(R(-150)) * tr, math.sin(R(-150)) * tr, 0.078)],
              [0.016, 0.014, 0.012, 0.0105], "SkinHuman", grip)

    # ---- wrist + chunky forearm in a rolled-up flannel sleeve, running to the bottom-right corner
    wrist = gp(0.045, 0.0, -0.05)
    elbow = Vector((0.5, -0.12, -0.78))
    fwd = (elbow - wrist).normalized()
    skin_limb("Wrist", [tuple(gp(0.036, -0.006, -0.02)), tuple(wrist), tuple(wrist + fwd * 0.08)], [0.03, 0.036, 0.042], "SkinHuman", root)
    skin_limb("Forearm", [tuple(wrist + fwd * 0.06), tuple(wrist + fwd * 0.16)], [0.043, 0.048], "SkinHuman", root)
    cuff_at = wrist + fwd * 0.17
    skin_limb("Sleeve", [tuple(cuff_at), tuple(elbow)], [0.062, 0.075], "Flannel", root)
    cuff = torus("Cuff", 0.06, 0.017, tuple(cuff_at), "Flannel", parent=root, seg=24, sseg=8)
    cuff.rotation_euler = fwd.to_track_quat("Z", "Y").to_euler()
    # a few dark arm hairs to sell the lumberjack
    rnd = random.Random(5)
    for k in range(18):
        t = rnd.uniform(0.07, 0.16)
        p = wrist + fwd * t
        side = fwd.cross(Vector((0, 0, 1))).normalized()
        up = side.cross(fwd).normalized()
        ang = rnd.uniform(-1.2, 1.2)
        base = p + (side * math.sin(ang) + up * math.cos(ang)) * 0.045
        tip = base + fwd * 0.012 + up * 0.004
        tube(f"Hair{k}", [tuple(base), tuple(tip)], 0.0007, "Hair", parent=root, seg=3)
    finalize_and_export("viewmodel.glb")


# ================================================================ outdoors ==
def build_trees():
    reset()
    for k in range(3):
        root = empty(f"Pine{k}")
        root.location = (k * 10, 0, 0)
        rnd = random.Random(100 + k)
        h = 8 + k * 2.5
        trunk = cyl(f"Trunk{k}", 0.22 + k * 0.04, h * 0.95, (0, 0, h * 0.475), "Bark", r2=0.05, seg=16, parent=root)
        noise_displace(trunk, 0.03, 0.3, k)
        layers = 13 + k * 2
        from mathutils import noise as mnoise
        for i in range(layers):
            t = i / (layers - 1)
            z = h * (0.18 + 0.8 * t) + rnd.uniform(-0.15, 0.15)
            r = (1 - t) ** 0.9 * (2.4 + k * 0.4) + 0.3
            c = cyl(f"Bough{k}_{i}", r, h * 0.13, (rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), z), "PineNeedles", r2=0.06, seg=22, parent=root)
            c.rotation_euler = (rnd.uniform(-0.1, 0.1), rnd.uniform(-0.1, 0.1), rnd.uniform(0, 6))
            # ragged, drooping branch tips instead of a clean cone
            for v in c.data.vertices:
                d = math.hypot(v.co.x, v.co.y)
                if d > r * 0.5:
                    ang = math.atan2(v.co.y, v.co.x)
                    spike = 0.65 + 0.55 * abs(math.sin(ang * rnd.choice((5, 6, 7)) + i))
                    j = 1.0 + 0.25 * mnoise.noise((v.co.x * 1.7, v.co.y * 1.7, i * 3.1))
                    v.co.x *= spike * j
                    v.co.y *= spike * j
                    v.co.z -= 0.35 * spike * (d / max(r, 0.01)) + rnd.uniform(0, 0.15)
            noise_displace(c, 0.12, 0.4, k * 31 + i)
    finalize_and_export("trees.glb")


def build_outdoor_props():
    reset()
    # utility pole with transformer, origin at base
    pole = empty("UtilityPole")
    cyl("Pole", 0.14, 9.0, (0, 0, 4.5), "WoodBeam", r2=0.11, seg=14, parent=pole)
    box("CrossArm", (2.2, 0.1, 0.12), (0, 0, 8.4), "WoodBeam", 0.01, parent=pole)
    for x in (-0.9, 0.0, 0.9):
        cyl(f"Insulator{x}", 0.04, 0.12, (x, 0, 8.52), "Grunge", seg=10, parent=pole)
    cyl("Transformer", 0.25, 0.7, (0, 0.3, 7.4), "Steel", seg=20, parent=pole, bev=0.02)
    # wooden fence segment (3m), origin at left post base
    fence = empty("Fence")
    fence.location = (5, 0, 0)
    for i in range(2):
        box_mm(f"FencePost{i}", (i * 3.0 - 0.06, -0.06, 0), (i * 3.0 + 0.06, 0.06, 1.3), "WoodBeam", 0.01, parent=fence)
    for z in (0.35, 0.8, 1.2):
        r = box_mm(f"FenceRail{z}", (0, -0.02, z), (3.0, 0.02, z + 0.12), "WoodBeam", 0.006, parent=fence)
    # mailbox
    mb = empty("Mailbox")
    mb.location = (10, 0, 0)
    box_mm("MailPost", (-0.05, -0.05, 0), (0.05, 0.05, 1.05), "WoodBeam", 0.008, parent=mb)
    bx = box_mm("MailBody", (-0.12, -0.25, 1.05), (0.12, 0.25, 1.25), "Steel", 0.02, parent=mb)
    cyl("MailTop", 0.12, 0.5, (0, 0, 1.25), "Steel", rot=(R(90), 0, 0), seg=20, parent=mb)
    box_mm("MailFlag", (0.12, 0.0, 1.2), (0.13, 0.05, 1.42), "RedPaint", parent=mb)
    # abandoned car wreck (rusted sedan silhouette), origin centre
    car = empty("Wreck")
    car.location = (20, 0, 0)
    box_mm("WreckBody", (-0.9, -2.3, 0.3), (0.9, 2.3, 0.95), "Rust", 0.08, parent=car, seg=3)
    box_mm("WreckCabin", (-0.8, -0.8, 0.95), (0.8, 1.0, 1.42), "Rust", 0.1, parent=car, seg=3)
    for (x, y) in ((-0.8, -1.4), (0.8, -1.4), (-0.8, 1.5), (0.8, 1.5)):
        cyl("WreckWheel", 0.3, 0.2, (x, y, 0.22), "Rubber", rot=(0, R(90), 0), seg=20, parent=car)
    finalize_and_export("outdoor_props.glb")


# ==================================================================== main ==
BUILDERS = [
    ("garage", build_garage), ("garage_door", build_garage_door), ("truck", build_truck),
    ("truck_wheel", build_truck_wheel), ("generator", build_generator), ("battery", build_battery),
    ("bed", build_bed), ("zombie", build_zombie), ("viewmodel", build_viewmodel),
    ("trees", build_trees), ("outdoor_props", build_outdoor_props),
]
for nm, fn in BUILDERS:
    if want(nm):
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            print("FAILED", nm, e)
print("ASSETS DONE")
