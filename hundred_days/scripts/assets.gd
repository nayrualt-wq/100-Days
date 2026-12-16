class_name Assets
## Loads the Blender-made GLB models and swaps their placeholder materials
## for the PBR material library (albedo + normal + ORM textures, triplanar mapped).

const MODELS := "res://assets/models/"
const TEX := "res://assets/textures/"

## tile = metres covered by one texture repeat. local = map in object space (moving objects).
const DEF := {
	"Concrete": {"tile": 3.0},
	"Cinderblock": {"tile": 1.6},
	"CorrugatedMetal": {"tile": 2.5},
	"WoodBeam": {"tile": 1.5},
	"Plywood": {"tile": 2.4},
	"WoodSiding": {"tile": 1.6},
	"DoorMetal": {"tile": 2.0, "local": true},
	"TruckPaint": {"tile": 2.2, "local": true},
	"Rust": {"tile": 1.0},
	"Chrome": {"tile": 1.0, "local": true},
	"Rubber": {"tile": 0.6, "local": true},
	"Grass": {"tile": 5.0},
	"Asphalt": {"tile": 5.0},
	"Gravel": {"tile": 2.5},
	"Mattress": {"tile": 1.0, "local": true},
	"Flannel": {"tile": 0.45, "local": true},
	"GenPaint": {"tile": 1.0, "local": true},
	"DarkMetal": {"tile": 1.0, "local": true},
	"ZombieSkin": {"tile": 0.45, "local": true},
	"ZombieShirt": {"tile": 0.6, "local": true},
	"Denim": {"tile": 0.5, "local": true},
	"Bark": {"tile": 1.5, "local": true},
	"PineNeedles": {"tile": 1.2, "local": true},
	"Cardboard": {"tile": 0.8},
	"BarrelPaint": {"tile": 1.2, "local": true},
	"RedPaint": {"tile": 1.0, "local": true},
	"Carpet": {"tile": 2.0},
	"SeatFabric": {"tile": 1.0, "local": true},
	"SkinHuman": {"tile": 0.25, "local": true},
	"BatWood": {"tile": 0.5, "local": true},
	"BatteryPlastic": {"tile": 0.5, "local": true},
	"Steel": {"tile": 1.0, "local": true},
	"Grunge": {"tile": 1.0, "local": true},
	# flat colours multiplied over the grunge set
	"BlackPlastic": {"tex": "Grunge", "tint": Color(0.05, 0.05, 0.05), "local": true},
	"Copper": {"tex": "Grunge", "tint": Color(0.8, 0.48, 0.28), "metal": 1.0, "local": true},
	"Tape": {"tex": "Grunge", "tint": Color(0.07, 0.07, 0.07), "local": true, "tile": 0.3},
	"Hair": {"tex": "Grunge", "tint": Color(0.07, 0.055, 0.045), "local": true, "tile": 0.2},
	"Blood": {"tex": "Grunge", "tint": Color(0.18, 0.01, 0.01), "local": true, "rough": 0.3},
	"RoadPaintW": {"tex": "Grunge", "tint": Color(0.82, 0.82, 0.78), "tile": 2.0},
	"RoadPaintY": {"tex": "Grunge", "tint": Color(0.85, 0.65, 0.12), "tile": 2.0},
	"GaugeFace": {"tex": "Grunge", "tint": Color(0.035, 0.035, 0.04), "local": true, "tile": 0.3},
	"Headliner": {"tex": "Grunge", "tint": Color(0.62, 0.56, 0.46), "local": true, "tile": 0.6},
	"DashVinyl": {"tex": "Grunge", "tint": Color(0.085, 0.075, 0.068), "local": true, "tile": 0.5},
}

static var _cache := {}


static func mat(name: String) -> Material:
	if _cache.has(name):
		return _cache[name]
	var m: Material = _build(name)
	_cache[name] = m
	return m


static func _build(name: String) -> Material:
	match name:
		"Glass":
			var g := StandardMaterial3D.new()
			g.albedo_color = Color(0.55, 0.62, 0.65, 0.22)
			g.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			g.roughness = 0.08
			g.metallic_specular = 0.8
			return g
		"GlassDirty":
			var g := StandardMaterial3D.new()
			g.albedo_color = Color(0.5, 0.52, 0.45, 0.45)
			g.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			g.albedo_texture = load(TEX + "Grunge_albedo.png")
			g.uv1_triplanar = true
			g.roughness = 0.35
			return g
		"Bulb", "Headlight", "Taillight", "Indicator", "Eye":
			var e := StandardMaterial3D.new()
			var c: Color = {"Bulb": Color(1.0, 0.85, 0.6), "Headlight": Color(0.9, 0.9, 0.82),
				"Taillight": Color(0.6, 0.03, 0.02), "Indicator": Color(0.2, 1.0, 0.25),
				"Eye": Color(0.75, 0.72, 0.45)}[name]
			e.albedo_color = c
			e.emission_enabled = true
			e.emission = c
			e.emission_energy_multiplier = 0.0 if name != "Eye" else 0.4
			e.roughness = 0.2
			return e
	var d: Dictionary = DEF.get(name, {"tex": "Grunge", "tint": Color(0.6, 0.6, 0.6), "local": true})
	var tex: String = d.get("tex", name)
	var m: BaseMaterial3D
	if d.has("metal"):
		# flat metals: the grunge ORM has no metal, so use a plain standard material
		var s := StandardMaterial3D.new()
		s.metallic = d["metal"]
		s.roughness = 0.4
		m = s
	else:
		var o := ORMMaterial3D.new()
		o.orm_texture = load(TEX + tex + "_orm.png")
		o.metallic = 1.0   # multiplier: the ORM blue channel holds the real metalness
		o.roughness = 1.0
		m = o
	m.resource_name = name
	m.albedo_texture = load(TEX + tex + "_albedo.png")
	m.albedo_color = d.get("tint", Color.WHITE)
	m.normal_enabled = true
	m.normal_texture = load(TEX + tex + "_normal.png")
	m.normal_scale = 1.0
	if d.has("rough"):
		m.roughness = d["rough"]
	m.uv1_triplanar = true
	m.uv1_world_triplanar = not d.get("local", false)
	m.uv1_triplanar_sharpness = 4.0
	var tile: float = d.get("tile", 1.0)
	m.uv1_scale = Vector3.ONE / tile
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return m


## Instantiate a GLB from res://assets/models and apply the material library.
static func model(file: String) -> Node3D:
	var ps: PackedScene = load(MODELS + file)
	var n: Node3D = ps.instantiate()
	apply_materials(n)
	return n


## Pull a single named sub-tree out of a GLB (e.g. one tree out of trees.glb).
static func model_part(file: String, part: String) -> Node3D:
	var root := model(file)
	var p: Node3D = root.find_child(part, true, false)
	if p == null:
		push_warning("Part %s not found in %s" % [part, file])
		return root
	p.get_parent().remove_child(p)
	p.transform = Transform3D.IDENTITY
	root.free()
	return p


static func apply_materials(n: Node) -> void:
	if n is MeshInstance3D and n.mesh:
		var mi := n as MeshInstance3D
		for i in mi.mesh.get_surface_count():
			var src: Material = mi.mesh.surface_get_material(i)
			if src:
				var nm := src.resource_name
				var dot := nm.find(".")
				if dot > 0:
					nm = nm.substr(0, dot)
				if nm.begins_with("Orig_"):
					continue   # imported model's own (textured) material: keep it
				mi.set_surface_override_material(i, mat(nm))
	for c in n.get_children():
		apply_materials(c)


## Trimesh collision for every mesh under n (static architecture & props).
static func add_static_collision(n: Node, skip: PackedStringArray = PackedStringArray()) -> void:
	if n is MeshInstance3D and n.mesh:
		var skipped := false
		for s in skip:
			if String(n.name).begins_with(s):
				skipped = true
		if not skipped:
			(n as MeshInstance3D).create_trimesh_collision()
	for c in n.get_children():
		if not (c is StaticBody3D):
			add_static_collision(c, skip)


static func set_shadow_mode(n: Node, mode: int) -> void:
	if n is GeometryInstance3D:
		(n as GeometryInstance3D).cast_shadow = mode
	for c in n.get_children():
		set_shadow_mode(c, mode)


static func set_gi_dynamic(n: Node) -> void:
	if n is GeometryInstance3D:
		(n as GeometryInstance3D).gi_mode = GeometryInstance3D.GI_MODE_DYNAMIC
	for c in n.get_children():
		set_gi_dynamic(c)


## Walk up from a collider to find the node that implements interact().
static func find_interactable(n: Node) -> Node:
	while n:
		if n.has_method("interact"):
			return n
		n = n.get_parent()
	return null
