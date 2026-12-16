extends StaticBody3D
## Sleeping skips the night (zombies roam stronger at night - later) and starts a new day.

func _ready() -> void:
	add_child(Assets.model("bed.glb"))
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(1.08, 0.6, 2.1)
	cs.shape = bs
	cs.position = Vector3(0, 0.3, 0)
	add_child(cs)


func get_prompt() -> String:
	if GameState.can_sleep():
		return "Sleep until morning"
	return "Bed  (you can sleep after 18:00)"


func interact(player = null) -> void:
	if not GameState.can_sleep():
		GameState.message.emit("It's too early to sleep. It's %s." % GameState.clock_string())
		return
	var hud = get_tree().get_first_node_in_group("hud")
	if hud:
		hud.sleep_transition()
	else:
		GameState.sleep_until_morning()
