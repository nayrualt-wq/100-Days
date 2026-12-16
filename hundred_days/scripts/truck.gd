extends VehicleBody3D
## The old pickup. E to get in/out, WASD to drive, Space handbrake, F headlights,
## G garage door remote. First-person camera from the driver's seat.

# fitted to pickup.glb (converted from pickup-truck.blend by blender_src/import_pickup.py)
const WHEEL_R := 0.412
const FRONT_Z := 1.795
const REAR_Z := -1.417
const FRONT_X := 0.887
const REAR_X := 0.834
const MODEL_WHEEL_Y := 0.418   # wheel centre height in the model
const REST_WHEEL_Y := 0.40    # where the suspension holds the wheel centre at rest (measured)
const MAX_ENGINE := 3200.0
const MAX_BRAKE := 40.0
const MAX_STEER := 0.6
const TOP_SPEED := 26.0  # m/s (~95 km/h)

var driver: Node = null
var cam: Camera3D
var cam_yaw := 0.0
var cam_pitch := 0.0
var wheels: Array[VehicleWheel3D] = []
var steering_wheel: Node3D
var headlights: Array[SpotLight3D] = []
var headlights_on := false
var engine_audio: AudioStreamPlayer3D
var body_model: Node3D
var _steer := 0.0
var _sw_basis := Basis()
var _flip_t := 0.0


func _ready() -> void:
	mass = 1700.0
	center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
	center_of_mass = Vector3(0, 0.3, 0.05)   # low, so hard turns don't roll it
	can_sleep = true
	add_to_group("vehicle")

	body_model = Assets.model("pickup.glb")
	add_child(body_model)
	# sit the body so its wheel arches line up with where the suspension holds the wheels
	var dy := REST_WHEEL_Y - MODEL_WHEEL_Y
	body_model.position.y = dy
	Assets.set_gi_dynamic(body_model)
	_box_shape(Vector3(2.0, 0.7, 5.4), Vector3(0, 0.95 + dy, 0.0))      # lower body + bed sides
	_box_shape(Vector3(1.86, 0.72, 1.3), Vector3(0, 1.66 + dy, 0.38))   # cab
	_box_shape(Vector3(1.8, 0.22, 4.8), Vector3(0, 0.55 + dy, 0.0))     # frame

	var model_wheels := []
	for c in body_model.find_children("Wheel*", "", true, false):
		model_wheels.append(c)
	for spec in [[-FRONT_X, FRONT_Z, true], [FRONT_X, FRONT_Z, true], [-REAR_X, REAR_Z, false], [REAR_X, REAR_Z, false]]:
		var w := VehicleWheel3D.new()
		w.position = Vector3(spec[0], WHEEL_R + 0.12, spec[1])
		w.wheel_radius = WHEEL_R
		w.wheel_rest_length = 0.2
		w.suspension_travel = 0.22
		w.suspension_stiffness = 38.0
		w.suspension_max_force = 18000.0
		w.damping_compression = 0.6
		w.damping_relaxation = 0.85
		w.wheel_friction_slip = 2.4
		w.wheel_roll_influence = 0.05
		w.use_as_steering = spec[2]
		w.use_as_traction = not spec[2]
		add_child(w)
		# hang the model's own wheel (nearest one) on this physics wheel so it spins/steers
		var best: Node3D = null
		var best_d := 1e9
		for mw in model_wheels:
			var d: float = Vector2(mw.position.x, mw.position.z).distance_to(Vector2(spec[0], spec[1]))
			if d < best_d:
				best_d = d
				best = mw
		if best:
			model_wheels.erase(best)
			var b := best.basis
			best.get_parent().remove_child(best)
			w.add_child(best)
			best.transform = Transform3D(b, Vector3.ZERO)
		wheels.append(w)

	steering_wheel = body_model.find_child("SteeringPivot", true, false)
	if steering_wheel:
		_sw_basis = steering_wheel.basis

	cam = Camera3D.new()
	var eye: Node3D = body_model.find_child("DriverView", true, false)
	# driver sits on the left (+X when facing +Z)
	cam.position = (eye.position + Vector3(0, dy, 0)) if eye else Vector3(0.42, 1.63, 0.03)
	cam.rotation.y = PI
	cam.fov = 72.0
	cam.near = 0.03
	add_child(cam)

	for nm in ["HeadlightL", "HeadlightR"]:
		var anchor: Node3D = body_model.find_child(nm, true, false)
		var s := SpotLight3D.new()
		s.light_color = Color(1.0, 0.92, 0.75)
		s.light_energy = 6.0
		s.spot_range = 45.0
		s.spot_angle = 32.0
		s.spot_attenuation = 0.6
		s.shadow_enabled = true
		s.light_volumetric_fog_energy = 1.5
		s.rotation.y = PI  # face +Z (forward)
		s.rotation.x = deg_to_rad(4)
		s.visible = false
		add_child(s)
		if anchor:
			s.position = anchor.position + Vector3(0, dy, 0.1)
		headlights.append(s)

	engine_audio = AudioStreamPlayer3D.new()
	engine_audio.stream = Synth.engine_stream()
	engine_audio.volume_db = -8.0
	engine_audio.position = Vector3(0, 0.9, 1.8)
	add_child(engine_audio)


func _box_shape(size: Vector3, pos: Vector3) -> void:
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size
	cs.shape = bs
	cs.position = pos
	add_child(cs)


# ---------------------------------------------------------- interaction ---
func get_prompt() -> String:
	return "Get in the truck"


func interact(player = null) -> void:
	if driver == null and player:
		enter(player)


func enter(player: Node) -> void:
	driver = player
	player.enter_vehicle(self)
	cam_yaw = 0.0
	cam_pitch = -0.2   # look slightly down so the gauges and hood are in view
	cam.current = true
	engine_audio.play()
	sleeping = false
	if GameState.is_night():
		set_headlights(true)


func exit_truck() -> void:
	if driver == null:
		return
	var p := driver
	# find a free spot beside the truck (driver side first)
	var spots := [Vector3(1.65, 0.2, 0.1), Vector3(-1.65, 0.2, 0.1), Vector3(0, 0.2, -3.6), Vector3(0, 0.2, 3.6), Vector3(0, 2.3, 0)]
	var space := get_world_3d().direct_space_state
	var target := to_global(spots[0])
	for s in spots:
		var g: Vector3 = to_global(s)
		var q := PhysicsShapeQueryParameters3D.new()
		var cap := CapsuleShape3D.new()
		cap.radius = 0.38
		cap.height = 1.8
		q.shape = cap
		q.transform = Transform3D(Basis(), g + Vector3(0, 0.95, 0))
		q.exclude = [get_rid()]
		if space.intersect_shape(q, 1).is_empty():
			target = g
			break
	driver = null
	engine_force = 0.0
	brake = 8.0
	engine_audio.stop()
	p.leave_vehicle(target, global_rotation.y + cam_yaw + PI)


func set_headlights(on: bool) -> void:
	headlights_on = on
	for h in headlights:
		h.visible = on
	(Assets.mat("Headlight") as StandardMaterial3D).emission_energy_multiplier = 8.0 if on else 0.0
	(Assets.mat("Taillight") as StandardMaterial3D).emission_energy_multiplier = 3.0 if on else 0.0


# -------------------------------------------------------------- driving ---
func _input(event: InputEvent) -> void:
	if driver and event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_look(event.relative * 0.0025)


func _unhandled_input(event: InputEvent) -> void:
	if driver == null:
		return
	if event.is_action_pressed("interact"):
		exit_truck()
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("headlights"):
		set_headlights(not headlights_on)


func _look(d: Vector2) -> void:
	cam_yaw = clampf(cam_yaw - d.x, -2.0, 2.0)
	cam_pitch = clampf(cam_pitch - d.y, -1.1, 0.8)


func _physics_process(delta: float) -> void:
	var throttle := 0.0
	var steer_in := 0.0
	var hand := false
	if driver:
		var hud = get_tree().get_first_node_in_group("hud")
		throttle = Input.get_axis("move_back", "move_forward")
		steer_in = Input.get_axis("move_right", "move_left")
		hand = Input.is_action_pressed("jump")
		if hud:
			var mv: Vector2 = hud.move_vector
			if mv.length() > 0.1:
				throttle = -mv.y
				steer_in = -mv.x
			_look(hud.consume_look() * 0.004)
			hand = hand or hud.handbrake_held
	var fwd_speed := linear_velocity.dot(global_transform.basis.z)
	var speed := linear_velocity.length()

	# steering eases in, and gets gentler at speed
	var max_s := MAX_STEER * lerpf(1.0, 0.22, clampf(speed / 16.0, 0, 1))
	_steer = move_toward(_steer, steer_in * max_s, delta * 1.8)
	steering = _steer

	# if it still ends up on its side/roof, set it back on its wheels after a moment
	if global_transform.basis.y.dot(Vector3.UP) < 0.3 and speed < 1.5:
		_flip_t += delta
		if _flip_t > 2.0:
			_flip_t = 0.0
			var yaw := global_rotation.y
			global_transform = Transform3D(Basis(Vector3.UP, yaw), global_position + Vector3(0, 1.2, 0))
			linear_velocity = Vector3.ZERO
			angular_velocity = Vector3.ZERO
	else:
		_flip_t = 0.0

	engine_force = 0.0
	brake = 0.0
	if throttle > 0.05:
		if fwd_speed < -1.0:
			brake = MAX_BRAKE * throttle
		elif fwd_speed < TOP_SPEED:
			engine_force = MAX_ENGINE * throttle
	elif throttle < -0.05:
		if fwd_speed > 1.0:
			brake = MAX_BRAKE * -throttle
		elif fwd_speed > -6.0:
			engine_force = MAX_ENGINE * 0.6 * throttle
	elif driver == null or speed < 0.5:
		brake = 3.0
	if hand:
		brake = MAX_BRAKE * 1.5
		for w in wheels:
			if not w.use_as_steering:
				w.wheel_friction_slip = 1.2
	else:
		for w in wheels:
			w.wheel_friction_slip = 2.4

	if steering_wheel:
		steering_wheel.basis = _sw_basis * Basis(Vector3.UP, _steer * 4.0)

	if driver:
		cam.rotation = Vector3(cam_pitch, PI + cam_yaw, 0)
		var rev := clampf(absf(fwd_speed) / TOP_SPEED, 0, 1)
		engine_audio.pitch_scale = 0.75 + rev * 1.6 + absf(throttle) * 0.15
		engine_audio.volume_db = -10.0 + absf(throttle) * 4.0
