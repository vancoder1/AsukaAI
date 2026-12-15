#version 330

uniform sampler2D atlas;
uniform vec2 gaze;
uniform float height;

in vec2 v_uv;
in vec2 v_eye;
in float v_alpha;
in float v_y;

out vec4 color;

void main() {
    // Only the iris slides, the lashes around it stay
    float iris = 1.0 - smoothstep(0.55, 1.0, length(v_eye));
    color = texture(atlas, v_uv - gaze * iris) * v_alpha;
    // The drawing ends at her skirt, off the taskbar that would be a hard edge
    color *= 1.0 - smoothstep(0.0, 40.0, height) * smoothstep(930.0, 1020.0, v_y);
}
