shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform vec3 base_color : source_color = vec3(0.05, 0.085, 0.02);
uniform vec3 tip_color : source_color = vec3(0.32, 0.38, 0.12);
uniform vec3 dry_color : source_color = vec3(0.45, 0.40, 0.20);
uniform float wind_strength = 0.12;
uniform float fade_start = 35.0;
uniform float fade_end = 48.0;

varying float h;
varying vec3 inst_col;
varying float dist_fade;

void vertex() {
	h = UV.y;
	inst_col = COLOR.rgb;
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float gust = sin(TIME * 0.6 + wp.x * 0.05 + wp.z * 0.03) * 0.5 + 0.5;
	float w = sin(TIME * 1.9 + wp.x * 0.45 + wp.z * 0.3) + 0.4 * sin(TIME * 3.7 + wp.x * 1.3);
	vec2 bend = vec2(w, w * 0.6) * wind_strength * (0.4 + gust) * h * h;
	VERTEX.xz += (inverse(mat3(MODEL_MATRIX)) * vec3(bend.x, 0.0, bend.y)).xz;
	NORMAL = vec3(0.0, 1.0, 0.0);
	// shrink blades far from the camera so the field fades out smoothly
	float d = length(wp - CAMERA_POSITION_WORLD);
	dist_fade = 1.0 - smoothstep(fade_start, fade_end, d);
	VERTEX.y *= dist_fade;
}

void fragment() {
	float dry = clamp(inst_col.b - 0.8, 0.0, 1.0);
	vec3 c = mix(base_color, tip_color, smoothstep(0.0, 1.0, h));
	c = mix(c, dry_color * mix(0.6, 1.0, h), dry * 0.8);
	ALBEDO = c * inst_col.r;
	ROUGHNESS = 0.85;
	SPECULAR = 0.25;
	BACKLIGHT = vec3(0.25, 0.32, 0.08) * h;
	AO = mix(0.35, 1.0, h);
	AO_LIGHT_AFFECT = 0.6;
}
