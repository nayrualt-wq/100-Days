extends Node3D
## Sectional garage door. Each of the 4 panels rides along the track: straight up,
## round a curve, then back under the ceiling, like a real roll-up door.

const PANELS := 4
const PANEL_H := 0.65
const VERT_LEN := 2.45
const CURVE_R := 0.25
const TRAVEL := 2.8
const SPEED := 0.38         # open fraction per second

var open_amount := 0.0      # 0 closed .. 1 open
var target := 0.0
var pivots: Array[Node3D] = []
var blocker: StaticBody3D
var audio: AudioStreamPlayer3D


func _ready() -> void:
	add_to_group("garage_door")
	var model := Assets.model("garage_door.glb")
	add_child(model)
	Assets.set_gi_dynamic(model)
	for i in PANELS:
		var p := Node3D.new()
		p.name = "PanelPivot%d" % i
		add_child(p)
		p.position = Vector3(0, i * PANEL_H, 0)
		pivots.append(p)
	# sort meshes into their panel by the index in their name
	var meshes: Array[Node] = model.find_children("*", "MeshInstance3D", true, false)
	for m in meshes:
		var idx := _panel_index(String(m.name))
		(m as Node3D).reparent(pivots[idx], true)

	blocker = StaticBody3D.new()
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(5.0, 2.6, 0.12)
	cs.shape = bs
	cs.position = Vector3(0, 1.3, 0)
	blocker.add_child(cs)
	add_child(blocker)

	audio = AudioStreamPlayer3D.new()
	audio.stream = Synth.rumble_stream()
	audio.volume_db = -6.0
	audio.position = Vector3(0, 2.6, -0.5)
	add_child(audio)
	_apply()


func _panel_index(n: String) -> int:
	if n.begins_with("Handle") or n.begins_with("LockPlate"):
		return 1
	for c in n:
		if c >= "0" and c <= "9":
			return clampi(int(c), 0, PANELS - 1)
	return 0


func get_prompt() -> String:
	return "Close garage door" if target > 0.5 else "Open garage door"


func interact(_player = null) -> void:
	toggle()


func toggle() -> void:
	target = 0.0 if target > 0.5 else 1.0
	if not audio.playing:
		audio.play()


func is_open() -> bool:
	return open_amount > 0.95


func _process(delta: float) -> void:
	if is_equal_approx(open_amount, target):
		if audio.playing:
			audio.stop()
		return
	open_amount = move_toward(open_amount, target, SPEED * delta)
	_apply()


func _track(s: float) -> Vector3:
	# point on the track, as (0, y, z) in door space
	if s <= VERT_LEN:
		return Vector3(0, s, 0)
	var arc := PI * 0.5 * CURVE_R
	if s <= VERT_LEN + arc:
		var phi := (s - VERT_LEN) / CURVE_R
		return Vector3(0, VERT_LEN + CURVE_R * sin(phi), -CURVE_R + CURVE_R * cos(phi))
	return Vector3(0, VERT_LEN + CURVE_R, -CURVE_R - (s - VERT_LEN - arc))


func _apply() -> void:
	var eased := open_amount * open_amount * (3.0 - 2.0 * open_amount)
	var off := eased * TRAVEL
	for i in PANELS:
		var s0 := i * PANEL_H + off
		var a := _track(s0)
		var b := _track(s0 + PANEL_H)
		var d := (b - a).normalized()
		pivots[i].position = a
		pivots[i].rotation = Vector3(atan2(d.z, d.y), 0, 0)
	# solid only while mostly closed
	blocker.process_mode = Node.PROCESS_MODE_INHERIT
	(blocker.get_child(0) as CollisionShape3D).disabled = open_amount > 0.55
