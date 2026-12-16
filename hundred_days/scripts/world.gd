extends Node3D
## Builds the test level: garage, yard, road, scenery, truck, player, one roaming zombie,
## plus realistic lighting with a full day/night cycle.

const Garage := preload("res://scripts/garage.gd")
const Truck := preload("res://scripts/truck.gd")
const Player := preload("res://scripts/player.gd")
const Zombie := preload("res://scripts/zombie.gd")
const Hud := preload("res://scripts/hud.gd")
const GRASS_SHADER := preload("res://scripts/grass.gdshader")

const ROAD_Z := 20.0
const ROAD_W := 7.0

var env: Environment
var sky_mat: ProceduralSkyMaterial
var sun: DirectionalLight3D
var cam_attr: CameraAttributesPractical
var player: CharacterBody3D
var truck: VehicleBody3D
var garage: Node3D
var hud: CanvasLayer
var mobile := false
var _shot := {}


func _ready() -> void:
	mobile = OS.has_feature("mobile")
	_setup_environment()
	_build_ground()
	_build_road()
	_build_grass()
	_build_scenery()

	garage = Garage.new()
	add_child(garage)

	truck = Truck.new()
	add_child(truck)
	truck.position = Vector3(-0.55, 0.05, -4.6)

	hud = Hud.new()
	add_child(hud)

	player = Player.new()
	add_child(player)
	# wake up in the back bedroom, facing the doorway
	player.position = Vector3(0.9, 0.05, -10.6)
	player.rotation.y = PI + 0.72

	var z := Zombie.new()
	add_child(z)
	z.position = Vector3(14.0, 0.1, 27.0)
	z.roam_center = Vector3(0, 0, 28)
	z.roam_size = Vector2(70, 18)

	_update_daylight()
	hud.show_message("Day %d. Survive 100 days." % GameState.day)
	_parse_debug_args()


# ---------------------------------------------------------- environment ---
func _setup_environment() -> void:
	env = Environment.new()
	env.background_mode = Environment.BG_SKY
	sky_mat = ProceduralSkyMaterial.new()
	sky_mat.sun_angle_max = 20.0
	sky_mat.sun_curve = 0.08
	var sky := Sky.new()
	sky.sky_material = sky_mat
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_white = 6.0
	env.ssao_enabled = true
	env.ssao_radius = 1.2
	env.ssao_intensity = 2.2
	env.ssao_detail = 0.6
	env.ssil_enabled = true
	env.ssil_intensity = 0.8
	env.sdfgi_enabled = not mobile
	env.sdfgi_use_occlusion = true
	env.sdfgi_min_cell_size = 0.15
	env.sdfgi_cascades = 5
	env.sdfgi_energy = 1.0
	env.sdfgi_bounce_feedback = 0.4
	env.glow_enabled = true
	env.glow_intensity = 0.5
	env.glow_bloom = 0.04
	env.glow_hdr_threshold = 1.1
	env.fog_enabled = true
	env.fog_density = 0.0007
	env.fog_sky_affect = 0.15
	env.fog_aerial_perspective = 0.6
	env.volumetric_fog_enabled = not mobile
	env.volumetric_fog_density = 0.012
	env.volumetric_fog_anisotropy = 0.6
	env.volumetric_fog_length = 80.0
	env.volumetric_fog_ambient_inject = 0.15
	env.adjustment_enabled = true
	env.adjustment_contrast = 1.08
	env.adjustment_saturation = 0.88

	cam_attr = CameraAttributesPractical.new()
	cam_attr.auto_exposure_enabled = not mobile
	cam_attr.auto_exposure_scale = 0.35
	cam_attr.auto_exposure_speed = 1.2
	cam_attr.auto_exposure_min_sensitivity = 60.0
	cam_attr.auto_exposure_max_sensitivity = 900.0

	var we := WorldEnvironment.new()
	we.environment = env
	we.camera_attributes = cam_attr
	add_child(we)

	sun = DirectionalLight3D.new()
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	sun.directional_shadow_max_distance = 140.0
	sun.directional_shadow_blend_splits = true
	sun.shadow_blur = 1.2
	sun.light_angular_distance = 0.6
	sun.light_volumetric_fog_energy = 1.2
	add_child(sun)


func _process(_delta: float) -> void:
	_update_daylight()


func _update_daylight() -> void:
	var t := GameState.time_of_day
	var a := (t - 6.0) / 12.0 * PI               # 0 at 06:00, PI at 18:00
	var h := sin(a)                               # sun height
	var day := smoothstep(-0.1, 0.25, h)
	var golden := clampf(1.0 - absf(h) * 3.5, 0.0, 1.0) * smoothstep(-0.15, 0.05, h)
	if h > -0.05:
		var elev := asin(clampf(h, -1, 1) * 0.92)
		var az := lerpf(-1.35, 1.35, clampf((t - 6.0) / 12.0, 0.0, 1.0)) + 0.4
		sun.rotation = Vector3(-maxf(elev, 0.02), az, 0)
		sun.light_color = Color(1.0, 0.93, 0.82).lerp(Color(1.0, 0.55, 0.28), golden)
		sun.light_energy = 1.7 * day
	else:
		# moonlight
		sun.rotation = Vector3(deg_to_rad(-38), deg_to_rad(150), 0)
		sun.light_color = Color(0.55, 0.65, 1.0)
		sun.light_energy = 0.14
	var top_day := Color(0.22, 0.42, 0.75)
	var hor_day := Color(0.66, 0.74, 0.82)
	var top_n := Color(0.006, 0.01, 0.025)
	var hor_n := Color(0.02, 0.03, 0.05)
	sky_mat.sky_top_color = top_n.lerp(top_day, day)
	sky_mat.sky_horizon_color = hor_n.lerp(hor_day, day).lerp(Color(0.95, 0.55, 0.3), golden * 0.7)
	sky_mat.ground_horizon_color = sky_mat.sky_horizon_color.darkened(0.2)
	sky_mat.ground_bottom_color = Color(0.08, 0.07, 0.06) * (0.2 + 0.8 * day)
	sky_mat.sky_energy_multiplier = lerpf(0.35, 1.0, day)
	env.ambient_light_sky_contribution = 1.0
	env.fog_light_color = sky_mat.sky_horizon_color
	env.volumetric_fog_albedo = Color(0.85, 0.88, 0.92).lerp(Color(0.5, 0.55, 0.7), 1.0 - day)
	env.volumetric_fog_density = lerpf(0.018, 0.0035, day)


# --------------------------------------------------------------- ground ---
func _static_box(size: Vector3, pos: Vector3, mat_name: String, collide := true) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = Assets.mat(mat_name)
	mi.position = pos
	add_child(mi)
	if collide:
		var sb := StaticBody3D.new()
		var cs := CollisionShape3D.new()
		var bs := BoxShape3D.new()
		bs.size = size
		cs.shape = bs
		sb.add_child(cs)
		mi.add_child(sb)
	return mi


func _build_ground() -> void:
	var g := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(800, 800)
	pm.subdivide_width = 40
	pm.subdivide_depth = 40
	g.mesh = pm
	g.material_override = Assets.mat("Grass")
	g.position = Vector3(0, -0.06, 0)
	add_child(g)
	var sb := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	cs.shape = WorldBoundaryShape3D.new()
	sb.add_child(cs)
	sb.position = Vector3(0, -0.06, 0)
	add_child(sb)


func _build_road() -> void:
	# asphalt road running along X, gravel driveway up to the garage
	_static_box(Vector3(800, 0.12, ROAD_W), Vector3(0, -0.03, ROAD_Z), "Asphalt")
	for s in [-1, 1]:
		_static_box(Vector3(800, 0.1, 0.9), Vector3(0, -0.045, ROAD_Z + s * (ROAD_W * 0.5 + 0.45)), "Gravel")
		_static_box(Vector3(800, 0.005, 0.12), Vector3(0, 0.032, ROAD_Z + s * (ROAD_W * 0.5 - 0.25)), "RoadPaintW", false)
	var x := -400.0
	while x < 400.0:
		_static_box(Vector3(3.0, 0.005, 0.12), Vector3(x, 0.032, ROAD_Z), "RoadPaintY", false)
		x += 9.0
	_static_box(Vector3(5.6, 0.1, 15.0), Vector3(0, -0.06, 9.6), "Gravel")


func _build_grass() -> void:
	var tuft := _make_tuft_mesh()
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = tuft
	var count := 9000 if mobile else 80000
	var rng := RandomNumberGenerator.new()
	rng.seed = 1234
	var xfs: Array[Transform3D] = []
	var cols: Array[Color] = []
	while xfs.size() < count:
		var p := Vector3(rng.randf_range(-55, 55), -0.06, rng.randf_range(-40, 50))
		if absf(p.x) < 4.4 and p.z > -13.8 and p.z < 1.0:
			continue  # garage
		if absf(p.x) < 3.1 and p.z > 0.0 and p.z < 17.5:
			continue  # driveway
		if absf(p.z - ROAD_Z) < ROAD_W * 0.5 + 0.8:
			continue  # road
		var s := rng.randf_range(0.6, 1.35)
		var b := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(s, s * rng.randf_range(0.8, 1.4), s))
		xfs.append(Transform3D(b, p))
		var c := Color(1, 1, 1).lerp(Color(1.25, 1.1, 0.6), rng.randf() * 0.6) * rng.randf_range(0.75, 1.15)
		cols.append(c)
	mm.instance_count = xfs.size()
	for i in xfs.size():
		mm.set_instance_transform(i, xfs[i])
		mm.set_instance_color(i, cols[i])
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	var sm := ShaderMaterial.new()
	sm.shader = GRASS_SHADER
	mmi.material_override = sm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	add_child(mmi)


func _make_tuft_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rng := RandomNumberGenerator.new()
	rng.seed = 77
	for i in 7:
		var ang := rng.randf() * TAU
		var off := Vector3(rng.randf_range(-0.07, 0.07), 0, rng.randf_range(-0.07, 0.07))
		var h := rng.randf_range(0.22, 0.42)
		var w := rng.randf_range(0.018, 0.03)
		var lean := Vector3(cos(ang + 1.2), 0, sin(ang + 1.2)) * rng.randf_range(0.03, 0.12)
		var side := Vector3(cos(ang), 0, sin(ang))
		var segs := 2
		var prev_l := off - side * w
		var prev_r := off + side * w
		for sgi in range(1, segs + 1):
			var f := float(sgi) / segs
			var c := off + Vector3(0, h * f, 0) + lean * f * f
			var ww := w * (1.0 - f * 0.92)
			var l := c - side * ww
			var r := c + side * ww
			var f0 := float(sgi - 1) / segs
			for v in [[prev_l, f0, 0.0], [prev_r, f0, 1.0], [r, f, 1.0], [prev_l, f0, 0.0], [r, f, 1.0], [l, f, 0.0]]:
				st.set_uv(Vector2(v[2], v[1]))
				st.set_normal(Vector3.UP)
				st.add_vertex(v[0])
			prev_l = l
			prev_r = r
	return st.commit()


# ------------------------------------------------------------- scenery ---
func _build_scenery() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 99
	# pine forest: one MultiMesh per mesh part per variant
	var variants := ["Pine0", "Pine1", "Pine2"]
	var placements := {0: [], 1: [], 2: []}
	var tries := 0
	while tries < 900:
		tries += 1
		var p := Vector3(rng.randf_range(-140, 140), -0.06, rng.randf_range(-120, 140))
		if absf(p.z - ROAD_Z) < 9.0:
			continue
		if p.length() < 26.0 and not (p.z < -18.0):
			continue
		if absf(p.x) < 9 and p.z > -20 and p.z < ROAD_Z:
			continue
		var s := rng.randf_range(0.75, 1.35)
		var xf := Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(s, s * rng.randf_range(0.9, 1.2), s)), p)
		placements[rng.randi() % 3].append(xf)
		if p.length() < 90:
			var sb := StaticBody3D.new()
			var cs := CollisionShape3D.new()
			var cyl := CylinderShape3D.new()
			cyl.radius = 0.35 * s
			cyl.height = 4.0
			cs.shape = cyl
			cs.position = Vector3(0, 2, 0)
			sb.add_child(cs)
			sb.position = p
			add_child(sb)
	for vi in variants.size():
		var tree := Assets.model_part("trees.glb", variants[vi])
		var meshes := tree.find_children("*", "MeshInstance3D", true, false)
		for m in meshes:
			var mi := m as MeshInstance3D
			var local := _relative_xform(tree, mi)
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.mesh = mi.mesh
			mm.instance_count = placements[vi].size()
			for i in placements[vi].size():
				mm.set_instance_transform(i, placements[vi][i] * local)
			var mmi := MultiMeshInstance3D.new()
			mmi.multimesh = mm
			mmi.material_override = mi.get_surface_override_material(0)
			add_child(mmi)
		tree.free()

	# utility poles along the far side of the road
	var x := -100.0
	while x <= 140.0:
		var pole := Assets.model_part("outdoor_props.glb", "UtilityPole")
		add_child(pole)
		pole.position = Vector3(x, -0.06, ROAD_Z + 6.5)
		_collider(pole, Vector3(0.3, 9, 0.3), Vector3(0, 4.5, 0))
		x += 40.0
	# fence line along the yard, mailbox, wreck
	for i in range(-7, 8):
		if i == 0 or i == -1:
			continue
		var f := Assets.model_part("outdoor_props.glb", "Fence")
		add_child(f)
		f.position = Vector3(i * 3.0, -0.06, ROAD_Z - 5.5)
		_collider(f, Vector3(3.0, 1.3, 0.15), Vector3(1.5, 0.65, 0))
	var mb := Assets.model_part("outdoor_props.glb", "Mailbox")
	add_child(mb)
	mb.position = Vector3(4.2, -0.06, ROAD_Z - 4.8)
	_collider(mb, Vector3(0.3, 1.3, 0.6), Vector3(0, 0.65, 0))
	# abandoned pickup on the far verge (same model as the player's truck, just scenery)
	var wreck := Assets.model("pickup.glb")
	add_child(wreck)
	wreck.position = Vector3(-22.0, -0.04, ROAD_Z + 5.0)
	wreck.rotation_degrees = Vector3(0, 74, 2.5)   # nosed off the road, slumped on a flat
	_collider(wreck, Vector3(2.0, 1.9, 5.4), Vector3(0, 0.95, 0))


func _relative_xform(root: Node3D, n: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = n
	while cur and cur != root:
		xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf


func _collider(parent: Node3D, size: Vector3, pos: Vector3) -> void:
	var sb := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size
	cs.shape = bs
	cs.position = pos
	sb.add_child(cs)
	parent.add_child(sb)


# --------------------------------------------------- debug / screenshots ---
# godot --path . -- --shot=out.png --view=garage --hour=10 [--door]
func _parse_debug_args() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--"):
			var kv := a.substr(2).split("=")
			_shot[kv[0]] = kv[1] if kv.size() > 1 else "1"
	if _shot.has("hour"):
		GameState.time_of_day = float(_shot["hour"])
		GameState.paused_clock = true
	if _shot.has("door"):
		garage.door.open_amount = 1.0
		garage.door.target = 1.0
		garage.door._apply()
	if _shot.has("swing"):
		player.swing_freeze = float(_shot["swing"])
		player.swing()
	if _shot.has("gen_off"):
		GameState.set_generator(false)
	if _shot.has("drive_test"):
		_drive_test()
	if _shot.has("shot"):
		_take_shot()


func _view(name: String) -> void:
	var views := {
		"bedroom": [Vector3(0.9, 0.05, -10.6), PI + 0.72, -0.05], "wake": [Vector3(1.6, 0.05, -9.6), 0.9, -0.3],
		"garage": [Vector3(2.2, 0.05, -8.2), PI + 0.35, -0.08],
		"garage_front": [Vector3(1.6, 0.05, -1.0), -0.25, -0.1],
		"generator": [Vector3(1.3, 0.05, -5.0), -1.9, -0.35],
		"outside": [Vector3(6.5, 0.05, 13.5), 0.35 + PI, -0.02],
		"road": [Vector3(-12.0, 0.05, 17.0), -2.0, -0.02],
		"wreck": [Vector3(-15.0, 0.05, 19.5), 2.19, -0.08],
		"zombie": [Vector3(9.0, 0.05, 22.0), 0.6 + PI, -0.05],
	}
	if name == "driver":
		truck.enter(player)
		return
	if views.has(name):
		var v: Array = views[name]
		player.global_position = v[0]
		player.rotation.y = v[1]
		player.head.rotation.x = v[2]


func _take_shot() -> void:
	_view(_shot.get("view", "garage"))
	if _shot.get("view", "") == "zombie":
		for z in get_tree().get_nodes_in_group("zombie"):
			z.global_position = player.global_position + (-player.global_transform.basis.z) * 4.0
			z.rotation.y = player.rotation.y
	var frames := int(_shot.get("frames", "180"))
	for i in frames:
		await get_tree().process_frame
	if _shot.has("pause"):
		hud.set_paused(true)
		for i in 10:
			await get_tree().process_frame
	var img := get_viewport().get_texture().get_image()
	img.save_png(_shot["shot"])
	print("SHOT SAVED ", _shot["shot"])
	get_tree().quit()


func _drive_test() -> void:
	# open the door, get in, floor it for 4 s, steer left for 2 s, report
	garage.door.open_amount = 1.0
	garage.door.target = 1.0
	garage.door._apply()
	await get_tree().create_timer(0.5).timeout
	truck.enter(player)
	for w in truck.wheels:
		print("WHEEL rest centre ", w.position, " contact ", w.is_in_contact())
	var p0 := truck.global_position
	Input.action_press("move_forward")
	await get_tree().create_timer(4.0).timeout
	var p1 := truck.global_position
	print("DRIVE forward 4s: from ", p0, " to ", p1, " speed ", truck.linear_velocity.length())
	Input.action_press("move_left")
	await get_tree().create_timer(2.0).timeout
	Input.action_release("move_left")
	Input.action_release("move_forward")
	var p2 := truck.global_position
	print("DRIVE after left steer: ", p2, " heading ", rad_to_deg(truck.global_rotation.y))
	Input.action_press("move_back")
	await get_tree().create_timer(3.0).timeout
	Input.action_release("move_back")
	print("DRIVE after braking: speed ", truck.linear_velocity.length(), " upright ", truck.global_transform.basis.y.dot(Vector3.UP))
	truck.exit_truck()
	await get_tree().physics_frame
	print("EXIT player at ", player.global_position)
	get_tree().quit()
