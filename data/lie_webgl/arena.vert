#version 300 es
precision highp float;
uniform vec2 uProbeUV;
uniform int uProbeEnabled;
out vec2 v_texcoord;
void main() {
    vec2 corner = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
    v_texcoord = uProbeEnabled == 1 ? uProbeUV : vec2(corner.x, 1.0 - corner.y);
}
