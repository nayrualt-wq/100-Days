extends StaticBody3D
## Wall-mounted door opener button. Front faces +Z.

var target: Node
var lamp: StandardMaterial3D


func _ready() -> void:
	var plate := MeshInstance3D.new()
	var pm := BoxMesh.new()
	pm.size = Vector3(0.12, 0.18, 0.03)
	plate.mesh = pm
	plate.material_override = Assets.mat("Grunge")
	add_child(plate)
	var btn := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.025
	cm.bottom_radius = 0.028
	cm.height = 0.02
	btn.mesh = cm
	btn.rotation_degrees.x = 90
	btn.position = Vector3(0, 0.02, 0.02)
	lamp = StandardMaterial3D.new()
	lamp.albedo_color = Color(0.7, 0.1, 0.05)
	lamp.emission_enabled = true
	lamp.emission = Color(1, 0.2, 0.05)
	lamp.emission_energy_multiplier = 1.5
	btn.material_override = lamp
	add_child(btn)
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(0.2, 0.25, 0.1)
	cs.shape = bs
	add_child(cs)


func get_prompt() -> String:
	return target.get_prompt() if target else ""


func interact(player = null) -> void:
	if target:
		target.interact(player)
