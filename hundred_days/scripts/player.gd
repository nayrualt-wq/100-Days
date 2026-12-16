extends CharacterBody3D
## First-person lumberjack. Big guy, a bit slow, swings a baseball bat.
## Desktop: WASD + mouse, Shift sprint, Space jump, E use, R secondary, LMB swing, G garage remote.
## Mobile: on-screen joystick / look pad / buttons (see hud.gd).

const WALK := 3.0
const SPRINT := 5.4
const JUMP := 4.0
const ACCEL := 10.0
const AIR_ACCEL := 2.5
const MOUSE_SENS := 0.0022
const REACH := 2.6
const GRIP_POINT := Vector3(0.23, -0.25, 0.46)  # fist position in the (mirrored) view-model space

var swing_freeze := -1.0  # debug: hold the swing at this phase (screenshots)

var head: Node3D
var cam: Camera3D
var ray: RayCast3D
var viewmodel: Node3D
var vehicle: Node = null
var target: Node = null
var hud: Node = null
var _bob := 0.0
var _swing := -1.0
var _hit_done := false
var _vm_base := Transform3D()
var _sway := Vector2.ZERO
var _shape: CollisionShape3D
var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")


func _ready() -> void:
	add_to_group("player")
	_shape = CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.36
	cap.height = 1.8
	_shape.shape = cap
	_shape.position = Vector3(0, 0.9, 0)
	add_child(_shape)
	floor_snap_length = 0.3
	floor_max_angle = deg_to_rad(50)

	head = Node3D.new()
	head.position = Vector3(0, 1.66, 0)
	add_child(head)
	cam = Camera3D.new()
	cam.fov = 75.0
	cam.near = 0.03
	cam.far = 900.0
	head.add_child(cam)
	cam.current = true

	ray = RayCast3D.new()
	ray.target_position = Vector3(0, 0, -REACH)
	ray.collide_with_areas = true
	ray.add_exception(self)
	cam.add_child(ray)

	viewmodel = Assets.model("viewmodel.glb")
	cam.add_child(viewmodel)
	# the model was authored looking down Blender -Y; mirror Z so it sits in front, right-handed
	viewmodel.scale = Vector3(1, 1, -1)
	viewmodel.position = Vector3.ZERO
	_vm_base = viewmodel.transform
	Assets.set_shadow_mode(viewmodel, GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
	Assets.set_gi_dynamic(viewmodel)
	if not GameState.touch_mode:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


## Mouse lock + mouse look run in _input so no UI element can swallow them.
func _input(event: InputEvent) -> void:
	if GameState.dead or GameState.touch_mode:
		return
	if event is InputEventMouseButton and event.pressed and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		get_viewport().set_input_as_handled()
		return
	if vehicle == null and event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_look(event.relative * MOUSE_SENS)


func _unhandled_input(event: InputEvent) -> void:
	if GameState.dead:
		return
	# on phones every touch also arrives as an emulated mouse click: only the on-screen
	# buttons may trigger actions, otherwise looking around would swing the bat
	if GameState.touch_mode and event is InputEventMouseButton:
		return
	if event.is_action_pressed("garage_remote"):
		_garage_remote()
	if event.is_action_pressed("debug_time") and OS.is_debug_build():
		GameState.advance_hours(1.0)
		GameState.message.emit("Debug: +1 hour (%s)" % GameState.clock_string())
	if vehicle:
		return
	if event.is_action_pressed("interact"):
		if target:
			target.interact(self)
			get_viewport().set_input_as_handled()
	elif event.is_action_pressed("secondary"):
		if target and target.has_method("secondary"):
			target.secondary(self)
	elif event.is_action_pressed("attack") and (Input.mouse_mode == Input.MOUSE_MODE_CAPTURED or GameState.touch_mode):
		swing()


func _look(d: Vector2) -> void:
	rotate_y(-d.x)
	head.rotation.x = clampf(head.rotation.x - d.y, deg_to_rad(-85), deg_to_rad(85))
	_sway += d * 6.0


func _garage_remote() -> void:
	var door: Node3D = null
	for g in get_tree().get_nodes_in_group("garage_door"):
		door = g
	if door == null:
		return
	if door.global_position.distance_to(global_position) > 60.0:
		GameState.message.emit("Too far away for the garage remote.")
		return
	door.toggle()


func swing() -> void:
	if _swing < 0.0:
		_swing = 0.0
		_hit_done = false


func _physics_process(delta: float) -> void:
	if hud == null:
		hud = get_tree().get_first_node_in_group("hud")
	if vehicle:
		global_position = vehicle.global_position
		return
	if GameState.dead:
		velocity = Vector3.ZERO
		return

	var input := Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	var sprint := Input.is_action_pressed("sprint")
	if hud:
		var mv: Vector2 = hud.move_vector
		if mv.length() > 0.05:
			input = mv
			sprint = sprint or mv.length() > 0.95
		_look(hud.consume_look() * 0.004)
	var dir := (transform.basis * Vector3(input.x, 0, input.y))
	dir.y = 0
	var speed := SPRINT if sprint and input.y < 0.1 else WALK
	var want := dir * speed

	if not is_on_floor():
		velocity.y -= _gravity * delta
	elif Input.is_action_just_pressed("jump"):
		velocity.y = JUMP
	var a := ACCEL if is_on_floor() else AIR_ACCEL
	velocity.x = move_toward(velocity.x, want.x, a * delta * speed)
	velocity.z = move_toward(velocity.z, want.z, a * delta * speed)
	move_and_slide()

	# head bob
	var hv := Vector2(velocity.x, velocity.z).length()
	if is_on_floor() and hv > 0.3:
		_bob += delta * hv * 2.1
	else:
		_bob = lerpf(_bob, roundf(_bob / PI) * PI, delta * 6.0)
	cam.position = Vector3(cos(_bob) * 0.025, absf(sin(_bob)) * 0.045, 0)

	_update_target()
	_update_viewmodel(delta, hv)


func _update_target() -> void:
	var t: Node = null
	if ray.is_colliding():
		t = Assets.find_interactable(ray.get_collider())
	target = t
	if hud:
		hud.set_prompt(t.get_prompt() if t and t.has_method("get_prompt") else "")


func _update_viewmodel(delta: float, hv: float) -> void:
	_sway = _sway.lerp(Vector2.ZERO, delta * 8.0)
	var xf := _vm_base
	var bob_off := Vector3(cos(_bob) * 0.012, -absf(sin(_bob)) * 0.016, 0) * clampf(hv / 3.0, 0, 1.5)
	xf.origin += bob_off + Vector3(-_sway.x * 0.03, _sway.y * 0.03, 0)
	if _swing >= 0.0:
		_swing += delta / 0.5
		var s := _swing if swing_freeze < 0.0 else swing_freeze
		# wind-up (0-0.25), strike (0.25-0.5), recover (0.5-1)
		var strike := 0.0
		if s < 0.25:
			strike = -0.3 * (s / 0.25)
		elif s < 0.5:
			strike = lerpf(-0.3, 1.0, (s - 0.25) / 0.25)
		else:
			strike = lerpf(1.0, 0.0, (s - 0.5) / 0.5)
		# pivot round the fist: bat tip chops forward and across to the left
		var rot := Basis(Vector3.BACK, strike * 1.15) * Basis(Vector3.RIGHT, -strike * 0.75)
		var pivot := xf * GRIP_POINT
		xf = Transform3D(rot, pivot - rot * pivot) * xf
		xf.origin += Vector3(-strike * 0.14, strike * 0.06, -strike * 0.08)
		if s >= 0.4 and not _hit_done:
			_hit_done = true
			_do_hit()
		if _swing >= 1.0 and swing_freeze < 0.0:
			_swing = -1.0
	viewmodel.transform = xf


func _do_hit() -> void:
	var fwd := -cam.global_transform.basis.z
	for z in get_tree().get_nodes_in_group("zombie"):
		var to: Vector3 = (z.global_position + Vector3(0, 1.0, 0)) - cam.global_position
		if to.length() < 2.4 and fwd.dot(to.normalized()) > 0.55:
			z.take_hit(fwd, 1)


# ------------------------------------------------------------- vehicles ---
func enter_vehicle(v: Node) -> void:
	vehicle = v
	velocity = Vector3.ZERO
	_shape.disabled = true
	viewmodel.visible = false
	if hud == null:
		hud = get_tree().get_first_node_in_group("hud")
	if hud:
		hud.set_prompt("")
		hud.set_driving(true)


func leave_vehicle(pos: Vector3, yaw: float) -> void:
	vehicle = null
	global_position = pos
	rotation = Vector3(0, yaw, 0)
	head.rotation.x = 0.0
	_shape.disabled = false
	viewmodel.visible = true
	cam.current = true
	if hud == null:
		hud = get_tree().get_first_node_in_group("hud")
	if hud:
		hud.set_driving(false)
