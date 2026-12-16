extends StaticBody3D
## A car battery lying around. Picking it up adds it to the inventory; install it in the generator.

func _ready() -> void:
	add_child(Assets.model("battery.glb"))
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(0.3, 0.24, 0.2)
	cs.shape = bs
	cs.position = Vector3(0, 0.12, 0)
	add_child(cs)


func get_prompt() -> String:
	return "Pick up battery"


func interact(_player = null) -> void:
	GameState.batteries += 1
	GameState.stats_changed.emit()
	GameState.message.emit("Picked up a battery (%d)" % GameState.batteries)
	queue_free()
