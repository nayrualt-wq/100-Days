extends StaticBody3D
## Battery-fed generator. Powers the garage lights (and later: tools, defenses).
## E = switch on/off, R = install a battery (+25%). Drains slowly while running.

var indicator_mat: StandardMaterial3D
var audio: AudioStreamPlayer3D
var model: Node3D
var _shake := 0.0


func _ready() -> void:
	model = Assets.model("generator.glb")
	add_child(model)
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(1.05, 0.75, 0.66)
	cs.shape = bs
	cs.position = Vector3(0, 0.375, 0)
	add_child(cs)

	indicator_mat = (Assets.mat("Indicator") as StandardMaterial3D).duplicate()
	var ind: MeshInstance3D = model.find_child("Indicator", true, false)
	if ind:
		ind.set_surface_override_material(0, indicator_mat)

	audio = AudioStreamPlayer3D.new()
	audio.stream = Synth.generator_stream()
	audio.volume_db = -10.0
	audio.unit_size = 3.0
	audio.position = Vector3(0, 0.4, 0)
	add_child(audio)

	GameState.generator_changed.connect(func(_on): _refresh())
	GameState.power_changed.connect(func(_p): _refresh())
	_refresh()


func get_prompt() -> String:
	var s := "Generator  %d%%  [%s]\n" % [int(GameState.power), "ON" if GameState.generator_on else "OFF"]
	s += "Turn OFF" if GameState.generator_on else "Turn ON"
	if GameState.batteries > 0:
		s += "      [R] Install battery (%d)" % GameState.batteries
	return s


func interact(_player = null) -> void:
	GameState.set_generator(not GameState.generator_on)


func secondary(_player = null) -> void:
	if GameState.batteries <= 0:
		GameState.message.emit("You have no batteries.")
		return
	GameState.insert_battery()


func _refresh() -> void:
	var on := GameState.generator_on and GameState.power > 0.0
	if on:
		var low := GameState.power < 15.0
		indicator_mat.albedo_color = Color(1.0, 0.25, 0.1) if low else Color(0.2, 1.0, 0.25)
		indicator_mat.emission = indicator_mat.albedo_color
		indicator_mat.emission_energy_multiplier = 4.0
		if not audio.playing:
			audio.play()
	else:
		indicator_mat.emission_energy_multiplier = 0.0
		indicator_mat.albedo_color = Color(0.15, 0.05, 0.05)
		audio.stop()


func _process(delta: float) -> void:
	# a running engine vibrates slightly
	if GameState.generator_on and GameState.power > 0.0:
		_shake += delta * 55.0
		model.position = Vector3(sin(_shake) * 0.0015, absf(sin(_shake * 1.3)) * 0.002, cos(_shake * 0.7) * 0.0012)
		audio.pitch_scale = 0.9 if GameState.power < 15.0 else 1.0
	else:
		model.position = Vector3.ZERO
