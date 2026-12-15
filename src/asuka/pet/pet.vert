#version 330

uniform mat3x2 moves[LAYERS];
uniform float alphas[LAYERS];
uniform vec2 turn;
uniform vec4 pose;  // tilt, lean, breath, squash
uniform vec3 hair;  // swing, breeze, time
uniform float height;
uniform vec4 view;
uniform vec2 pivot;
uniform vec2 face;

in vec2 place;
in vec2 uv;
in vec4 kind;  // follows the head, depth, swings, hangs from
in vec2 eye;
in float layer;

out vec2 v_uv;
out vec2 v_eye;
out float v_alpha;
out float v_y;

const float FLOOR = 1024.0;

vec2 spin(vec2 p, vec2 center, float angle) {
    float c = cos(angle), s = sin(angle);
    p -= center;
    return center + vec2(c * p.x - s * p.y, s * p.x + c * p.y);
}

void main() {
    int i = int(layer + 0.5);
    vec2 p = moves[i] * vec3(place, 1.0);

    // Long hair rests on her shoulders, so its ends follow the head less
    float follow = kind.x * (kind.z > 0.5 ? 1.0 - 0.75 * smoothstep(330.0, 760.0, p.y) : 1.0);
    // The middle of the face moves more than its edge, that makes it look round
    vec2 from_face = (place - face) / 190.0;
    float bulge = kind.y == 4.0 ? 8.0 * max(0.0, 1.0 - dot(from_face, from_face)) : 0.0;
    p += turn * (kind.y + bulge) * follow;
    p = spin(p, pivot, pose.x * follow);

    float down = clamp((place.y - kind.w) / 520.0, 0.0, 1.0);
    float loose = kind.z * down * down;
    p.x += loose * (hair.x + hair.y * sin(hair.z * 1.3 + place.y * 0.009 + layer));
    p.y -= loose * abs(hair.x) * 0.12;

    float chest = 1.0 - smoothstep(430.0, 980.0, p.y);
    p.y -= pose.z * 5.0 * chest;
    p.x += (p.x - pivot.x) * pose.z * 0.006 * smoothstep(380.0, 560.0, p.y) * chest;

    // Picked up she hangs from the top, standing she leans from the floor
    p = spin(p, vec2(pivot.x, mix(FLOOR, 120.0, smoothstep(40.0, 100.0, height))), pose.y);
    p.y = FLOOR + (p.y - FLOOR) * (1.0 - pose.w);
    p.x = pivot.x + (p.x - pivot.x) * (1.0 + pose.w * 0.6);

    v_uv = uv;
    v_eye = eye;
    v_alpha = alphas[i];
    v_y = p.y;
    p.y -= min(height, 100.0);
    gl_Position = vec4((p - view.xy) / view.zw * vec2(2.0, -2.0) + vec2(-1.0, 1.0), 0.0, 1.0);
}
