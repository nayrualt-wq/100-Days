class_name Synth
## Tiny procedural sound generator (no audio files needed yet): seamless 1 s loops.

const RATE := 22050

static var _cache := {}


static func generator_stream() -> AudioStreamWAV:
	return _make("gen", 0.55)


static func engine_stream() -> AudioStreamWAV:
	return _make("engine", 0.7)


static func rumble_stream() -> AudioStreamWAV:
	return _make("rumble", 0.5)


static func groan_stream() -> AudioStreamWAV:
	return _make("groan", 0.5)


static func _sample(kind: String, t: float, noise: float, lp: float) -> float:
	match kind:
		"gen":  # small petrol generator: 30 Hz putter + exhaust noise
			var pulse := exp(-fmod(t * 30.0, 1.0) * 9.0)
			var tone := sin(TAU * 60.0 * t) * 0.35 + sin(TAU * 120.0 * t) * 0.2 + sin(TAU * 30.0 * t) * 0.4
			return tone * (0.5 + pulse) + lp * 2.5 * pulse + noise * 0.03
		"engine":  # old V8 idle; pitch_scale raises the revs
			var pulse := exp(-fmod(t * 40.0, 1.0) * 6.0)
			var tone := sin(TAU * 40.0 * t) * 0.6 + sin(TAU * 80.0 * t) * 0.3 + sin(TAU * 20.0 * t) * 0.35 + sin(TAU * 160.0 * t) * 0.1
			return tone * (0.4 + pulse) + lp * 3.0 * pulse
		"rumble":  # door motor + rattling chain
			var rattle := exp(-fmod(t * 14.0, 1.0) * 12.0)
			return sin(TAU * 110.0 * t) * 0.25 + sin(TAU * 220.0 * t) * 0.1 + lp * 2.0 + noise * rattle * 0.5
		"groan":  # low zombie moan
			var env := pow(sin(PI * t), 2.0)
			var ph := TAU * (95.0 * t - 12.0 / (TAU * 2.0) * cos(TAU * 2.0 * t))
			return (sin(ph) * 0.5 + sin(ph * 2.0) * 0.3 + sin(ph * 3.0) * 0.15 + lp * 1.5) * env
	return 0.0


static func _make(kind: String, volume: float) -> AudioStreamWAV:
	if _cache.has(kind):
		return _cache[kind]
	var n := RATE
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(kind)
	var lp := 0.0
	var peak := 0.0001
	var buf := PackedFloat32Array()
	buf.resize(n)
	for i in n:
		var t := float(i) / RATE
		var noise := rng.randf_range(-1.0, 1.0)
		lp = lp + (noise - lp) * 0.08
		var v := _sample(kind, t, noise, lp)
		buf[i] = v
		peak = maxf(peak, absf(v))
	var data := PackedByteArray()
	data.resize(n * 2)
	for i in n:
		var edge := minf(1.0, minf(i, n - 1 - i) / 110.0)  # de-click the loop point
		data.encode_s16(i * 2, clampi(int(buf[i] / peak * volume * edge * 32767.0), -32768, 32767))
	var w := AudioStreamWAV.new()
	w.format = AudioStreamWAV.FORMAT_16_BITS
	w.mix_rate = RATE
	w.stereo = false
	w.data = data
	w.loop_mode = AudioStreamWAV.LOOP_FORWARD
	w.loop_begin = 0
	w.loop_end = n
	_cache[kind] = w
	return w
