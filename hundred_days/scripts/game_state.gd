extends Node
## Global survival state: clock, day counter, generator power, player stats, save file.
## One life only: dying deletes the save and the run restarts from day 1.

signal day_changed(day: int)
signal power_changed(power: float)
signal generator_changed(on: bool)
signal stats_changed
signal message(text: String)
signal died
signal pause_requested   # app sent to background / window lost focus

const SAVE_PATH := "user://save_100days.json"
const DAY_LENGTH_SEC := 1200.0      # real seconds for a full 24h cycle (20 min)
const POWER_DRAIN_PER_HOUR := 1.5   # % of generator charge used per in-game hour while running
const BATTERY_CHARGE := 25.0        # % restored by one battery
const WAKE_HOUR := 7.0
const TARGET_DAYS := 100

var day := 1
var time_of_day := 8.0
var power := 40.0
var generator_on := true
var hp := 100.0
var food := 80.0
var water := 80.0
var money := 0
var batteries := 0
var dead := false
var paused_clock := false
## Touch controls only on phones/tablets; a touchscreen laptop still uses mouse + keyboard.
var touch_mode := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	touch_mode = OS.has_feature("mobile") or "--touch" in OS.get_cmdline_user_args()
	_setup_input()
	load_game()


func _notification(what: int) -> void:
	match what:
		NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_WM_CLOSE_REQUEST, NOTIFICATION_WM_GO_BACK_REQUEST:
			# phone backgrounded / window closed: keep progress (unless this run is over)
			if not dead:
				save_game()
			pause_requested.emit()
		NOTIFICATION_APPLICATION_FOCUS_OUT:
			if touch_mode:
				pause_requested.emit()


func _process(delta: float) -> void:
	if dead or paused_clock or get_tree().paused:
		return
	advance_hours(delta * 24.0 / DAY_LENGTH_SEC)


func advance_hours(h: float) -> void:
	time_of_day += h
	while time_of_day >= 24.0:
		time_of_day -= 24.0
		day += 1
		day_changed.emit(day)
	if generator_on:
		power = maxf(0.0, power - POWER_DRAIN_PER_HOUR * h)
		power_changed.emit(power)
		if power <= 0.0:
			set_generator(false)
			message.emit("The generator ran out of power.")
	food = maxf(0.0, food - 2.0 * h)
	water = maxf(0.0, water - 3.0 * h)
	if food <= 0.0 or water <= 0.0:
		damage(4.0 * h)
	stats_changed.emit()


func is_night() -> bool:
	return time_of_day < 6.0 or time_of_day >= 20.0


func can_sleep() -> bool:
	return time_of_day >= 18.0 or time_of_day < 6.0


func clock_string() -> String:
	var hh := int(time_of_day)
	var mm := int((time_of_day - hh) * 60.0)
	return "%02d:%02d" % [hh, mm]


func set_generator(on: bool) -> bool:
	if on and power <= 0.0:
		message.emit("The generator is dead. Find batteries.")
		return false
	generator_on = on
	generator_changed.emit(on)
	return true


func insert_battery() -> bool:
	if batteries <= 0:
		return false
	if power >= 100.0:
		message.emit("The generator is fully charged.")
		return false
	batteries -= 1
	power = minf(100.0, power + BATTERY_CHARGE)
	power_changed.emit(power)
	stats_changed.emit()
	message.emit("Battery installed. Generator at %d%%" % int(power))
	return true


func sleep_until_morning() -> void:
	var hours := fposmod(WAKE_HOUR - time_of_day, 24.0)
	advance_hours(hours)
	hp = minf(100.0, hp + 20.0)
	stats_changed.emit()
	save_game()


func damage(amount: float) -> void:
	if dead:
		return
	hp = maxf(0.0, hp - amount)
	stats_changed.emit()
	if hp <= 0.0:
		die()


func heal(amount: float) -> void:
	hp = minf(100.0, hp + amount)
	stats_changed.emit()


func die() -> void:
	dead = true
	delete_save()
	died.emit()


func reset_run() -> void:
	day = 1
	time_of_day = 8.0
	power = 40.0
	generator_on = true
	hp = 100.0
	food = 80.0
	water = 80.0
	money = 0
	batteries = 0
	dead = false


# ------------------------------------------------------------------ save ---
func save_game() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--shot") or a == "--drive_test":
			return   # automated test runs never touch the player's save
	var data := {
		"day": day, "time": time_of_day, "power": power, "gen": generator_on,
		"hp": hp, "food": food, "water": water, "money": money, "batteries": batteries,
	}
	var f := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(data))


func load_game() -> void:
	if not FileAccess.file_exists(SAVE_PATH):
		return
	var f := FileAccess.open(SAVE_PATH, FileAccess.READ)
	var d = JSON.parse_string(f.get_as_text())
	if typeof(d) != TYPE_DICTIONARY:
		return
	day = int(d.get("day", 1))
	time_of_day = float(d.get("time", 8.0))
	power = float(d.get("power", 40.0))
	generator_on = bool(d.get("gen", true))
	hp = float(d.get("hp", 100.0))
	food = float(d.get("food", 80.0))
	water = float(d.get("water", 80.0))
	money = int(d.get("money", 0))
	batteries = int(d.get("batteries", 0))


func delete_save() -> void:
	if FileAccess.file_exists(SAVE_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(SAVE_PATH))


# ----------------------------------------------------------------- input ---
func _setup_input() -> void:
	_bind("move_forward", [KEY_W, KEY_UP])
	_bind("move_back", [KEY_S, KEY_DOWN])
	_bind("move_left", [KEY_A, KEY_LEFT])
	_bind("move_right", [KEY_D, KEY_RIGHT])
	_bind("jump", [KEY_SPACE])
	_bind("sprint", [KEY_SHIFT])
	_bind("interact", [KEY_E])
	_bind("secondary", [KEY_R])
	_bind("attack", [], [MOUSE_BUTTON_LEFT])
	_bind("headlights", [KEY_F])
	_bind("garage_remote", [KEY_G])
	_bind("pause", [KEY_ESCAPE, KEY_P])
	_bind("debug_time", [KEY_K])


func _bind(action: String, keys: Array, buttons: Array = []) -> void:
	if not InputMap.has_action(action):
		InputMap.add_action(action)
	for k in keys:
		var e := InputEventKey.new()
		e.physical_keycode = k
		InputMap.action_add_event(action, e)
	for b in buttons:
		var m := InputEventMouseButton.new()
		m.button_index = b
		InputMap.action_add_event(action, m)
