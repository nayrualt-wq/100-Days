extends CanvasLayer
## HUD: day/clock, survival stats, generator power, interaction prompt, messages,
## sleep fade, death screen, and on-screen touch controls for mobile.

var move_vector := Vector2.ZERO
var handbrake_held := false
var _look_accum := Vector2.ZERO

var day_label: Label
var clock_label: Label
var bars := {}
var gen_label: Label
var inv_label: Label
var prompt_label: Label
var msg_box: VBoxContainer
var fade: ColorRect
var fade_label: Label
var hint_label: Label
var crosshair: Control
var death_panel: Control
var touch_root: Control
var touch_enabled := false
var _driving := false

# touch tracking
var _stick_idx := -1
var _stick_origin := Vector2.ZERO
var _look_idx := -1
var _look_last := Vector2.ZERO
var stick_base: Panel
var stick_knob: Panel
var _buttons: Array[TouchScreenButton] = []
var status_panel: PanelContainer
var pause_panel: Control
var controls_label: Label
var _safe_l := 0.0   # notch / home-indicator margins, in canvas units
var _safe_r := 0.0
var _safe_b := 0.0

const UI_FONT_COLOR := Color(0.92, 0.9, 0.85)


func _ready() -> void:
	add_to_group("hud")
	layer = 10
	process_mode = Node.PROCESS_MODE_ALWAYS
	touch_enabled = GameState.touch_mode
	_build_status()
	_build_center()
	_build_overlays()
	if touch_enabled:
		_build_touch()
	_build_pause()
	_ignore_mouse(self)
	GameState.pause_requested.connect(func(): if not GameState.dead: set_paused(true))
	get_viewport().size_changed.connect(_apply_safe_area)
	_apply_safe_area()
	GameState.stats_changed.connect(_refresh)
	GameState.power_changed.connect(func(_p): _refresh())
	GameState.generator_changed.connect(func(_o): _refresh())
	GameState.message.connect(show_message)
	GameState.day_changed.connect(func(d): show_message("Day %d" % d))
	GameState.died.connect(_on_died)
	_refresh()


## HUD widgets must never swallow the click that locks the mouse.
func _ignore_mouse(n: Node) -> void:
	if n is Control and not (n is BaseButton):
		(n as Control).mouse_filter = Control.MOUSE_FILTER_IGNORE
	for c in n.get_children():
		_ignore_mouse(c)


func _panel_style(alpha := 0.45) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.04, 0.04, 0.04, alpha)
	sb.set_corner_radius_all(6)
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 10
	sb.content_margin_bottom = 10
	return sb


func _label(text: String, size: int, color := UI_FONT_COLOR) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.8))
	l.add_theme_constant_override("shadow_offset_x", 1)
	l.add_theme_constant_override("shadow_offset_y", 2)
	return l


func _build_status() -> void:
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", _panel_style())
	panel.position = Vector2(20, 20)
	add_child(panel)
	status_panel = panel
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	panel.add_child(v)
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 16)
	v.add_child(top)
	day_label = _label("DAY 1", 30, Color(0.95, 0.85, 0.6))
	top.add_child(day_label)
	clock_label = _label("08:00", 20)
	clock_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	top.add_child(clock_label)
	for spec in [["hp", "HEALTH", Color(0.75, 0.15, 0.12)], ["food", "FOOD", Color(0.8, 0.5, 0.15)],
			["water", "WATER", Color(0.2, 0.5, 0.85)], ["power", "GENERATOR", Color(0.9, 0.75, 0.15)]]:
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 8)
		var name_l := _label(spec[1], 13)
		name_l.custom_minimum_size = Vector2(92, 0)
		row.add_child(name_l)
		var pb := ProgressBar.new()
		pb.custom_minimum_size = Vector2(190, 14)
		pb.show_percentage = false
		pb.max_value = 100
		var bg := StyleBoxFlat.new()
		bg.bg_color = Color(0.1, 0.1, 0.1, 0.8)
		bg.set_corner_radius_all(3)
		var fg := StyleBoxFlat.new()
		fg.bg_color = spec[2]
		fg.set_corner_radius_all(3)
		pb.add_theme_stylebox_override("background", bg)
		pb.add_theme_stylebox_override("fill", fg)
		pb.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		row.add_child(pb)
		v.add_child(row)
		bars[spec[0]] = pb
		if spec[0] == "power":
			gen_label = _label("ON", 13)
			row.add_child(gen_label)
	inv_label = _label("", 14)
	v.add_child(inv_label)


func _build_center() -> void:
	crosshair = Control.new()
	crosshair.set_anchors_preset(Control.PRESET_CENTER)
	add_child(crosshair)
	var dot := ColorRect.new()
	dot.color = Color(1, 1, 1, 0.75)
	dot.size = Vector2(4, 4)
	dot.position = Vector2(-2, -2)
	crosshair.add_child(dot)

	prompt_label = _label("", 22)
	prompt_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	prompt_label.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
	prompt_label.offset_top = -200
	prompt_label.offset_bottom = -130
	prompt_label.offset_left = -500
	prompt_label.offset_right = 500
	add_child(prompt_label)

	msg_box = VBoxContainer.new()
	msg_box.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
	msg_box.offset_top = 30
	msg_box.offset_left = -400
	msg_box.offset_right = 400
	msg_box.alignment = BoxContainer.ALIGNMENT_BEGIN
	add_child(msg_box)

	hint_label = _label("", 15, Color(0.85, 0.85, 0.8, 0.8))
	hint_label.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	hint_label.offset_left = 20
	hint_label.offset_top = -70
	hint_label.offset_bottom = -16
	add_child(hint_label)
	_update_hint()


func _build_overlays() -> void:
	fade = ColorRect.new()
	fade.color = Color(0, 0, 0, 0)
	fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(fade)
	fade_label = _label("", 54, Color(0.95, 0.85, 0.6))
	fade_label.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	fade_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	fade_label.offset_left = -400
	fade_label.offset_right = 400
	fade_label.modulate.a = 0
	add_child(fade_label)

	death_panel = Control.new()
	death_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	death_panel.visible = false
	add_child(death_panel)
	var bg := ColorRect.new()
	bg.color = Color(0.15, 0.0, 0.0, 0.85)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	death_panel.add_child(bg)
	var v := VBoxContainer.new()
	v.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	v.offset_left = -300
	v.offset_right = 300
	v.offset_top = -120
	v.offset_bottom = 120
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	death_panel.add_child(v)
	var t := _label("YOU DIED", 64, Color(0.85, 0.1, 0.08))
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(t)
	var st := _label("", 20)
	st.name = "Sub"
	st.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(st)
	var b := Button.new()
	b.text = "Start over from Day 1"
	b.add_theme_font_size_override("font_size", 24)
	b.pressed.connect(func():
		GameState.reset_run()
		get_tree().paused = false
		get_tree().reload_current_scene())
	v.add_child(b)


func _update_hint() -> void:
	if touch_enabled:
		hint_label.text = ""
	elif _driving:
		hint_label.text = "W/S drive   A/D steer   Space handbrake   F headlights   G garage door   E get out   Esc pause"
	else:
		hint_label.text = "WASD move   Shift sprint   E use   R alt-use   LMB swing   G garage door   Esc pause"


const CONTROLS_PC := """ON FOOT
WASD / arrows    move
Mouse    look
Shift    sprint
Space    jump
Left mouse    swing the bat
E    use / pick up / get in
R    alternate use (e.g. switch generator)
G    garage door remote

DRIVING
W / S    accelerate / brake & reverse
A / D    steer
Space    handbrake
F    headlights
G    garage door remote
E    get out

Esc / P    pause"""

const CONTROLS_TOUCH := """ON FOOT
Left thumb (drag anywhere on the left)    move
Right thumb (drag on the right)    look
SWING    swing the bat
USE    use / pick up / get in
ALT    alternate use (e.g. switch generator)
RUN (hold)    sprint
JUMP    jump
DOOR    garage door remote

DRIVING
Left stick up / down    accelerate / brake & reverse
Left stick left / right    steer
BRAKE    handbrake
LIGHTS    headlights
USE    get out

II (top right)    pause"""


# --------------------------------------------------------------- pause ---
func _build_pause() -> void:
	pause_panel = Control.new()
	pause_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	pause_panel.visible = false
	add_child(pause_panel)
	var bg := ColorRect.new()
	bg.color = Color(0.02, 0.02, 0.03, 0.78)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	pause_panel.add_child(bg)
	var h := HBoxContainer.new()
	h.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	h.offset_left = -560
	h.offset_right = 560
	h.offset_top = -330
	h.offset_bottom = 330
	h.add_theme_constant_override("separation", 60)
	pause_panel.add_child(h)
	var v := VBoxContainer.new()
	v.custom_minimum_size = Vector2(380, 0)
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override("separation", 18)
	h.add_child(v)
	var t := _label("PAUSED", 60, Color(0.95, 0.85, 0.6))
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(t)
	var day := _label("", 20)
	day.name = "DayInfo"
	day.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(day)
	v.add_child(_menu_button("Resume", func(): set_paused(false)))
	v.add_child(_menu_button("Save game", func():
		GameState.save_game()
		show_message("Game saved.")))
	if not OS.has_feature("ios") and not OS.has_feature("web"):
		v.add_child(_menu_button("Save & quit", func():
			GameState.save_game()
			get_tree().quit()))
	var cp := PanelContainer.new()
	cp.add_theme_stylebox_override("panel", _panel_style(0.55))
	cp.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	h.add_child(cp)
	controls_label = _label(CONTROLS_TOUCH if touch_enabled else CONTROLS_PC, 17)
	cp.add_child(controls_label)


func _menu_button(text: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(360, 72)
	b.add_theme_font_size_override("font_size", 28)
	for st in ["normal", "hover", "pressed", "focus"]:
		var sb := StyleBoxFlat.new()
		sb.bg_color = {"normal": Color(0.12, 0.11, 0.1, 0.9), "hover": Color(0.25, 0.2, 0.14, 0.95),
			"pressed": Color(0.4, 0.3, 0.16, 1.0), "focus": Color(0.12, 0.11, 0.1, 0.9)}[st]
		sb.set_corner_radius_all(8)
		sb.border_color = Color(0.95, 0.85, 0.6, 0.35)
		sb.set_border_width_all(2)
		b.add_theme_stylebox_override(st, sb)
	b.pressed.connect(cb)
	return b


func set_paused(on: bool) -> void:
	if GameState.dead or pause_panel == null:
		return
	get_tree().paused = on
	pause_panel.visible = on
	if touch_root:
		touch_root.visible = not on
	if on:
		(pause_panel.find_child("DayInfo", true, false) as Label).text = \
			"Day %d of %d   %s" % [GameState.day, GameState.TARGET_DAYS, GameState.clock_string()]
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		move_vector = Vector2.ZERO
		_stick_idx = -1
		_look_idx = -1
	elif not touch_enabled:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("pause") and not GameState.dead:
		set_paused(not get_tree().paused)
		get_viewport().set_input_as_handled()


func _apply_safe_area() -> void:
	_safe_l = 0.0
	_safe_r = 0.0
	_safe_b = 0.0
	if OS.has_feature("mobile"):
		var win := Vector2(DisplayServer.window_get_size())
		var safe := Rect2(DisplayServer.get_display_safe_area())
		var vs := get_viewport().get_visible_rect().size
		if win.x > 0 and safe.size.x > 0:
			var k := vs.x / win.x
			_safe_l = safe.position.x * k
			_safe_r = (win.x - safe.end.x) * k
			_safe_b = (win.y - safe.end.y) * k
	status_panel.position = Vector2(20 + _safe_l, 20)
	if touch_root:
		_layout_buttons()


# ------------------------------------------------------------- updates ---
func _refresh() -> void:
	day_label.text = "DAY %d" % GameState.day
	bars["hp"].value = GameState.hp
	bars["food"].value = GameState.food
	bars["water"].value = GameState.water
	bars["power"].value = GameState.power
	gen_label.text = ("ON" if GameState.generator_on else "OFF") + "  %d%%" % int(GameState.power)
	inv_label.text = "Batteries: %d     Money: $%d" % [GameState.batteries, GameState.money]


func _process(_delta: float) -> void:
	var night := GameState.is_night()
	clock_label.text = GameState.clock_string() + ("  NIGHT" if night else "")
	clock_label.add_theme_color_override("font_color", Color(0.55, 0.65, 1.0) if night else UI_FONT_COLOR)


func set_prompt(text: String) -> void:
	if text == "":
		prompt_label.text = ""
		return
	var key := "USE" if touch_enabled else "[E]"
	prompt_label.text = "%s  %s" % [key, text]


func set_driving(on: bool) -> void:
	_driving = on
	crosshair.visible = not on
	_update_hint()
	for b in _buttons:
		var only: String = b.get_meta("only", "")
		b.visible = only == "" or (only == "drive") == on


func show_message(text: String) -> void:
	var l := _label(text, 20)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	msg_box.add_child(l)
	var tw := create_tween()
	tw.tween_interval(3.0)
	tw.tween_property(l, "modulate:a", 0.0, 1.0)
	tw.tween_callback(l.queue_free)


func consume_look() -> Vector2:
	var v := _look_accum
	_look_accum = Vector2.ZERO
	return v


func sleep_transition() -> void:
	var tw := create_tween()
	tw.tween_property(fade, "color:a", 1.0, 1.2)
	tw.tween_callback(func():
		GameState.sleep_until_morning()
		fade_label.text = "DAY %d" % GameState.day)
	tw.tween_property(fade_label, "modulate:a", 1.0, 0.6)
	tw.tween_interval(1.4)
	tw.tween_property(fade_label, "modulate:a", 0.0, 0.6)
	tw.tween_property(fade, "color:a", 0.0, 1.2)


func _on_died() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	(death_panel.find_child("Sub", true, false) as Label).text = "You survived until day %d.\nYour save has been deleted." % GameState.day
	death_panel.visible = true


# --------------------------------------------------------------- touch ---
func _round_panel(r: float, col: Color) -> Panel:
	var p := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = col
	sb.set_corner_radius_all(int(r))
	p.add_theme_stylebox_override("panel", sb)
	p.size = Vector2(r * 2, r * 2)
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return p


func _build_touch() -> void:
	touch_root = Control.new()
	touch_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	touch_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(touch_root)
	stick_base = _round_panel(90, Color(1, 1, 1, 0.12))
	stick_knob = _round_panel(42, Color(1, 1, 1, 0.35))
	touch_root.add_child(stick_base)
	touch_root.add_child(stick_knob)
	_place_stick(Vector2(200, get_viewport().get_visible_rect().size.y - 200))
	# [label, action, top-left offset from the corner, diameter, walk/drive/"" (both), corner]
	var specs := [
		["SWING", "attack", Vector2(-230, -230), 170, "walk", "br"],
		["RUN", "sprint", Vector2(-200, -370), 112, "walk", "br"],
		["JUMP", "jump", Vector2(-395, -140), 112, "walk", "br"],
		["ALT", "secondary", Vector2(-520, -110), 92, "walk", "br"],
		["BRAKE", "jump", Vector2(-230, -230), 170, "drive", "br"],
		["LIGHTS", "headlights", Vector2(-395, -140), 112, "drive", "br"],
		["USE", "interact", Vector2(-350, -320), 120, "", "br"],
		["II", "pause", Vector2(-110, 22), 84, "", "tr"],
		["DOOR", "garage_remote", Vector2(-112, 130), 92, "", "tr"],
	]
	for s in specs:
		var b := TouchScreenButton.new()
		var d: int = s[3]
		b.texture_normal = _disc(d, 0.26)
		b.texture_pressed = _disc(d, 0.55)
		b.action = s[1]
		b.passby_press = false
		b.set_meta("offset", s[2])
		b.set_meta("size", d)
		b.set_meta("only", s[4])
		b.set_meta("corner", s[5])
		var l := _label(s[0], 18 if d >= 110 else 15)
		l.position = Vector2(0, d * 0.5 - 13)
		l.size = Vector2(d, 26)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		b.add_child(l)
		touch_root.add_child(b)
		_buttons.append(b)
	_layout_buttons()
	get_viewport().size_changed.connect(_layout_buttons)
	set_driving(false)


func _disc(d: int, alpha: float) -> GradientTexture2D:
	var tex := GradientTexture2D.new()
	tex.width = d
	tex.height = d
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(1.0, 0.5)
	var g := Gradient.new()
	g.set_color(0, Color(1, 1, 1, alpha * 0.8))
	g.set_color(1, Color(1, 1, 1, 0.0))
	g.add_point(0.9, Color(1, 1, 1, alpha))
	g.add_point(0.93, Color(1, 1, 1, alpha * 1.6))
	g.add_point(0.97, Color(1, 1, 1, 0.0))
	tex.gradient = g
	return tex


func _layout_buttons() -> void:
	var vs := get_viewport().get_visible_rect().size
	for b in _buttons:
		var o: Vector2 = b.get_meta("offset")
		if b.get_meta("corner") == "tr":
			b.position = Vector2(vs.x - _safe_r, 0) + o
		else:
			b.position = Vector2(vs.x - _safe_r, vs.y - _safe_b) + o
	if _stick_idx < 0 and stick_base:
		_place_stick(Vector2(210 + _safe_l, vs.y - 210 - _safe_b))


func _place_stick(center: Vector2) -> void:
	stick_base.position = center - stick_base.size * 0.5
	stick_knob.position = center - stick_knob.size * 0.5


func _over_button(p: Vector2) -> bool:
	for b in _buttons:
		var d: float = b.get_meta("size")
		if b.visible and Rect2(b.position, Vector2(d, d)).grow(10).has_point(p):
			return true
	return false


func _input(event: InputEvent) -> void:
	if not touch_enabled or get_tree().paused:
		return
	var half := get_viewport().get_visible_rect().size.x * 0.5
	if event is InputEventScreenTouch:
		if event.pressed:
			if event.position.x < half and _stick_idx < 0:
				_stick_idx = event.index
				_stick_origin = event.position
				_place_stick(event.position)
			elif event.position.x >= half and _look_idx < 0 and not _over_button(event.position):
				_look_idx = event.index
				_look_last = event.position
		else:
			if event.index == _stick_idx:
				_stick_idx = -1
				move_vector = Vector2.ZERO
				_layout_buttons()
			elif event.index == _look_idx:
				_look_idx = -1
	elif event is InputEventScreenDrag:
		if event.index == _stick_idx:
			var d: Vector2 = event.position - _stick_origin
			d = d.limit_length(90.0)
			move_vector = d / 90.0
			stick_knob.position = _stick_origin + d - stick_knob.size * 0.5
		elif event.index == _look_idx:
			_look_accum += (event.position - _look_last) * 0.6
			_look_last = event.position
	handbrake_held = Input.is_action_pressed("jump") and _driving
