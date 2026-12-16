extends CharacterBody3D
## A roaming walker. For now it only wanders (no player detection yet).
## The model is made of joint-pivoted parts, animated procedurally here.

@export var roam_center := Vector3(0, 0, 25)
@export var roam_size := Vector2(60, 30)
const SPEED := 0.75
const MAX_HP := 3

var hp := MAX_HP
var model: Node3D
var parts := {}
var rest := {}
var _phase := 0.0
var _target := Vector3.ZERO
var _idle := 0.0
var _hit_t := 0.0
var _hit_dir := Vector3.ZERO
var _dead_t := -1.0
var _groan: AudioStreamPlayer3D
var _groan_cd := 4.0
var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")


func _ready() -> void:
	add_to_group("zombie")
	model = Assets.model("zombie.glb")
	add_child(model)
	Assets.set_gi_dynamic(model)
	for n in ["Hips", "Spine", "Neck", "Head", "ArmL", "ArmR", "ForearmL", "ForearmR", "LegL", "LegR", "ShinL", "ShinR"]:
		var p: Node3D = model.find_child(n, true, false)
		if p:
			parts[n] = p
			rest[n] = p.basis
	var cs := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.3
	cap.height = 1.75
	cs.shape = cap
	cs.position = Vector3(0, 0.875, 0)
	add_child(cs)
	_groan = AudioStreamPlayer3D.new()
	_groan.stream = Synth.groan_stream()
	_groan.unit_size = 4.0
	_groan.volume_db = -4.0
	_groan.position = Vector3(0, 1.6, 0)
	add_child(_groan)
	_phase = randf() * TAU
	_pick_target()


func _pick_target() -> void:
	_target = roam_center + Vector3(randf_range(-0.5, 0.5) * roam_size.x, 0, randf_range(-0.5, 0.5) * roam_size.y)


func take_hit(dir: Vector3, dmg: int) -> void:
	if _dead_t >= 0.0:
		return
	hp -= dmg
	_hit_t = 0.35
	_hit_dir = Vector3(dir.x, 0, dir.z).normalized()
	velocity += _hit_dir * 3.0
	if hp <= 0:
		_dead_t = 0.0


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y -= _gravity * delta
	else:
		velocity.y = 0.0

	if _dead_t >= 0.0:
		_die_anim(delta)
		velocity.x = move_toward(velocity.x, 0, delta * 6)
		velocity.z = move_toward(velocity.z, 0, delta * 6)
		move_and_slide()
		return

	var walking := false
	if _hit_t > 0.0:
		_hit_t -= delta
		velocity.x = move_toward(velocity.x, 0, delta * 8)
		velocity.z = move_toward(velocity.z, 0, delta * 8)
	elif _idle > 0.0:
		_idle -= delta
		velocity.x = 0
		velocity.z = 0
	else:
		var to := _target - global_position
		to.y = 0
		if to.length() < 0.8:
			_idle = randf_range(2.0, 6.0)
			_pick_target()
		else:
			var d := to.normalized()
			var yaw := atan2(d.x, d.z)
			rotation.y = lerp_angle(rotation.y, yaw, delta * 1.2)
			var fwd := Vector3(sin(rotation.y), 0, cos(rotation.y))
			# lurching gait: speed pulses with each step
			var lurch := 0.55 + 0.45 * absf(sin(_phase))
			velocity.x = fwd.x * SPEED * lurch
			velocity.z = fwd.z * SPEED * lurch
			walking = true
	move_and_slide()
	if walking and get_slide_collision_count() > 0 and get_real_velocity().length() < 0.1:
		_pick_target()

	_animate(delta, walking)

	_groan_cd -= delta
	if _groan_cd <= 0.0:
		_groan_cd = randf_range(6.0, 14.0)
		_groan.pitch_scale = randf_range(0.8, 1.15)
		_groan.play()


func _rot(n: String, x: float, y := 0.0, z := 0.0) -> void:
	if parts.has(n):
		parts[n].basis = rest[n] * Basis.from_euler(Vector3(x, y, z))


func _animate(delta: float, walking: bool) -> void:
	if walking:
		_phase += delta * 3.4
	var w := 1.0 if walking else 0.15
	var s := sin(_phase)
	var hit := clampf(_hit_t / 0.35, 0, 1)
	# arms reach forward, slightly uneven
	_rot("ArmL", -1.35 + sin(_phase * 0.5) * 0.08, 0.1, -0.08)
	_rot("ArmR", -1.15 + cos(_phase * 0.5 + 1.0) * 0.1, -0.1, 0.12)
	_rot("ForearmL", -0.25 + s * 0.05)
	_rot("ForearmR", -0.45 - s * 0.05)
	# legs: stiff shuffle, right leg drags a little
	_rot("LegL", s * 0.38 * w)
	_rot("LegR", -s * 0.26 * w)
	_rot("ShinL", maxf(0.0, -s) * 0.55 * w)
	_rot("ShinR", maxf(0.0, s) * 0.3 * w + 0.05)
	_rot("Hips", 0, s * 0.08 * w, s * 0.05 * w)
	_rot("Spine", -hit * 0.5, -s * 0.12 * w, sin(_phase * 0.5) * 0.08 + hit * 0.2)
	_rot("Head", sin(_phase * 0.37) * 0.15 + 0.1, sin(_phase * 0.23) * 0.3, 0.35 + sin(_phase * 0.5) * 0.1)
	model.position.y = -absf(s) * 0.03 * w


func _die_anim(delta: float) -> void:
	_dead_t += delta
	var t := clampf(_dead_t / 0.9, 0, 1)
	model.rotation.x = -t * t * PI * 0.5
	model.position.y = 0.12 * t
	if _dead_t > 12.0:
		# respawn somewhere else in the roam area
		hp = MAX_HP
		_dead_t = -1.0
		model.rotation = Vector3.ZERO
		model.position = Vector3.ZERO
		_pick_target()
		global_position = _target + Vector3(0, 0.5, 0)
		_pick_target()
