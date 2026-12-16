# 100 DAYS - procedural PBR texture generator (run inside Blender, uses numpy).
# blender --background --factory-startup --python textures.py -- <out_dir> [size]
# Produces tileable <Name>_albedo.png, <Name>_normal.png (OpenGL), <Name>_orm.png
# (R = ambient occlusion, G = roughness, B = metallic) for every material.
import bpy, sys, os
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
N = int(argv[1]) if len(argv) > 1 else 1024
os.makedirs(OUT, exist_ok=True)

u = (np.arange(N, dtype=np.float32) + 0.5) / N
UU, VV = np.meshgrid(u, u)  # UU varies along columns (x), VV along rows (y)


# ---------------------------------------------------------------- noise ---
def vnoise(cx, cy, seed):
    cx, cy = max(1, int(cx)), max(1, int(cy))
    g = np.random.default_rng(seed).random((cy, cx)).astype(np.float32)
    xs = np.arange(N) * cx / N
    ys = np.arange(N) * cy / N
    x0 = np.floor(xs).astype(int) % cx; fx = (xs - np.floor(xs)).astype(np.float32); x1 = (x0 + 1) % cx
    y0 = np.floor(ys).astype(int) % cy; fy = (ys - np.floor(ys)).astype(np.float32); y1 = (y0 + 1) % cy
    sx = (fx * fx * (3 - 2 * fx))[None, :]
    sy = (fy * fy * (3 - 2 * fy))[:, None]
    a = g[np.ix_(y0, x0)]; b = g[np.ix_(y0, x1)]; c = g[np.ix_(y1, x0)]; d = g[np.ix_(y1, x1)]
    return (a * (1 - sx) + b * sx) * (1 - sy) + (c * (1 - sx) + d * sx) * sy


def fbm(c, octaves=5, seed=0, pers=0.5, cy=None):
    cy = c if cy is None else cy
    t = np.zeros((N, N), np.float32); amp = 1.0; norm = 0.0
    for o in range(octaves):
        f = 2 ** o
        if c * f > N or cy * f > N:
            break
        t += amp * vnoise(c * f, cy * f, seed * 97 + o * 13 + 1)
        norm += amp; amp *= pers
    t /= norm
    # stretch contrast back to roughly 0..1
    return np.clip((t - 0.5) * 1.8 + 0.5, 0, 1)


def ridged(c, octaves=5, seed=0, cy=None):
    return 1.0 - np.abs(fbm(c, octaves, seed, 0.5, cy) * 2 - 1)


def ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def col(c):
    return np.array(c, np.float32)


def mix(a, b, t):
    a = col(a) if not isinstance(a, np.ndarray) or a.ndim == 1 else a
    b = col(b) if not isinstance(b, np.ndarray) or b.ndim == 1 else b
    t = np.clip(t, 0, 1)[..., None]
    return a * (1 - t) + b * t


def full(c):
    return np.broadcast_to(col(c), (N, N, 3)).copy()


def frac(x):
    return x - np.floor(x)


def block_rand(ix, iy, seed):
    # stable per-cell random values (works with arrays of ints)
    h = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (seed * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h & 0xFFFF) / 65535.0).astype(np.float32)


# ---------------------------------------------------------------- output ---
def save_img(name, arr, noncolor):
    h, w = arr.shape[:2]
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = np.clip(arr, 0, 1)
    img = bpy.data.images.new(name, w, h, alpha=False)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.flipud(rgba).ravel())
    img.filepath_raw = os.path.join(OUT, name + ".png")
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def normal_from_height(h, strength):
    k = strength * N / 64.0
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * k
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * k
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def cavity(h):
    # cheap AO: compare to blurred height
    b = h.copy()
    for s in (2, 4, 8):
        b = (b + np.roll(b, s, 0) + np.roll(b, -s, 0) + np.roll(b, s, 1) + np.roll(b, -s, 1)) / 5.0
    return np.clip(1.0 - np.maximum(b - h, 0) * 4.0, 0.55, 1.0)


def emit(name, albedo, rough, height, strength, metal=None):
    if metal is None:
        metal = np.zeros((N, N), np.float32)
    if np.ndim(rough) == 0:
        rough = np.full((N, N), rough, np.float32)
    save_img(name + "_albedo", albedo, False)
    save_img(name + "_normal", normal_from_height(height, strength), True)
    orm = np.stack([cavity(height), np.clip(rough, 0.03, 1), np.clip(metal, 0, 1)], -1)
    save_img(name + "_orm", orm, True)
    print("texture", name)


# ------------------------------------------------------------ materials ---
def grime(seed, scale=4):
    return fbm(scale, 5, seed)


def t_concrete():
    base = fbm(6, 6, 1)
    stains = fbm(3, 5, 2)
    speck = vnoise(N // 3, N // 3, 3)
    crack = ridged(4, 7, 4)
    a = mix((0.40, 0.39, 0.37), (0.60, 0.59, 0.56), base)
    a *= (1 - 0.18 * ss(0.5, 0.95, stains))[..., None]
    a *= (1 - 0.25 * ss(0.85, 0.97, speck))[..., None]
    oil = ss(0.80, 0.92, fbm(3, 5, 5))
    a = mix(a, a * 0.35, oil * 0.8)
    cm = ss(0.982, 0.997, crack) * ss(0.4, 0.7, fbm(3, 3, 15))
    a *= (1 - 0.6 * cm)[..., None]
    h = 0.5 * fbm(24, 4, 6) + 0.3 * speck - 0.6 * cm
    r = 0.78 + 0.15 * base - 0.35 * oil
    emit("Concrete", a, r, h, 1.2)


def t_cinderblock():
    rows, cols = 8, 4
    row = np.floor(VV * rows)
    bu = UU * cols + 0.5 * (row % 2)
    bx = np.floor(bu) % cols
    fu, fv = frac(bu), frac(VV * rows)
    d = np.minimum(np.minimum(fu, 1 - fu) * 0.40, np.minimum(fv, 1 - fv) * 0.20)
    mortar = 1 - ss(0.004, 0.011, d)
    tint = block_rand(bx, row, 7)
    pores = vnoise(N // 4, N // 4, 8)
    paint = mix((0.70, 0.68, 0.62), (0.80, 0.78, 0.72), tint * 0.6 + fbm(16, 4, 9) * 0.4)
    peel = ss(0.76, 0.80, fbm(10, 6, 10))
    raw = mix((0.55, 0.54, 0.51), (0.64, 0.63, 0.60), pores)
    a = mix(paint, raw, peel)
    dirt = fbm(3, 5, 11)
    a *= (1 - 0.22 * ss(0.45, 0.95, dirt))[..., None]
    a = mix(a, (0.30, 0.29, 0.27), mortar * 0.7)
    streak = vnoise(60, 2, 12) * ss(0.4, 0.9, fbm(2, 3, 13))
    a *= (1 - 0.12 * streak)[..., None]
    h = (1 - mortar) * 0.8 + 0.15 * pores + 0.1 * peel - 0.05 * fbm(32, 3, 14)
    r = 0.88 - 0.1 * (1 - peel) * 0.5 + 0.05 * mortar
    emit("Cinderblock", a, r, h, 1.6)


def t_corrugated():
    spangle = vnoise(90, 90, 20)
    streak = vnoise(3, 90, 21)  # long streaks running along v
    rustm = ss(0.70, 0.85, streak * 0.5 + fbm(8, 6, 22) * 0.6)
    rustc = mix((0.30, 0.14, 0.06), (0.55, 0.28, 0.10), fbm(20, 4, 23))
    a = mix((0.46, 0.48, 0.49), (0.62, 0.64, 0.65), spangle * 0.5 + fbm(8, 4, 24) * 0.5)
    a = mix(a, rustc, rustm)
    a *= (1 - 0.3 * ss(0.5, 0.9, fbm(3, 4, 25)))[..., None]
    h = 0.3 * spangle + 0.7 * rustm * fbm(40, 3, 26)
    r = 0.45 + 0.45 * rustm + 0.1 * spangle
    m = 0.85 * (1 - rustm)
    emit("CorrugatedMetal", a, r, h, 0.8, m)


def wood(name, dark, light, grey, seed, weather=0.5, planks=0):
    warp = fbm(3, 4, seed) * 0.08
    grain = vnoise(3, 160, seed + 1)
    grain2 = vnoise(6, 400, seed + 2)
    vv = VV + warp
    rings = frac(vv * 25 + fbm(2, 3, seed + 3) * 3)
    g = 0.6 * grain + 0.3 * grain2 + 0.1 * ss(0.35, 0.65, rings)
    # grain runs along U: transpose so lines follow u
    a = mix(dark, light, g)
    wm = ss(0.35, 0.8, fbm(4, 5, seed + 4)) * weather
    a = mix(a, grey, wm)
    a *= (1 - 0.3 * ss(0.6, 0.95, fbm(3, 5, seed + 5)))[..., None]
    h = 0.6 * g + 0.2 * fbm(20, 3, seed + 6)
    if planks:
        pv = frac(VV * planks)
        gap = 1 - ss(0.0, 0.025, np.minimum(pv, 1 - pv))
        pid = np.floor(VV * planks)
        a *= (0.85 + 0.25 * block_rand(pid, pid * 0 + 1, seed)[..., None])
        a = mix(a, (0.08, 0.06, 0.05), gap * 0.9)
        h = h * (1 - gap) - gap
    r = 0.7 + 0.25 * wm
    return a, r, h


def t_woods():
    a, r, h = wood("WoodBeam", (0.28, 0.18, 0.10), (0.50, 0.36, 0.22), (0.42, 0.40, 0.37), 30, 0.6)
    emit("WoodBeam", a, r, h, 1.4)
    a, r, h = wood("Plywood", (0.48, 0.36, 0.22), (0.70, 0.56, 0.38), (0.55, 0.50, 0.44), 40, 0.35)
    seam = 1 - ss(0.0, 0.004, np.minimum(UU, 1 - UU))
    a = mix(a, (0.15, 0.11, 0.07), seam)
    emit("Plywood", a, r, h - seam, 0.9)
    a, r, h = wood("WoodSiding", (0.30, 0.22, 0.14), (0.45, 0.33, 0.21), (0.42, 0.41, 0.38), 50, 0.4, planks=8)
    paint = mix((0.42, 0.48, 0.42), (0.55, 0.60, 0.54), fbm(10, 4, 51))
    keep = 1 - ss(0.72, 0.76, fbm(10, 6, 52))
    a = mix(a, paint * (0.75 + 0.25 * np.clip(a / 0.5, 0, 1)), keep)
    emit("WoodSiding", a, r - 0.1 * keep, h + 0.1 * keep, 1.6)
    a, r, h = wood("BatWood", (0.62, 0.48, 0.30), (0.85, 0.72, 0.52), (0.6, 0.5, 0.4), 60, 0.1)
    emit("BatWood", a, r * 0.75, h * 0.4, 0.5)
    # bark: deep vertical fissures
    f = ridged(6, 6, 70, cy=1)
    f = np.maximum(f, ridged(10, 5, 71, cy=2) * 0.8)
    a = mix((0.10, 0.07, 0.05), (0.36, 0.28, 0.21), f * 0.7 + fbm(16, 4, 72) * 0.3)
    emit("Bark", a, 0.92, f, 3.0)


def painted_metal(name, paint_a, paint_b, seed, rust_amt=0.6, scratches=0.5, under=(0.30, 0.31, 0.32), chalk=0.0):
    base = fbm(6, 5, seed)
    a = mix(paint_a, paint_b, base)
    if chalk:
        ch = ss(0.4, 0.85, fbm(3, 5, seed + 1)) * chalk
        a = mix(a, a * 0.6 + 0.4 * col((0.75, 0.75, 0.73)), ch)
    sc = ss(0.86, 0.95, vnoise(4, 300, seed + 2)) * ss(0.4, 0.7, fbm(5, 4, seed + 3)) * scratches
    chip = ss(0.80, 0.83, fbm(20, 6, seed + 4)) * ss(0.45, 0.75, fbm(3, 3, seed + 13))
    bare = np.clip(sc + chip, 0, 1)
    rust = ss(0.84 - 0.12 * rust_amt, 0.90 - 0.1 * rust_amt, fbm(10, 6, seed + 5) * 0.7 + fbm(40, 3, seed + 6) * 0.3) * np.sqrt(rust_amt)
    rustc = mix((0.26, 0.12, 0.05), (0.58, 0.30, 0.11), fbm(24, 4, seed + 7))
    a = mix(a, under, bare)
    a = mix(a, rustc, rust)
    drip = vnoise(80, 3, seed + 8) * ss(0.5, 0.9, fbm(3, 3, seed + 9)) * rust_amt
    a = mix(a, rustc * 0.8, drip * 0.25)
    a *= (1 - 0.25 * ss(0.5, 0.95, fbm(3, 5, seed + 10)))[..., None]
    dents = fbm(3, 3, seed + 11)
    h = 0.15 * dents + 0.3 * (1 - bare) + 0.5 * rust * fbm(40, 3, seed + 12)
    r = 0.45 + 0.15 * base + 0.4 * rust + 0.1 * chalk
    m = bare * (1 - rust) * 0.9
    return a, r, h, m


def t_metals():
    a, r, h, m = painted_metal("DoorMetal", (0.74, 0.73, 0.70), (0.84, 0.83, 0.80), 100, 0.5, 0.6)
    emit("DoorMetal", a, r, h, 1.0, m)
    a, r, h, m = painted_metal("TruckPaint", (0.20, 0.36, 0.40), (0.30, 0.46, 0.48), 110, 0.55, 0.7, chalk=0.7)
    emit("TruckPaint", a, r, h, 1.0, m)
    a, r, h, m = painted_metal("GenPaint", (0.78, 0.56, 0.05), (0.88, 0.66, 0.10), 120, 0.25, 0.8, under=(0.15, 0.15, 0.15))
    emit("GenPaint", a, r, h, 1.0, m)
    a, r, h, m = painted_metal("BarrelPaint", (0.10, 0.22, 0.42), (0.15, 0.30, 0.52), 130, 0.8, 0.6)
    emit("BarrelPaint", a, r, h, 1.2, m)
    a, r, h, m = painted_metal("RedPaint", (0.55, 0.06, 0.04), (0.65, 0.10, 0.06), 135, 0.2, 0.6)
    emit("RedPaint", a, r, h, 0.8, m)
    # rust
    f = fbm(8, 6, 140)
    a = mix((0.22, 0.10, 0.04), (0.55, 0.28, 0.10), f)
    a = mix(a, (0.12, 0.08, 0.06), ss(0.6, 0.9, fbm(20, 4, 141)))
    emit("Rust", a, 0.92, fbm(30, 5, 142) * 0.7 + f * 0.3, 2.2, np.full((N, N), 0.15, np.float32))
    # pitted chrome
    pit = ss(0.78, 0.9, fbm(12, 6, 150))
    a = mix((0.70, 0.70, 0.70), (0.80, 0.80, 0.79), fbm(4, 3, 151))
    a = mix(a, (0.35, 0.20, 0.10), pit)
    emit("Chrome", a, 0.18 + 0.6 * pit + 0.1 * fbm(30, 3, 152), 0.3 * pit, 0.6, 1 - pit)
    # dark machined metal
    a = mix((0.12, 0.12, 0.12), (0.22, 0.22, 0.22), fbm(6, 5, 160))
    oil = ss(0.5, 0.9, fbm(3, 4, 161))
    a *= (1 - 0.5 * oil)[..., None]
    emit("DarkMetal", a, 0.45 + 0.3 * fbm(12, 4, 162) - 0.2 * oil, fbm(40, 3, 163) * 0.3, 0.5, np.full((N, N), 0.85, np.float32))
    # steel (generic galvanised)
    a = mix((0.42, 0.43, 0.44), (0.58, 0.59, 0.60), fbm(8, 5, 170))
    emit("Steel", a, 0.35 + 0.3 * fbm(16, 4, 171), fbm(30, 3, 172) * 0.2, 0.4, np.full((N, N), 0.9, np.float32))


def t_ground():
    # grass ground (blades are added in-engine)
    g1 = fbm(6, 6, 200); g2 = fbm(20, 4, 201); dirt = ss(0.62, 0.8, fbm(3, 5, 202))
    a = mix((0.13, 0.20, 0.06), (0.26, 0.32, 0.10), g1)
    a = mix(a, (0.36, 0.33, 0.16), ss(0.5, 0.9, g2) * 0.5)
    a = mix(a, (0.26, 0.20, 0.13), dirt)
    emit("Grass", a, 0.95, g2 * 0.6 + dirt * 0.4, 1.2)
    # asphalt
    agg = vnoise(N // 3, N // 3, 210)
    agg2 = vnoise(N // 6, N // 6, 211)
    base = fbm(8, 5, 212)
    a = mix((0.09, 0.09, 0.09), (0.16, 0.16, 0.155), base)
    a = mix(a, (0.30, 0.29, 0.27), ss(0.82, 0.95, agg) * 0.8)
    a = mix(a, (0.05, 0.05, 0.05), ss(0.85, 0.97, agg2) * 0.6)
    cr = ss(0.98, 0.996, ridged(4, 7, 213)) * ss(0.4, 0.7, fbm(3, 3, 215))
    a = mix(a, (0.03, 0.03, 0.03), cr)
    patch = ss(0.7, 0.72, fbm(2, 3, 214))
    a = mix(a, a * 0.6, patch)
    emit("Asphalt", a, 0.88 - 0.1 * patch, agg * 0.5 + agg2 * 0.3 - cr, 1.8)
    # gravel
    p1 = vnoise(N // 10, N // 10, 220); p2 = vnoise(N // 5, N // 5, 221)
    peb = ss(0.45, 0.7, p1 * 0.7 + p2 * 0.3)
    tint = vnoise(N // 10, N // 10, 222)
    a = mix((0.22, 0.20, 0.17), (0.55, 0.52, 0.47), peb * 0.7 + tint * 0.3)
    a = mix(a, (0.30, 0.24, 0.16), ss(0.6, 0.9, fbm(3, 4, 223)) * 0.6)
    emit("Gravel", a, 0.9, peb, 3.5)
    # pine needles (for foliage cones)
    n = vnoise(N // 2, N // 16, 230)
    a = mix((0.05, 0.10, 0.04), (0.14, 0.22, 0.08), n * 0.6 + fbm(8, 4, 231) * 0.4)
    emit("PineNeedles", a, 0.85, n, 2.0)


def t_fabrics():
    # mattress ticking with quilting + stains
    stripes = ss(0.4, 0.6, np.abs(np.sin(UU * np.pi * 40)))
    a = mix((0.70, 0.68, 0.60), (0.78, 0.77, 0.72), stripes)
    st = ss(0.6, 0.75, fbm(3, 6, 300))
    a = mix(a, (0.62, 0.52, 0.30), st * 0.7)
    q = np.minimum(np.abs(frac(UU * 6 + VV * 6) - 0.5), np.abs(frac(UU * 6 - VV * 6) - 0.5))
    quilt = ss(0.0, 0.06, q)
    emit("Mattress", a * (0.85 + 0.15 * quilt)[..., None], 0.92, quilt * 0.6 + vnoise(N // 2, N // 2, 301) * 0.1, 1.5)
    # red/black buffalo flannel plaid
    weave = vnoise(N // 2, N // 2, 310) * 0.5 + 0.5 * (np.sin((UU + VV) * np.pi * N / 3) * 0.5 + 0.5)
    bu = frac(UU * 6) < 0.5
    bv = frac(VV * 6) < 0.5
    red = col((0.48, 0.05, 0.04)); blk = col((0.05, 0.04, 0.04)); mid = col((0.22, 0.04, 0.035))
    a = np.where((bu & bv)[..., None], blk, np.where((bu ^ bv)[..., None], mid, red))
    thin = (np.abs(frac(UU * 6) - 0.75) < 0.012) | (np.abs(frac(VV * 6) - 0.75) < 0.012)
    a = np.where(thin[..., None], col((0.55, 0.45, 0.30)), a)
    a = a * (0.85 + 0.25 * weave)[..., None]
    a = mix(a, a * 0.7 + 0.3 * col((0.4, 0.35, 0.3)), ss(0.6, 0.9, fbm(3, 4, 311)) * 0.4)
    emit("Flannel", a, 0.95, weave, 1.0)
    # denim
    tw = np.sin((UU * 3 + VV) * np.pi * 220) * 0.5 + 0.5
    a = mix((0.10, 0.14, 0.26), (0.30, 0.38, 0.52), tw * 0.35 + ss(0.55, 0.9, fbm(4, 5, 320)) * 0.5)
    dirt = ss(0.5, 0.85, fbm(3, 5, 321))
    a = mix(a, (0.25, 0.20, 0.14), dirt * 0.6)
    blood = ss(0.84, 0.88, fbm(8, 6, 322))
    a = mix(a, (0.18, 0.03, 0.02), blood * 0.8)
    emit("Denim", a, 0.9, tw * 0.5, 0.8)
    # zombie shirt: dirty, torn, bloody
    base = fbm(6, 5, 330)
    a = mix((0.48, 0.52, 0.55), (0.60, 0.63, 0.64), base)
    dirt = ss(0.35, 0.85, fbm(3, 6, 331))
    a = mix(a, (0.28, 0.24, 0.18), dirt * 0.8)
    blood = ss(0.76, 0.82, fbm(8, 6, 332))
    a = mix(a, (0.22, 0.02, 0.02), blood)
    emit("ZombieShirt", a, 0.9 - 0.3 * blood, vnoise(N // 2, N // 2, 333) * 0.3 + fbm(8, 3, 334) * 0.3, 1.0)
    # carpet
    fuzz = vnoise(N // 2, N // 2, 340)
    a = mix((0.30, 0.22, 0.16), (0.45, 0.35, 0.26), fuzz * 0.5 + fbm(8, 5, 341) * 0.5)
    a = mix(a, (0.20, 0.15, 0.10), ss(0.6, 0.85, fbm(3, 5, 342)) * 0.7)
    emit("Carpet", a, 0.97, fuzz, 1.5)
    # seat vinyl, cracked
    cr = ss(0.94, 0.985, ridged(10, 5, 350))
    a = mix((0.20, 0.13, 0.08), (0.28, 0.19, 0.12), fbm(6, 4, 351))
    a = mix(a, (0.45, 0.38, 0.30), cr)
    emit("SeatFabric", a, 0.55 + 0.3 * cr, -cr + fbm(40, 3, 352) * 0.2, 1.2)
    # cardboard
    fl = np.sin(VV * np.pi * 120) * 0.5 + 0.5
    a = mix((0.50, 0.36, 0.22), (0.62, 0.47, 0.30), fbm(6, 5, 360) * 0.7 + fl * 0.1)
    a = mix(a, (0.35, 0.25, 0.15), ss(0.6, 0.85, fbm(3, 5, 361)) * 0.6)
    emit("Cardboard", a, 0.9, fl * 0.3, 0.6)


def t_skin():
    # zombie skin: grey-green, bruises, veins, gore
    base = fbm(8, 6, 400)
    a = mix((0.36, 0.40, 0.31), (0.52, 0.55, 0.44), base)
    bruise = ss(0.55, 0.8, fbm(3, 5, 401))
    a = mix(a, (0.33, 0.27, 0.32), bruise * 0.35)
    veins = ss(0.965, 0.99, ridged(8, 5, 402))
    a = mix(a, (0.20, 0.22, 0.28), veins * 0.6)
    gore = ss(0.80, 0.86, fbm(8, 6, 403)) * ss(0.5, 0.7, fbm(2, 3, 405))
    a = mix(a, (0.25, 0.03, 0.02), gore)
    pores = vnoise(N // 2, N // 2, 404)
    emit("ZombieSkin", a, 0.55 + 0.2 * base - 0.3 * gore, pores * 0.3 + veins * 0.3 + gore * 0.5, 1.2)
    # human skin (player hands)
    a = mix((0.66, 0.44, 0.34), (0.78, 0.56, 0.45), fbm(10, 5, 410))
    a = mix(a, (0.72, 0.42, 0.36), ss(0.5, 0.9, fbm(3, 4, 411)) * 0.3)
    emit("SkinHuman", a, 0.55, vnoise(N // 2, N // 2, 412) * 0.4, 0.5)


def t_misc():
    # rubber
    a = mix((0.045, 0.045, 0.045), (0.09, 0.09, 0.09), fbm(8, 5, 500))
    a = mix(a, (0.18, 0.16, 0.13), ss(0.6, 0.9, fbm(3, 4, 501)) * 0.5)
    emit("Rubber", a, 0.88, vnoise(N // 3, N // 3, 502) * 0.4, 0.8)
    # battery / hard plastic
    a = mix((0.04, 0.04, 0.045), (0.08, 0.08, 0.085), fbm(6, 5, 510))
    a = mix(a, (0.25, 0.22, 0.18), ss(0.6, 0.9, fbm(3, 4, 511)) * 0.4)
    emit("BatteryPlastic", a, 0.45 + 0.3 * fbm(10, 3, 512), fbm(30, 3, 513) * 0.2, 0.4)
    # generic grunge (multiplied with flat colours in-engine)
    g = fbm(5, 6, 520)
    a = mix((0.78, 0.78, 0.78), (1.0, 1.0, 1.0), g)
    a *= (1 - 0.25 * ss(0.55, 0.9, fbm(3, 4, 521)))[..., None]
    emit("Grunge", a, 0.35 + 0.5 * fbm(8, 5, 522), fbm(20, 4, 523) * 0.3, 0.6)


for fn in (t_concrete, t_cinderblock, t_corrugated, t_woods, t_metals, t_ground, t_fabrics, t_skin, t_misc):
    fn()
print("TEXTURES DONE")
