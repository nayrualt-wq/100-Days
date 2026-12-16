extends Node3D
## The player's home: an old cinderblock garage with a tiny back bedroom.
## Interior spans x -3.5..3.5, z 0 (door) .. -12.5 (back). Bedroom is z -9..-12.5.

const GarageDoor := preload("res://scripts/garage_door.gd")
const Generator := preload("res://scripts/generator.gd")
const Bed := preload("res://scripts/bed.gd")
const Battery := preload("res://scripts/battery_pickup.gd")
const WallButton := preload("res://scripts/wall_button.gd")

var lights: Array[OmniLight3D] = []
var light_base_energy: Array[float] = []
var door: Node3D
var generator: Node3D
var _flicker_t := 0.0


func _ready() -> void:
	var shell := Assets.model("garage.glb")
	add_child(shell)
	Assets.add_static_collision(shell, PackedStringArray(["Bulb", "Hose", "ExtCord", "OilPan", "Rug", "Jar", "Mug", "Candle", "Book"]))

	# light fixtures -> real lights, driven by generator power
	for spec in [["Bulb_0", 7.5, 2.6], ["Bulb_1", 7.5, 2.6], ["Bulb_2", 5.0, 1.6]]:
		var b: Node3D = shell.find_child(spec[0], true, false)
		if b == null:
			continue
		var l := OmniLight3D.new()
		l.light_color = Color(1.0, 0.76, 0.48)
		l.omni_range = spec[1]
		l.light_energy = spec[2]
		l.omni_attenuation = 1.2
		l.shadow_enabled = true
		l.shadow_bias = 0.05
		l.light_volumetric_fog_energy = 0.6
		add_child(l)
		l.global_position = b.global_position + Vector3(0, -0.08, 0)
		lights.append(l)
		light_base_energy.append(spec[2])

	door = GarageDoor.new()
	add_child(door)

	generator = Generator.new()
	add_child(generator)
	generator.position = Vector3(3.05, 0, -6.0)
	generator.rotation_degrees.y = -90.0

	var bed := Bed.new()
	add_child(bed)
	bed.position = Vector3(-2.85, 0, -11.35)

	# a wall button next to the door to open/close it from inside
	var btn := WallButton.new()
	btn.target = door
	add_child(btn)
	btn.position = Vector3(3.47, 1.3, -0.5)
	btn.rotation_degrees.y = -90.0

	# batteries lying around for testing the power loop
	for p in [Vector3(-3.1, 0.92, -1.45), Vector3(2.4, 0.0, -7.6)]:
		var bat := Battery.new()
		add_child(bat)
		bat.position = p
		bat.rotation_degrees.y = randf_range(0, 360)

	GameState.generator_changed.connect(func(_on): _update_lights())
	GameState.power_changed.connect(func(_p): _update_lights())
	_update_lights()


func _update_lights() -> void:
	var on := GameState.generator_on and GameState.power > 0.0
	for i in lights.size():
		lights[i].visible = on
	var bulb := Assets.mat("Bulb") as StandardMaterial3D
	bulb.emission_energy_multiplier = 6.0 if on else 0.0


func _process(delta: float) -> void:
	# weak generator -> flickering bulbs
	if not (GameState.generator_on and GameState.power > 0.0):
		return
	if GameState.power < 15.0:
		_flicker_t -= delta
		if _flicker_t <= 0.0:
			_flicker_t = randf_range(0.03, 0.25)
			var k := 1.0 if randf() > 0.3 else randf_range(0.1, 0.5)
			for i in lights.size():
				lights[i].light_energy = light_base_energy[i] * k
	else:
		for i in lights.size():
			lights[i].light_energy = light_base_energy[i]
