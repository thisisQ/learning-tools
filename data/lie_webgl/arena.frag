#version 300 es
precision highp float;
precision highp int;
uniform vec4 cb0[142];
uniform sampler2D t0;
uniform int uHitTest;
in vec2 v_texcoord;
out vec4 fragColor;


uvec4 selectBits(uvec4 a, uvec4 b, bvec4 condition) {
    return uvec4(condition.x ? b.x : a.x, condition.y ? b.y : a.y,
        condition.z ? b.z : a.z, condition.w ? b.w : a.w);
}
void main() {
uvec4 v0 = floatBitsToUint(vec4(v_texcoord, 0.0, 0.0));
uvec4 o0 = uvec4(0u);
uvec4 r0 = uvec4(0u);
uvec4 r1 = uvec4(0u);
uvec4 r2 = uvec4(0u);
uvec4 r3 = uvec4(0u);
uvec4 r4 = uvec4(0u);
uvec4 r5 = uvec4(0u);
uvec4 r6 = uvec4(0u);
uvec4 r7 = uvec4(0u);
uvec4 r8 = uvec4(0u);
uvec4 r9 = uvec4(0u);

r0.xyw = (floatBitsToUint((uintBitsToFloat(v0.xyxy) + uintBitsToFloat(uvec4(0xbf000000u, 0xbf000000u, 0x00000000u, 0xbf000000u))))).xyw;

r1.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[141]).xyxx) / uintBitsToFloat(floatBitsToUint(cb0[141]).yxyy)))).xy;

r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.x)) * uintBitsToFloat(uvec4(r1.x))))).z;

{
vec4 angle = uintBitsToFloat(uvec4(floatBitsToUint(cb0[15]).y));
r2.x = (floatBitsToUint(sin(angle))).x;
r3.x = (floatBitsToUint(cos(angle))).x;
}

r2.y = (uvec4(r3.x)).y;

r2.zw = (floatBitsToUint((uintBitsToFloat(r0.wwwz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[130]).yyyx))))))).zw;

r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.x)) * uintBitsToFloat(uvec4(r1.x)) + uintBitsToFloat(uvec4(r0.y))))).x;

r1.xw = (floatBitsToUint((uintBitsToFloat(r0.xxxx) * uintBitsToFloat(uvec4(0x3ebb67a1u, 0x00000000u, 0x00000000u, 0x3ebb67a1u)) + uintBitsToFloat(r0.zzzw)))).xw;

r1.xw = (floatBitsToUint(floor(uintBitsToFloat(r1.xxxw)))).xw;

r3.xy = (floatBitsToUint((uintBitsToFloat(r0.zwzz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.xwxx))))))).xy;

r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r1.x))))).x;

r3.xy = (floatBitsToUint((uintBitsToFloat(r0.xxxx) * uintBitsToFloat(uvec4(0x3e586595u, 0x3e586595u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.xyxx)))).xy;

r0.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), greaterThanEqual(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r3.y))))).x;

r4.x = ((uvec4(r0.x) & uvec4(0x3f800000u))).x;

r4.y = (selectBits(uvec4(0x3f800000u), uvec4(0x00000000u), notEqual(uvec4(r0.x), uvec4(0u)))).y;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u))))).zw;

r4.zw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf13cd36u, 0xbf13cd36u))))).zw;

r5.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(r3.xyxx)).xy)))).x;

r5.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.zwzz)).xy)))).y;

r5.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

r5.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyzx)))) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).xyz;

r5.xyz = (floatBitsToUint(max(uintBitsToFloat(r5.xyzx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyz;

r5.xyz = (floatBitsToUint((uintBitsToFloat(r5.xyzx) * uintBitsToFloat(r5.xyzx)))).xyz;

r5.xyz = (floatBitsToUint((uintBitsToFloat(r5.xyzx) * uintBitsToFloat(r5.xyzx)))).xyz;

r0.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).x;

r5.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).w;

{
vec4 angle = uintBitsToFloat(uvec4(r0.x));
r6.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r5.w));
r6.y = (floatBitsToUint(sin(angle))).y;
}

r6.xy = (floatBitsToUint((uintBitsToFloat(r6.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

r6.xy = (floatBitsToUint(fract(uintBitsToFloat(r6.xyxx)))).xy;

r6.xy = (floatBitsToUint((uintBitsToFloat(r6.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(r6.xyxx)).xy)))).x;

r3.xy = (floatBitsToUint((uintBitsToFloat(r1.xwxx) + uintBitsToFloat(r4.xyxx)))).xy;

r0.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).x;

r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.x));
r4.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r3.x));
r4.y = (floatBitsToUint(sin(angle))).y;
}

r3.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

r3.xy = (floatBitsToUint(fract(uintBitsToFloat(r3.xyxx)))).xy;

r3.xy = (floatBitsToUint((uintBitsToFloat(r3.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.xyxx)).xy)))).y;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) + uintBitsToFloat(uvec4(0x3f800000u, 0x00000000u, 0x00000000u, 0x3f800000u))))).xw;

r0.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).x;

r1.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.x));
r3.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r1.x));
r3.y = (floatBitsToUint(sin(angle))).y;
}

r1.xw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) * uintBitsToFloat(uvec4(0x472aee8cu, 0x00000000u, 0x00000000u, 0x472aee8cu))))).xw;

r1.xw = (floatBitsToUint(fract(uintBitsToFloat(r1.xxxw)))).xw;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) * uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x00000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0x00000000u, 0x00000000u, 0xbf800000u))))).xw;

r6.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r1.xwxx)).xy)))).z;

r3.xyz = (floatBitsToUint((uintBitsToFloat(r5.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r0.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyzx)).xyz, (uintBitsToFloat(uvec4(0x428c0000u, 0x428c0000u, 0x428c0000u, 0x00000000u))).xyz)))).x;

r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3fcccccdu, 0x3f99999au, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).x;

r3.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf99999au, 0x3fcccccdu, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).y;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) + uintBitsToFloat(uvec4(r3.x))))).w;

r1.xw = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(uvec4(0x3ebb67a1u, 0x00000000u, 0x00000000u, 0x3ebb67a1u)) + uintBitsToFloat(r3.xxxy)))).xw;

r1.xw = (floatBitsToUint(floor(uintBitsToFloat(r1.xxxw)))).xw;

r3.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.xxxw)))) + uintBitsToFloat(r3.xxxy)))).zw;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r1.x))))).w;

r3.zw = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u)) + uintBitsToFloat(r3.zzzw)))).zw;

r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), greaterThanEqual(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r3.w))))).w;

r4.x = ((uvec4(r0.w) & uvec4(0x3f800000u))).x;

r4.y = (selectBits(uvec4(0x3f800000u), uvec4(0x00000000u), notEqual(uvec4(r0.w), uvec4(0u)))).y;

r4.zw = (floatBitsToUint((uintBitsToFloat(r3.zzzw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

r4.zw = (floatBitsToUint((uintBitsToFloat(r4.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u))))).zw;

r5.xy = (floatBitsToUint((uintBitsToFloat(r3.zwzz) + uintBitsToFloat(uvec4(0xbf13cd36u, 0xbf13cd36u, 0x00000000u, 0x00000000u))))).xy;

r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.zwzz)).xy)))).x;

r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).y;

r6.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).z;

r6.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r6.xyzx)))) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).xyz;

r6.xyz = (floatBitsToUint(max(uintBitsToFloat(r6.xyzx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyz;

r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r5.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r7.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r5.z));
r7.y = (floatBitsToUint(sin(angle))).y;
}

r5.zw = (floatBitsToUint((uintBitsToFloat(r7.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

r5.zw = (floatBitsToUint(fract(uintBitsToFloat(r5.zzzw)))).zw;

r5.zw = (floatBitsToUint((uintBitsToFloat(r5.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

r7.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r5.zwzz)).xy)))).x;

r3.zw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) + uintBitsToFloat(r4.xxxy)))).zw;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r4.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r3.z));
r4.y = (floatBitsToUint(sin(angle))).y;
}

r3.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

r3.zw = (floatBitsToUint(fract(uintBitsToFloat(r3.zzzw)))).zw;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

r7.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r3.zwzz)).xy)))).y;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) + uintBitsToFloat(uvec4(0x3f800000u, 0x00000000u, 0x00000000u, 0x3f800000u))))).xw;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r1.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r4.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r1.x));
r4.y = (floatBitsToUint(sin(angle))).y;
}

r1.xw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) * uintBitsToFloat(uvec4(0x472aee8cu, 0x00000000u, 0x00000000u, 0x472aee8cu))))).xw;

r1.xw = (floatBitsToUint(fract(uintBitsToFloat(r1.xxxw)))).xw;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) * uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x00000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0x00000000u, 0x00000000u, 0xbf800000u))))).xw;

r7.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r1.xwxx)).xy)))).z;

r4.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r7.xyzx)))).xyz;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyzx)).xyz, (uintBitsToFloat(uvec4(0x428c0000u, 0x428c0000u, 0x428c0000u, 0x00000000u))).xyz)))).w;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(0x3e800000u))))).w;

r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.x)) * uintBitsToFloat(uvec4(0x3f000000u)) + uintBitsToFloat(uvec4(r0.w))))).x;

r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3fcccccdu, 0x3f99999au, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r3.xyxx)).xy)))).x;

r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf99999au, 0x3fcccccdu, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r3.xyxx)).xy)))).y;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r4.x))))).w;

r1.xw = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(uvec4(0x3ebb67a1u, 0x00000000u, 0x00000000u, 0x3ebb67a1u)) + uintBitsToFloat(r4.xxxy)))).xw;

r1.xw = (floatBitsToUint(floor(uintBitsToFloat(r1.xxxw)))).xw;

r3.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.xwxx)))) + uintBitsToFloat(r4.xyxx)))).xy;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r1.x))))).w;

r3.xy = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(uvec4(0x3e586595u, 0x3e586595u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.xyxx)))).xy;

r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), greaterThanEqual(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r3.y))))).w;

r5.x = ((uvec4(r0.w) & uvec4(0x3f800000u))).x;

r5.y = (selectBits(uvec4(0x3f800000u), uvec4(0x00000000u), notEqual(uvec4(r0.w), uvec4(0u)))).y;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u))))).zw;

r4.zw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf13cd36u, 0xbf13cd36u))))).zw;

r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(r3.xyxx)).xy)))).x;

r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.zwzz)).xy)))).y;

r6.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

r6.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r6.xyzx)))) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).xyz;

r6.xyz = (floatBitsToUint(max(uintBitsToFloat(r6.xyzx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyz;

r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r5.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r7.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r5.z));
r7.y = (floatBitsToUint(sin(angle))).y;
}

r5.zw = (floatBitsToUint((uintBitsToFloat(r7.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

r5.zw = (floatBitsToUint(fract(uintBitsToFloat(r5.zzzw)))).zw;

r5.zw = (floatBitsToUint((uintBitsToFloat(r5.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

r7.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(r5.zwzz)).xy)))).x;

r3.xy = (floatBitsToUint((uintBitsToFloat(r1.xwxx) + uintBitsToFloat(r5.xyxx)))).xy;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r5.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r3.x));
r5.y = (floatBitsToUint(sin(angle))).y;
}

r3.xy = (floatBitsToUint((uintBitsToFloat(r5.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

r3.xy = (floatBitsToUint(fract(uintBitsToFloat(r3.xyxx)))).xy;

r3.xy = (floatBitsToUint((uintBitsToFloat(r3.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

r7.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.xyxx)).xy)))).y;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) + uintBitsToFloat(uvec4(0x3f800000u, 0x00000000u, 0x00000000u, 0x3f800000u))))).xw;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r1.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r3.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r1.x));
r3.y = (floatBitsToUint(sin(angle))).y;
}

r1.xw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) * uintBitsToFloat(uvec4(0x472aee8cu, 0x00000000u, 0x00000000u, 0x472aee8cu))))).xw;

r1.xw = (floatBitsToUint(fract(uintBitsToFloat(r1.xxxw)))).xw;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) * uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x00000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0x00000000u, 0x00000000u, 0xbf800000u))))).xw;

r7.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r1.xwxx)).xy)))).z;

r3.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r7.xyzx)))).xyz;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyzx)).xyz, (uintBitsToFloat(uvec4(0x428c0000u, 0x428c0000u, 0x428c0000u, 0x00000000u))).xyz)))).w;

r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(0x3e000000u)) + uintBitsToFloat(uvec4(r0.x))))).x;

r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3fcccccdu, 0x3f99999au, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

r3.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf99999au, 0x3fcccccdu, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).y;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) + uintBitsToFloat(uvec4(r3.x))))).w;

r1.xw = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(uvec4(0x3ebb67a1u, 0x00000000u, 0x00000000u, 0x3ebb67a1u)) + uintBitsToFloat(r3.xxxy)))).xw;

r1.xw = (floatBitsToUint(floor(uintBitsToFloat(r1.xxxw)))).xw;

r3.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.xwxx)))) + uintBitsToFloat(r3.xyxx)))).xy;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r1.x))))).w;

r3.xy = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(uvec4(0x3e586595u, 0x3e586595u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.xyxx)))).xy;

r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), greaterThanEqual(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r3.y))))).w;

r4.x = ((uvec4(r0.w) & uvec4(0x3f800000u))).x;

r4.y = (selectBits(uvec4(0x3f800000u), uvec4(0x00000000u), notEqual(uvec4(r0.w), uvec4(0u)))).y;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

r3.zw = (floatBitsToUint((uintBitsToFloat(r3.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u))))).zw;

r4.zw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf13cd36u, 0xbf13cd36u))))).zw;

r5.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(r3.xyxx)).xy)))).x;

r5.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.zwzz)).xy)))).y;

r5.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

r5.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyzx)))) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).xyz;

r5.xyz = (floatBitsToUint(max(uintBitsToFloat(r5.xyzx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyz;

r5.xyz = (floatBitsToUint((uintBitsToFloat(r5.xyzx) * uintBitsToFloat(r5.xyzx)))).xyz;

r5.xyz = (floatBitsToUint((uintBitsToFloat(r5.xyzx) * uintBitsToFloat(r5.xyzx)))).xyz;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r5.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).w;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r6.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r5.w));
r6.y = (floatBitsToUint(sin(angle))).y;
}

r6.xy = (floatBitsToUint((uintBitsToFloat(r6.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

r6.xy = (floatBitsToUint(fract(uintBitsToFloat(r6.xyxx)))).xy;

r6.xy = (floatBitsToUint((uintBitsToFloat(r6.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(r6.xyxx)).xy)))).x;

r3.xy = (floatBitsToUint((uintBitsToFloat(r1.xwxx) + uintBitsToFloat(r4.xyxx)))).xy;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r4.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r3.x));
r4.y = (floatBitsToUint(sin(angle))).y;
}

r3.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

r3.xy = (floatBitsToUint(fract(uintBitsToFloat(r3.xyxx)))).xy;

r3.xy = (floatBitsToUint((uintBitsToFloat(r3.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.zwzz)).xy, (uintBitsToFloat(r3.xyxx)).xy)))).y;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) + uintBitsToFloat(uvec4(0x3f800000u, 0x00000000u, 0x00000000u, 0x3f800000u))))).xw;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r1.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).x;

{
vec4 angle = uintBitsToFloat(uvec4(r0.w));
r3.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r1.x));
r3.y = (floatBitsToUint(sin(angle))).y;
}

r1.xw = (floatBitsToUint((uintBitsToFloat(r3.xxxy) * uintBitsToFloat(uvec4(0x472aee8cu, 0x00000000u, 0x00000000u, 0x472aee8cu))))).xw;

r1.xw = (floatBitsToUint(fract(uintBitsToFloat(r1.xxxw)))).xw;

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxw) * uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x00000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0x00000000u, 0x00000000u, 0xbf800000u))))).xw;

r6.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r1.xwxx)).xy)))).z;

r3.xyz = (floatBitsToUint((uintBitsToFloat(r5.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xyzx)).xyz, (uintBitsToFloat(uvec4(0x428c0000u, 0x428c0000u, 0x428c0000u, 0x00000000u))).xyz)))).w;

r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(0x3d800000u)) + uintBitsToFloat(uvec4(r0.x))))).x;

r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.x)) * uintBitsToFloat(uvec4(0x3f000000u)) + uintBitsToFloat(uvec4(0x3f000000u))))).x;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.x)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).y))))).w;

{
vec4 angle = uintBitsToFloat(uvec4(floatBitsToUint(cb0[139]).x));
r1.x = (floatBitsToUint(sin(angle))).x;
r3.x = (floatBitsToUint(cos(angle))).x;
}

r1.xw = (floatBitsToUint((uintBitsToFloat(r0.yyyz) * uintBitsToFloat(r1.xxxx)))).xw;

r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(r3.x)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.x)))))))).x;

r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(r3.x)) + uintBitsToFloat(uvec4(r1.w))))).y;

r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3e99999au, 0x3e4ccccdu, 0x00000000u)) + uintBitsToFloat(r4.xxyx)))).yz;

r0.xy = (floatBitsToUint((uintBitsToFloat(r0.xxxx) * uintBitsToFloat(floatBitsToUint(cb0[135]).yyyy) + uintBitsToFloat(r0.yzyy)))).xy;

r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[15]).y)) + uintBitsToFloat(uvec4(floatBitsToUint(cb0[15]).y))))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r0.z));
r1.x = (floatBitsToUint(sin(angle))).x;
r2.x = (floatBitsToUint(cos(angle))).x;
}

r1.xw = (floatBitsToUint((uintBitsToFloat(r1.xxxx) * uintBitsToFloat(r2.zzzw)))).xw;

r3.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.x)))))))).y;

r3.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r1.w))))).w;

r0.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40800000u))))).z;

if ((uvec4(r0.z)).x != 0u) {

    r1.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))).x;

    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).w;

    if ((uvec4(r1.w)).x != 0u) {

        r3.z = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r3.y))))).z;

        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r3.zwzz)).xy)))).w;

        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.zwzz)))).xy;

        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xyxx)).xy)))).w;

        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xyxx)))).xy;

        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.x))))).x;

        r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x40000000u)) + uintBitsToFloat(uvec4(r2.y))))).y;

        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.x)), uintBitsToFloat(uvec4(r1.w))))).x;

        r1.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).xw;

        r1.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r1.xwxx)).xy, (uintBitsToFloat(r1.xwxx)).xy)))).x;

        r1.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.x))))).x;

        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w)))))))).w;

        r2.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).x;

        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r1.w = (((uvec4(0u) - uvec4(r2.x)) + uvec4(r1.w))).w;

        r1.w = (floatBitsToUint(vec4(ivec4(uvec4(r1.w))))).w;

        r1.x = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(r1.x))))).x;

    } else {

        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.ywyy)).xy, (uintBitsToFloat(r3.ywyy)).xy)))).w;

        r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

        r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x40000000u)) + uintBitsToFloat(uvec4(r1.w))))).w;

        r2.xy = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[135]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x00000000u))))).xy;

        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.ywyy))))))).xy;

        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

        r4.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).w;

        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r2.z))))).z;

        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0800000u))))).w;

        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3f93cd3eu)) + uintBitsToFloat(uvec4(r3.w))))).z;

        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).z;

        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r3.z))))).z;

        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

        r4.yw = (floatBitsToUint((uintBitsToFloat(r5.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

        r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r3.zzzz, uvec4(0u)))).yz;

        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r4.y))))).w;

        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r4.y))))).x;

        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

        r3.z = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r4.x))).z;

        r3.z = (floatBitsToUint(vec4(ivec4(uvec4(r3.z))))).z;

        r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r3.z))))).w;

        r2.y = (selectBits(uvec4(r2.w), uvec4(r2.z), notEqual(uvec4(r2.y), uvec4(0u)))).y;

        r1.x = (selectBits(uvec4(r2.y), uvec4(r1.w), notEqual(uvec4(r2.x), uvec4(0u)))).x;

    }

} else {

    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40a00000u))))).w;

    if ((uvec4(r1.w)).x != 0u) {

        r2.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(uvec4(0x3f19999au, 0x3f19999au, 0xbf19999au, 0xbf19999au))))).xyzw;

        r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwyw) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(r3.yywy)))).yz;

        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

        if ((uvec4(r3.z)).x != 0u) {

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

            r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.w))))).y;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r3.z))))).z;

            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).w;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.x = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r4.x))).x;

            r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

        } else {

            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).x;

            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.x))))).x;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).w;

            r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

            r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).w;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

            r5.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r1.wwww, uvec4(0u)))).yz;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r5.y))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) + uintBitsToFloat(uvec4(r5.y))))).x;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).w;

            r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).z;

            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

            r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

            r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

            r1.w = ((uvec4(r1.w) & uvec4(r6.z))).w;

            r1.w = (selectBits(uvec4(r1.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

            r3.z = (selectBits(uvec4(r1.w), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

        }

        r4.yz = (floatBitsToUint((uintBitsToFloat(r2.xxxx) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(r3.yywy)))).yz;

        r5.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyzx)))).xyz;

        r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xyzx), uintBitsToFloat(uvec4(0x3f800000u, 0x3f800000u, 0x3f800000u, 0x00000000u))))).xyz;

        if ((uvec4(r6.x)).x != 0u) {

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

            r7.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r4.w))))).y;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(r1.w))))).w;

            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r7.xxxy)))).xw;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).w;

            r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x)))))))).x;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.x))))).x;

            r2.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r2.x = (((uvec4(0u) - uvec4(r4.x)) + uvec4(r2.x))).x;

            r2.x = (floatBitsToUint(vec4(ivec4(uvec4(r2.x))))).x;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(r2.x))))).w;

        } else {

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r2.x))))).x;

            r7.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

            r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.y)), uintBitsToFloat(uvec4(r7.x))))).x;

            r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.yw = (floatBitsToUint(max(uintBitsToFloat(r7.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).y;

            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r4.x))))).x;

            r8.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).z;

            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

            r9.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).y;

            r9.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z)))))))).z;

            r5.xw = (floatBitsToUint((uintBitsToFloat(r9.yyyz) * uintBitsToFloat(uvec4(0x3f000000u, 0x00000000u, 0x00000000u, 0x3f000000u))))).xw;

            r7.yz = (selectBits(r7.xxzx, r5.xxwx, notEqual(r4.zzzz, uvec4(0u)))).yz;

            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r7.y))))).y;

            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r7.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) + uintBitsToFloat(uvec4(r7.y))))).x;

            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xzxx)).xy, (uintBitsToFloat(r7.xzxx)).xy)))).y;

            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r7.z))))).z;

            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r7.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

            r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y)))))))).y;

            r4.y = ((uvec4(r4.y) & uvec4(r8.z))).y;

            r4.x = (selectBits(uvec4(r4.y), uvec4(r4.x), notEqual(uvec4(r8.y), uvec4(0u)))).x;

            r1.w = (selectBits(uvec4(r4.x), uvec4(r2.x), notEqual(uvec4(r8.x), uvec4(0u)))).w;

        }

        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r3.z))))).w;

        r2.yz = (floatBitsToUint((uintBitsToFloat(r2.yyzy) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(r3.yywy)))).yz;

        if ((uvec4(r6.y)).x != 0u) {

            r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xzxx)))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

            r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r2.x))))).x;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.z)))))))).z;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r3.z))))).x;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.z = (((uvec4(0u) - uvec4(r4.x)) + uvec4(r3.z))).z;

            r3.z = (floatBitsToUint(vec4(ivec4(uvec4(r3.z))))).z;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(r3.z))))).x;

        } else {

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r3.z))))).z;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

            r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).y;

            r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r4.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).y;

            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r6.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

            r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).z;

            r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.z))))).z;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

            r5.xy = (floatBitsToUint((uintBitsToFloat(r7.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

            r7.yz = (selectBits(r4.xxzx, r5.xxyx, notEqual(r2.zzzz, uvec4(0u)))).yz;

            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r7.y))))).z;

            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r7.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) + uintBitsToFloat(uvec4(r7.y))))).x;

            r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xzxx)).xy, (uintBitsToFloat(r7.xzxx)).xy)))).z;

            r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r7.z))))).x;

            r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r7.z)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r4.x = (((uvec4(0u) - uvec4(r4.x)) + uvec4(r4.y))).x;

            r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

            r2.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) * uintBitsToFloat(uvec4(r4.x))))).z;

            r2.z = ((uvec4(r2.z) & uvec4(r6.w))).z;

            r2.y = (selectBits(uvec4(r2.z), uvec4(r2.y), notEqual(uvec4(r6.y), uvec4(0u)))).y;

            r2.x = (selectBits(uvec4(r2.y), uvec4(r3.z), notEqual(uvec4(r6.x), uvec4(0u)))).x;

        }

        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

        r2.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(r3.yywy)))).yz;

        if ((uvec4(r6.z)).x != 0u) {

            r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).w;

            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).xw;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xwxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxw)))).xw;

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.x))))).x;

            r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r2.w))))).y;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(r2.x))))).x;

            r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).xw;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xwxx)).xy, (uintBitsToFloat(r2.xwxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).w;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).z;

            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.w = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r2.w))).w;

            r2.w = (floatBitsToUint(vec4(ivec4(uvec4(r2.w))))).w;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r2.x))))).x;

        } else {

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

            r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r2.w))))).w;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

            r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).y;

            r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r4.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r3.z))))).y;

            r5.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).zzzz), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0xc0000000u))))).z;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

            r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).z;

            r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.z))))).z;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

            r4.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r2.zzzz, uvec4(0u)))).yz;

            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.y))))).z;

            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) + uintBitsToFloat(uvec4(r4.y))))).x;

            r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

            r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r3.z = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r4.x))).z;

            r3.z = (floatBitsToUint(vec4(ivec4(uvec4(r3.z))))).z;

            r2.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) * uintBitsToFloat(uvec4(r3.z))))).z;

            r2.z = ((uvec4(r2.z) & uvec4(r5.w))).z;

            r2.y = (selectBits(uvec4(r2.z), uvec4(r2.y), notEqual(uvec4(r5.y), uvec4(0u)))).y;

            r2.x = (selectBits(uvec4(r2.y), uvec4(r2.w), notEqual(uvec4(r5.x), uvec4(0u)))).x;

        }

        r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

    } else {

        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40c00000u))))).w;

        if ((uvec4(r1.w)).x != 0u) {

            r2.xyz = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x3ec80de5u, 0x3f6ba637u, 0xbec80de5u, 0x00000000u))))).xyz;

            r4.xy = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x3f6ba637u, 0x3f6ba637u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xzxx))))))).xy;

            r4.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3ec80de5u, 0xbec80de5u)) + uintBitsToFloat(r2.yyyy)))).zw;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfa6e979u))))).x;

            r2.y = (uvec4(0x00000000u)).y;

            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.xzxx)))).xy;

            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40400000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fa6e979u))))).x;

            r2.y = (uvec4(0x00000000u)).y;

            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.ywyy)))).xy;

            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40400000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fb33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

            r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

        } else {

            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40e00000u))))).w;

            if ((uvec4(r1.w)).x != 0u) {

                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                r2.yz = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0xbf34fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).w;

                if ((uvec4(r2.w)).x != 0u) {

                    r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).w;

                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).xw;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xwxx)).xy)))).z;

                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxw)))).xw;

                    r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.x))))).x;

                    r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.w))))).y;

                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

                    r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                    r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).xw;

                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xwxx)).xy, (uintBitsToFloat(r2.xwxx)).xy)))).x;

                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).w;

                    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).z;

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r2.w = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r2.w))).w;

                    r2.w = (floatBitsToUint(vec4(ivec4(uvec4(r2.w))))).w;

                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r2.x))))).x;

                } else {

                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

                    r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                    r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.w))))).w;

                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[137]).wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                    r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).y;

                    r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r4.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).z;

                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r3.z))))).y;

                    r5.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).z;

                    r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).w;

                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).w;

                    r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                    r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                    r4.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                    r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r1.wwww, uvec4(0u)))).yz;

                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.y))))).w;

                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) + uintBitsToFloat(uvec4(r4.y))))).x;

                    r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

                    r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                    r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

                    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r2.z = (((uvec4(0u) - uvec4(r2.z)) + uvec4(r3.z))).z;

                    r2.z = (floatBitsToUint(vec4(ivec4(uvec4(r2.z))))).z;

                    r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(r2.z))))).w;

                    r1.w = ((uvec4(r1.w) & uvec4(r5.z))).w;

                    r1.w = (selectBits(uvec4(r1.w), uvec4(r2.y), notEqual(uvec4(r5.y), uvec4(0u)))).w;

                    r2.x = (selectBits(uvec4(r1.w), uvec4(r2.w), notEqual(uvec4(r5.x), uvec4(0u)))).x;

                }

                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))).w;

                r4.yz = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x3f34fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                r2.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).y;

                if ((uvec4(r2.y)).x != 0u) {

                    r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                    r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).y;

                    r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.yyyy)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3fcf1bbdu, 0xbf967914u, 0x00000000u)) + uintBitsToFloat(r4.xxzx)))).yz;

                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0xbfcf1bbdu, 0xbf967914u, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                    r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                    r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.z))))).y;

                    r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).y;

                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x400d0c80u))))).y;

                    r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.y))))).y;

                    r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.yyyy)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3e907443u, 0xbf1c9689u, 0x00000000u)) + uintBitsToFloat(r5.xxyx)))).yz;

                    r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).y;

                    r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

                    r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).z;

                    r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z)))))))).z;

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.z))))).w;

                    r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r2.z = (((uvec4(0u) - uvec4(r2.w)) + uvec4(r2.z))).z;

                    r2.z = (floatBitsToUint(vec4(ivec4(uvec4(r2.z))))).z;

                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(r2.y))))).y;

                } else {

                    r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).z;

                    r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                    r2.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.z))))).z;

                    r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).w;

                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r5.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                    r4.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).z;

                    r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).w;

                    r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                    r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                    r5.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                    r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r1.wwww, uvec4(0u)))).yz;

                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r5.y))))).w;

                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) + uintBitsToFloat(uvec4(r5.y))))).x;

                    r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).w;

                    r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).z;

                    r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r3.z = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r4.z))).z;

                    r3.z = (floatBitsToUint(vec4(ivec4(uvec4(r3.z))))).z;

                    r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(r3.z))))).w;

                    r1.w = ((uvec4(r1.w) & uvec4(r4.w))).w;

                    r1.w = (selectBits(uvec4(r1.w), uvec4(r2.w), notEqual(uvec4(r4.y), uvec4(0u)))).w;

                    r2.y = (selectBits(uvec4(r1.w), uvec4(r2.z), notEqual(uvec4(r4.x), uvec4(0u)))).y;

                }

                r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).x;

            } else {

                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41000000u))))).w;

                if ((uvec4(r1.w)).x != 0u) {

                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                    r2.yz = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f5930beu, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).w;

                    if ((uvec4(r2.w)).x != 0u) {

                        r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).w;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).xw;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xwxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxw)))).xw;

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.x))))).x;

                        r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.w))))).y;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

                        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                        r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).xw;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xwxx)).xy, (uintBitsToFloat(r2.xwxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).w;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).z;

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r2.w = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r2.w))).w;

                        r2.w = (floatBitsToUint(vec4(ivec4(uvec4(r2.w))))).w;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r2.x))))).x;

                    } else {

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

                        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                        r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.w))))).w;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[137]).wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                        r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).y;

                        r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r4.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r3.z))))).y;

                        r5.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).z;

                        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).w;

                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).w;

                        r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                        r4.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                        r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r1.wwww, uvec4(0u)))).yz;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.y))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) + uintBitsToFloat(uvec4(r4.y))))).x;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

                        r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                        r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r2.z = (((uvec4(0u) - uvec4(r2.z)) + uvec4(r3.z))).z;

                        r2.z = (floatBitsToUint(vec4(ivec4(uvec4(r2.z))))).z;

                        r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(r2.z))))).w;

                        r1.w = ((uvec4(r1.w) & uvec4(r5.z))).w;

                        r1.w = (selectBits(uvec4(r1.w), uvec4(r2.y), notEqual(uvec4(r5.y), uvec4(0u)))).w;

                        r2.x = (selectBits(uvec4(r1.w), uvec4(r2.w), notEqual(uvec4(r5.x), uvec4(0u)))).x;

                    }

                    r2.yzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxyy)))).yzw;

                    r4.yz = (floatBitsToUint((uintBitsToFloat(r2.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0xbf19999au, 0xbf19999au, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                    r5.xy = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xyxx), uintBitsToFloat(uvec4(0x3f800000u, 0x3f800000u, 0x00000000u, 0x00000000u))))).xy;

                    if ((uvec4(r5.x)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).w;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                        r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r4.w))))).y;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r1.w))))).w;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r6.xxxy)))).xw;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).w;

                        r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.z)))))))).z;

                        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r3.z))))).x;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.z = (((uvec4(0u) - uvec4(r4.x)) + uvec4(r3.z))).z;

                        r3.z = (floatBitsToUint(vec4(ivec4(uvec4(r3.z))))).z;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(r3.z))))).w;

                    } else {

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                        r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).x;

                        r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.yw = (floatBitsToUint(max(uintBitsToFloat(r6.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                        r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).y;

                        r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.xzw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x40400000u, 0x40800000u))))).xzw;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                        r2.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.y))))).y;

                        r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                        r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                        r4.zw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f000000u, 0x3f000000u))))).zw;

                        r6.yz = (selectBits(r6.xxzx, r4.zzwz, notEqual(r2.yyyy, uvec4(0u)))).yz;

                        r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r6.y))))).y;

                        r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y))))) + uintBitsToFloat(uvec4(r6.y))))).x;

                        r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).y;

                        r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

                        r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).y;

                        r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.y = (((uvec4(0u) - uvec4(r4.y)) + uvec4(r4.z))).y;

                        r4.y = (floatBitsToUint(vec4(ivec4(uvec4(r4.y))))).y;

                        r2.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y))))) * uintBitsToFloat(uvec4(r4.y))))).y;

                        r2.y = ((uvec4(r2.y) & uvec4(r5.w))).y;

                        r2.y = (selectBits(uvec4(r2.y), uvec4(r4.x), notEqual(uvec4(r5.z), uvec4(0u)))).y;

                        r1.w = (selectBits(uvec4(r2.y), uvec4(r3.z), notEqual(uvec4(r5.x), uvec4(0u)))).w;

                    }

                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                    r2.yz = (floatBitsToUint((uintBitsToFloat(r2.zzwz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f19999au, 0xbf19999au, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                    if ((uvec4(r5.y)).x != 0u) {

                        r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xzxx)))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

                        r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r4.y))))).y;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

                        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xyxx)))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.z)))))))).z;

                        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r3.z))))).x;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.z = (((uvec4(0u) - uvec4(r4.x)) + uvec4(r3.z))).z;

                        r3.z = (floatBitsToUint(vec4(ivec4(uvec4(r3.z))))).z;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(r3.z))))).x;

                    } else {

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                        r2.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).y;

                        r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r4.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                        r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.ywyy)).xy, (uintBitsToFloat(r4.ywyy)).xy)))).y;

                        r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r4.y))))).y;

                        r5.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

                        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).z;

                        r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.z))))).z;

                        r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(r6.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                        r6.yz = (selectBits(r4.xxzx, r6.xxyx, notEqual(r2.zzzz, uvec4(0u)))).yz;

                        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r6.y))))).z;

                        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) + uintBitsToFloat(uvec4(r6.y))))).x;

                        r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).z;

                        r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).w;

                        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r2.w = (((uvec4(0u) - uvec4(r2.w)) + uvec4(r4.x))).w;

                        r2.w = (floatBitsToUint(vec4(ivec4(uvec4(r2.w))))).w;

                        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z)))))))).z;

                        r2.z = ((uvec4(r2.z) & uvec4(r5.z))).z;

                        r2.y = (selectBits(uvec4(r2.z), uvec4(r2.y), notEqual(uvec4(r5.y), uvec4(0u)))).y;

                        r2.x = (selectBits(uvec4(r2.y), uvec4(r3.z), notEqual(uvec4(r5.x), uvec4(0u)))).x;

                    }

                    r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                } else {

                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41100000u))))).w;

                    if ((uvec4(r1.w)).x != 0u) {

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfa6e979u))))).x;

                        r2.y = (uvec4(0x00000000u)).y;

                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r3.ywyy)))).xy;

                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3e19999au, 0x40133333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fa6e979u))))).x;

                        r2.y = (uvec4(0x00000000u)).y;

                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r3.ywyy)))).xy;

                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3e19999au, 0x40133333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3e19999au, 0x3fb33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                        r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                    } else {

                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41200000u))))).w;

                        if ((uvec4(r1.w)).x != 0u) {

                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                            r4.y = (uvec4(0x00000000u)).y;

                            r2.zw = (floatBitsToUint((uintBitsToFloat(r2.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                            r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3fcccccdu)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                            r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                            r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.z))))).w;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                            r4.y = (uvec4(0x00000000u)).y;

                            r2.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fcccccdu, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40066666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.ywyy))))))).xy;

                            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                            r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                        } else {

                            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41300000u))))).w;

                            if ((uvec4(r1.w)).x != 0u) {

                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                r2.y = (uvec4(0x00000000u)).y;

                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.z))))).w;

                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                r4.y = (uvec4(0x00000000u)).y;

                                r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.xyxx))))))).xy;

                                r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                            } else {

                                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41400000u))))).w;

                                if ((uvec4(r1.w)).x != 0u) {

                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                    r2.zw = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf3504f7u, 0x3f3504f7u))))).zw;

                                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfd1eb85u))))).x;

                                    r4.y = (uvec4(0x00000000u)).y;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fd9999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fd1eb85u))))).x;

                                    r4.y = (uvec4(0x00000000u)).y;

                                    r2.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fd9999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                    r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r3.z))))).x;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z)))))))).x;

                                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0xbf3504f7u)) + uintBitsToFloat(uvec4(r2.w))))).y;

                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40066666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                    r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                    r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                    r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                    r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                } else {

                                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41500000u))))).w;

                                    if ((uvec4(r1.w)).x != 0u) {

                                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                        r2.y = (uvec4(0x00000000u)).y;

                                        r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                                        r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                        r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.z))))).w;

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                        r4.y = (uvec4(0x00000000u)).y;

                                        r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                        r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                        r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                        r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                        r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.xyxx)))).xy;

                                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                        r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                    } else {

                                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41600000u))))).w;

                                        if ((uvec4(r1.w)).x != 0u) {

                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                            r2.y = (uvec4(0x00000000u)).y;

                                            r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                                            r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                            r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.z))))).w;

                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                            r4.y = (uvec4(0x00000000u)).y;

                                            r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                            r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                            r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                            r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                            r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.xyxx)))).xy;

                                            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                            r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                        } else {

                                            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41700000u))))).w;

                                            if ((uvec4(r1.w)).x != 0u) {

                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                                r2.y = (uvec4(0x00000000u)).y;

                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r3.ywyy)))).xy;

                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40066666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                            } else {

                                                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41800000u))))).w;

                                                if ((uvec4(r1.w)).x != 0u) {

                                                    r2.xyz = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x3ec80de5u, 0x3f6ba637u, 0xbec80de5u, 0x00000000u))))).xyz;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x3f6ba637u, 0x3f6ba637u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xzxx))))))).xy;

                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3ec80de5u, 0xbec80de5u)) + uintBitsToFloat(r2.yyyy)))).zw;

                                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfa6e979u))))).x;

                                                    r2.y = (uvec4(0x00000000u)).y;

                                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.xzxx)))).xy;

                                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40400000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                    r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fa6e979u))))).x;

                                                    r2.y = (uvec4(0x00000000u)).y;

                                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.ywyy)))).xy;

                                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40400000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                    r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                                    r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                    r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                    r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                                } else {

                                                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41880000u))))).w;

                                                    if ((uvec4(r1.w)).x != 0u) {

                                                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40066666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.ywyy))))))).xy;

                                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                                                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                                        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                        r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                                    } else {

                                                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41900000u))))).w;

                                                        if ((uvec4(r1.w)).x != 0u) {

                                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                            r2.zw = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf3504f7u, 0x3f3504f7u))))).zw;

                                                            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfd1eb85u))))).x;

                                                            r4.y = (uvec4(0x00000000u)).y;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fd9999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fd1eb85u))))).x;

                                                            r4.y = (uvec4(0x00000000u)).y;

                                                            r2.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fd9999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r3.z))))).x;

                                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x3f3504f7u, 0x3f3504f7u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.zwzz))))))).xy;

                                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf3504f7u, 0x3f3504f7u)) + uintBitsToFloat(r2.wwww)))).zw;

                                                            r2.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40066666u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xzyw))))))).xyzw;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r2.ywyy), uintBitsToFloat(r2.xzxx)))).xy;

                                                            r4.xy = (floatBitsToUint(min(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r2.xyzw = (floatBitsToUint(max(uintBitsToFloat(r2.xyzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyzw;

                                                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r4.x))))).x;

                                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).x;

                                                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r4.y))))).x;

                                                            r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                                        } else {

                                                            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41980000u))))).w;

                                                            if ((uvec4(r1.w)).x != 0u) {

                                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                                                r2.y = (uvec4(0x00000000u)).y;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                                                r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.z))))).w;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                                                r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                                                r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r4.xyxx)))).xy;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                                r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).z;

                                                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                                r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.x))))).x;

                                                            } else {

                                                                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41a00000u))))).w;

                                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                                                r2.y = (uvec4(0x00000000u)).y;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                                                r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                                                r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                                                r4.y = (uvec4(0x00000000u)).y;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                                r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) + uintBitsToFloat(uvec4(r2.w))))).x;

                                                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(r2.z))))).x;

                                                                r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx)))) + uintBitsToFloat(r5.xxyx)))).yz;

                                                                r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x3ff33333u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyzy))))))).yz;

                                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.y))))).w;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r2.yz = (floatBitsToUint(max(uintBitsToFloat(r2.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                                r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).y;

                                                                r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

                                                                r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r2.w))))).y;

                                                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).x;

                                                                r1.x = ((uvec4(r1.w) & uvec4(r2.x))).x;

                                                            }

                                                        }

                                                    }

                                                }

                                            }

                                        }

                                    }

                                }

                            }

                        }

                    }

                }

            }

        }

    }

}

r2.xy = (floatBitsToUint((uintBitsToFloat(r0.yxyy) * uintBitsToFloat(uvec4(0x41000000u, 0x41000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0x80000000u, 0xc0b00000u, 0x00000000u, 0x00000000u))))).xy;

r2.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyx) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e800000u, 0x3e800000u))))).zw;

r2.zw = (floatBitsToUint(roundEven(uintBitsToFloat(r2.zzzw)))).zw;

r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wzww)))) * uintBitsToFloat(uvec4(0x40800000u, 0x40800000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xyxx)))).xy;

r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40b00000u, 0x40b00000u))))).zw;

r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r2.z))))).w;

r4.xy = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(uvec4(0x3ebb67a1u, 0x3ebb67a1u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.zwzz)))).xy;

r4.xy = (floatBitsToUint(floor(uintBitsToFloat(r4.xyxx)))).xy;

r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r4.x))))).w;

r2.zw = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u)) + uintBitsToFloat(r2.zzzw)))).zw;

r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), greaterThanEqual(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.w))))).w;

r5.x = ((uvec4(r1.w) & uvec4(0x3f800000u))).x;

r5.y = (selectBits(uvec4(0x3f800000u), uvec4(0x00000000u), notEqual(uvec4(r1.w), uvec4(0u)))).y;

r4.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

r4.zw = (floatBitsToUint((uintBitsToFloat(r4.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u))))).zw;

r5.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf13cd36u, 0xbf13cd36u))))).zw;

r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).x;

r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).y;

r6.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.zwzz)).xy, (uintBitsToFloat(r5.zwzz)).xy)))).z;

r6.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r6.xyzx)))) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).xyz;

r6.xyz = (floatBitsToUint(max(uintBitsToFloat(r6.xyzx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyz;

r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r1.w));
r7.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r3.z));
r7.y = (floatBitsToUint(sin(angle))).y;
}

r7.xy = (floatBitsToUint((uintBitsToFloat(r7.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

r7.xy = (floatBitsToUint(fract(uintBitsToFloat(r7.xyxx)))).xy;

r7.xy = (floatBitsToUint((uintBitsToFloat(r7.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

r7.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r7.xyxx)).xy)))).x;

r2.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(r5.xxxy)))).zw;

r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r1.w));
r5.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r2.z));
r5.y = (floatBitsToUint(sin(angle))).y;
}

r2.zw = (floatBitsToUint((uintBitsToFloat(r5.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

r2.zw = (floatBitsToUint(fract(uintBitsToFloat(r2.zzzw)))).zw;

r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

r7.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).y;

r2.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f800000u, 0x3f800000u))))).zw;

r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).w;

r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

{
vec4 angle = uintBitsToFloat(uvec4(r1.w));
r4.x = (floatBitsToUint(sin(angle))).x;
}

{
vec4 angle = uintBitsToFloat(uvec4(r2.z));
r4.y = (floatBitsToUint(sin(angle))).y;
}

r2.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

r2.zw = (floatBitsToUint(fract(uintBitsToFloat(r2.zzzw)))).zw;

r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

r7.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

r4.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r7.xyzx)))).xyz;

r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyzx)).xyz, (uintBitsToFloat(uvec4(0x428c0000u, 0x428c0000u, 0x428c0000u, 0x00000000u))).xyz)))).w;

r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x40c90fdau))))).z;

r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(0x3f19999au)) + uintBitsToFloat(uvec4(0xbe99999au))))).w;

r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x3f000000u)), uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).w))))).w;

r4.xy = (selectBits(r1.wwww, floatBitsToUint(cb0[134]).zwzz, notEqual(r2.wwww, uvec4(0u)))).xy;

{
vec4 angle = uintBitsToFloat(uvec4(r2.z));
r5.x = (floatBitsToUint(sin(angle))).x;
r6.x = (floatBitsToUint(cos(angle))).x;
}

r2.zw = (floatBitsToUint((uintBitsToFloat(r2.xxxy) * uintBitsToFloat(r5.xxxx)))).zw;

r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(r6.x)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z)))))))).y;

r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(r6.x)) + uintBitsToFloat(uvec4(r2.w))))).z;

r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx)))) + uintBitsToFloat(r2.yyzy)))).yz;

r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41000000u))))).w;

if ((uvec4(r0.z)).x != 0u) {

    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41800000u))))).w;

    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

    if ((uvec4(r3.z)).x != 0u) {

        r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xzxx)))).xy;

        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

        r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x41800000u)) + uintBitsToFloat(uvec4(r4.y))))).y;

        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.x))))).x;

        r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xwxx)).xy, (uintBitsToFloat(r2.xwxx)).xy)))).x;

        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).w;

        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).z;

        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r2.w = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r2.w))).w;

        r2.w = (floatBitsToUint(vec4(ivec4(uvec4(r2.w))))).w;

        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r2.x))))).x;

    } else {

        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

        r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x41800000u)) + uintBitsToFloat(uvec4(r2.w))))).w;

        r4.xy = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[135]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x00000000u))))).xy;

        r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x41800000u, 0x41800000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).z;

        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

        r4.zw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

        r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

        r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc2000000u))))).z;

        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4113cd3au)) + uintBitsToFloat(uvec4(r2.z))))).z;

        r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.w))))).w;

        r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

        r5.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

        r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r4.wwww, uvec4(0u)))).yz;

        r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(r5.y))))).z;

        r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

        r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) + uintBitsToFloat(uvec4(r5.y))))).x;

        r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

        r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).w;

        r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

        r4.w = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r5.x))).w;

        r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

        r3.z = (selectBits(uvec4(r4.z), uvec4(r3.z), notEqual(uvec4(r4.y), uvec4(0u)))).z;

        r2.x = (selectBits(uvec4(r3.z), uvec4(r2.w), notEqual(uvec4(r4.x), uvec4(0u)))).x;

    }

} else {

    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40a00000u))))).w;

    if ((uvec4(r2.w)).x != 0u) {

        r4.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(uvec4(0x4099999au, 0x4099999au, 0xc099999au, 0xc099999au))))).xyzw;

        r5.yz = (floatBitsToUint((uintBitsToFloat(r4.wwyw) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(r2.yyzy)))).yz;

        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

        if ((uvec4(r3.z)).x != 0u) {

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.y))))).x;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r5.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r5.xxxz)))).xw;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xwxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r5.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r5.xxxw)))).xw;

            r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.x))))).x;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r5.w))))).y;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).z;

            r5.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r6.xxxy)))).xw;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xwxx)).xy, (uintBitsToFloat(r5.xwxx)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.x)))))))).x;

            r5.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.x))))).w;

            r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r5.x = (((uvec4(0u) - uvec4(r5.w)) + uvec4(r5.x))).x;

            r5.x = (floatBitsToUint(vec4(ivec4(uvec4(r5.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r5.x))))).z;

        } else {

            r5.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.yzyy)).xy, (uintBitsToFloat(r5.yzyy)).xy)))).x;

            r5.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.x))))).x;

            r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r5.x))))).x;

            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.yzyy))))))).xy;

            r5.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).y;

            r5.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r6.yw = (floatBitsToUint(max(uintBitsToFloat(r6.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r5.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.ywyy)).xy, (uintBitsToFloat(r6.ywyy)).xy)))).w;

            r5.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.w))))).w;

            r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.w)) + uintBitsToFloat(uvec4(r5.y))))).y;

            r7.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

            r5.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.z))))).z;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).w;

            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

            r8.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

            r8.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

            r6.yw = (floatBitsToUint((uintBitsToFloat(r8.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r6.yz = (selectBits(r6.xxzx, r6.yywy, notEqual(r2.wwww, uvec4(0u)))).yz;

            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.w)), uintBitsToFloat(uvec4(r6.y))))).w;

            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r6.y))))).x;

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).w;

            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

            r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).z;

            r5.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r5.z = (((uvec4(0u) - uvec4(r5.z)) + uvec4(r5.w))).z;

            r5.z = (floatBitsToUint(vec4(ivec4(uvec4(r5.z))))).z;

            r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r5.z))))).w;

            r2.w = ((uvec4(r2.w) & uvec4(r7.z))).w;

            r2.w = (selectBits(uvec4(r2.w), uvec4(r5.y), notEqual(uvec4(r7.y), uvec4(0u)))).w;

            r3.z = (selectBits(uvec4(r2.w), uvec4(r5.x), notEqual(uvec4(r7.x), uvec4(0u)))).z;

        }

        r5.xyzw = (floatBitsToUint((uintBitsToFloat(r4.xxyz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxyy) + uintBitsToFloat(r2.yzyz)))).xyzw;

        r4.xyz = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyzx)))).xyz;

        r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xyzx), uintBitsToFloat(uvec4(0x3f800000u, 0x3f800000u, 0x3f800000u, 0x00000000u))))).xyz;

        if ((uvec4(r6.x)).x != 0u) {

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.x))))).x;

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xyxx)).xy)))).w;

            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r6.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r5.xxxy)))).xw;

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r6.xwxx)).xy)))).w;

            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r6.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r6.xxxw)))).xw;

            r7.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r6.x))))).x;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r6.w))))).y;

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(r2.w))))).w;

            r6.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r7.xxxy)))).xw;

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xwxx)).xy, (uintBitsToFloat(r6.xwxx)).xy)))).w;

            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

            r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

            r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.x)))))))).x;

            r6.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.x))))).w;

            r6.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r6.x = (((uvec4(0u) - uvec4(r6.w)) + uvec4(r6.x))).x;

            r6.x = (floatBitsToUint(vec4(ivec4(uvec4(r6.x))))).x;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r6.x))))).w;

        } else {

            r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).x;

            r6.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r6.x))))).x;

            r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r6.x))))).x;

            r7.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.xyxx))))))).xy;

            r6.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.y)), uintBitsToFloat(uvec4(r7.x))))).w;

            r6.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r6.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r7.yw = (floatBitsToUint(max(uintBitsToFloat(r7.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r7.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.ywyy)).xy, (uintBitsToFloat(r7.ywyy)).xy)))).y;

            r7.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r7.y))))).y;

            r6.w = (floatBitsToUint((uintBitsToFloat(uvec4(r6.w)) + uintBitsToFloat(uvec4(r7.y))))).w;

            r8.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

            r7.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.y))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).x;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).x;

            r9.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).y;

            r9.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z)))))))).z;

            r9.xy = (floatBitsToUint((uintBitsToFloat(r9.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

            r9.yz = (selectBits(r7.xxzx, r9.xxyx, notEqual(r4.xxxx, uvec4(0u)))).yz;

            r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.y)), uintBitsToFloat(uvec4(r9.y))))).x;

            r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r9.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x))))) + uintBitsToFloat(uvec4(r9.y))))).x;

            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r9.xzxx)).xy, (uintBitsToFloat(r9.xzxx)).xy)))).x;

            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

            r5.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r9.z))))).y;

            r7.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r9.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r5.y = (((uvec4(0u) - uvec4(r5.y)) + uvec4(r7.x))).y;

            r5.y = (floatBitsToUint(vec4(ivec4(uvec4(r5.y))))).y;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x))))) * uintBitsToFloat(uvec4(r5.y))))).x;

            r4.x = ((uvec4(r4.x) & uvec4(r8.z))).x;

            r4.x = (selectBits(uvec4(r4.x), uvec4(r6.w), notEqual(uvec4(r8.y), uvec4(0u)))).x;

            r2.w = (selectBits(uvec4(r4.x), uvec4(r6.x), notEqual(uvec4(r8.x), uvec4(0u)))).w;

        }

        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

        if ((uvec4(r6.y)).x != 0u) {

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.z))))).x;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xwxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xwxx)))).xy;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xyxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xyxx)))).xy;

            r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.x))))).x;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r5.y))))).y;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r3.z))))).z;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

            r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).x;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.x = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r4.x))).x;

            r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

        } else {

            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.zwzz)).xy, (uintBitsToFloat(r5.zwzz)).xy)))).x;

            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.x))))).x;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.zwzz))))))).xy;

            r6.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).x;

            r6.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r6.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r6.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

            r5.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.ywyy)).xy, (uintBitsToFloat(r6.ywyy)).xy)))).y;

            r5.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.y))))).y;

            r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) + uintBitsToFloat(uvec4(r6.x))))).y;

            r6.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r7.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.w))))).z;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

            r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.y))))).y;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

            r7.yz = (floatBitsToUint((uintBitsToFloat(r7.yyzy) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).yz;

            r8.yz = (selectBits(r5.xxzx, r7.yyzy, notEqual(r4.yyyy, uvec4(0u)))).yz;

            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.x)), uintBitsToFloat(uvec4(r8.y))))).y;

            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r8.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) + uintBitsToFloat(uvec4(r8.y))))).x;

            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r8.xzxx)).xy, (uintBitsToFloat(r8.xzxx)).xy)))).y;

            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

            r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r8.z))))).x;

            r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r8.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r5.x = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r5.z))).x;

            r5.x = (floatBitsToUint(vec4(ivec4(uvec4(r5.x))))).x;

            r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) * uintBitsToFloat(uvec4(r5.x))))).y;

            r4.y = ((uvec4(r4.y) & uvec4(r6.w))).y;

            r4.y = (selectBits(uvec4(r4.y), uvec4(r5.y), notEqual(uvec4(r6.y), uvec4(0u)))).y;

            r3.z = (selectBits(uvec4(r4.y), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

        }

        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

        r5.yz = (floatBitsToUint((uintBitsToFloat(r4.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(r2.yyzy)))).yz;

        if ((uvec4(r6.z)).x != 0u) {

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.y))))).x;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xzxx)))).xy;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

            r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(r3.z))))).z;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

            r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).y;

            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.x = (((uvec4(0u) - uvec4(r4.y)) + uvec4(r4.x))).x;

            r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

        } else {

            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.yzyy)).xy, (uintBitsToFloat(r5.yzyy)).xy)))).x;

            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r4.x))))).x;

            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.yzyy))))))).xy;

            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).y;

            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r5.xy = (floatBitsToUint(max(uintBitsToFloat(r6.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).w;

            r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r5.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).zzzz), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.z))))).z;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).z;

            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

            r6.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r6.yz = (selectBits(r6.xxzx, r6.yywy, notEqual(r4.zzzz, uvec4(0u)))).yz;

            r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r6.y))))).z;

            r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) + uintBitsToFloat(uvec4(r6.y))))).x;

            r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).z;

            r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).w;

            r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.w = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r5.z))).w;

            r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

            r4.z = ((uvec4(r4.z) & uvec4(r5.w))).z;

            r4.y = (selectBits(uvec4(r4.z), uvec4(r4.y), notEqual(uvec4(r5.y), uvec4(0u)))).y;

            r3.z = (selectBits(uvec4(r4.y), uvec4(r4.x), notEqual(uvec4(r5.x), uvec4(0u)))).z;

        }

        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

    } else {

        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40c00000u))))).w;

        if ((uvec4(r2.w)).x != 0u) {

            r4.xyz = (floatBitsToUint((uintBitsToFloat(r2.zyzz) * uintBitsToFloat(uvec4(0x3ec80de5u, 0x3ec80de5u, 0x3f6ba637u, 0x00000000u))))).xyz;

            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

            r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc126e979u))))).x;

            r4.y = (uvec4(0x00000000u)).y;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbec80de5u))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.z)))))))).x;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0xbec80de5u)) + uintBitsToFloat(uvec4(r4.z))))).y;

            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4126e979u))))).x;

            r5.y = (uvec4(0x00000000u)).y;

            r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41333333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

        } else {

            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40e00000u))))).w;

            if ((uvec4(r2.w)).x != 0u) {

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0xc0b4fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

                if ((uvec4(r3.z)).x != 0u) {

                    r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                    r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                    r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.w))))).y;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).z;

                    r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                    r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).w;

                    r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r4.x = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r4.x))).x;

                    r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

                } else {

                    r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).x;

                    r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                    r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.x))))).x;

                    r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                    r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

                    r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                    r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).w;

                    r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                    r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

                    r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                    r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                    r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                    r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                    r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                    r5.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                    r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r2.wwww, uvec4(0u)))).yz;

                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r5.y))))).w;

                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r5.y))))).x;

                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).w;

                    r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                    r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).z;

                    r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

                    r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                    r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

                    r2.w = ((uvec4(r2.w) & uvec4(r6.z))).w;

                    r2.w = (selectBits(uvec4(r2.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

                    r3.z = (selectBits(uvec4(r2.w), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

                }

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))).w;

                r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x40b4fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))).w;

                r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).w;

                if ((uvec4(r4.w)).x != 0u) {

                    r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                    r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

                    r4.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                    r5.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).x;

                    r5.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxx)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                    r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                    r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r4.w))))).y;

                    r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

                    r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r4.x))))).x;

                    r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

                    r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).x;

                    r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                    r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                    r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.w)))))))).w;

                    r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.w))))).x;

                    r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r4.w = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r4.w))).w;

                    r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(uvec4(r4.x))))).x;

                } else {

                    r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).w;

                    r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                    r4.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r4.w))))).w;

                    r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                    r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

                    r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                    r5.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).y;

                    r5.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.y))))).y;

                    r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r5.y))))).y;

                    r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                    r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                    r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                    r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                    r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                    r7.xy = (floatBitsToUint((uintBitsToFloat(r7.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                    r7.yz = (selectBits(r5.xxzx, r7.xxyx, notEqual(r2.wwww, uvec4(0u)))).yz;

                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r7.y))))).w;

                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r7.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r7.y))))).x;

                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xzxx)).xy, (uintBitsToFloat(r7.xzxx)).xy)))).w;

                    r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                    r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r7.z))))).z;

                    r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r7.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r5.x))).z;

                    r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                    r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

                    r2.w = ((uvec4(r2.w) & uvec4(r6.z))).w;

                    r2.w = (selectBits(uvec4(r2.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

                    r4.x = (selectBits(uvec4(r2.w), uvec4(r4.w), notEqual(uvec4(r6.x), uvec4(0u)))).x;

                }

                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.x))))).x;

            } else {

                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41000000u))))).w;

                if ((uvec4(r2.w)).x != 0u) {

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                    r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40d930beu, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

                    if ((uvec4(r3.z)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                        r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.w))))).y;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).w;

                        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.x = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r4.x))).x;

                        r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

                    } else {

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).x;

                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                        r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

                        r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                        r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).w;

                        r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

                        r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                        r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                        r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                        r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                        r5.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                        r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r2.wwww, uvec4(0u)))).yz;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r5.y))))).w;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r5.y))))).x;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).w;

                        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                        r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).z;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

                        r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

                        r2.w = ((uvec4(r2.w) & uvec4(r6.z))).w;

                        r2.w = (selectBits(uvec4(r2.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

                        r3.z = (selectBits(uvec4(r2.w), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

                    }

                    r4.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxyy)))).xyzw;

                    r4.xyzw = (floatBitsToUint((uintBitsToFloat(r4.xyzw) * uintBitsToFloat(uvec4(0xc099999au, 0xc099999au, 0x4099999au, 0xc099999au)) + uintBitsToFloat(r2.yzyz)))).xyzw;

                    r5.xy = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyxx)))).xy;

                    r5.zw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f800000u, 0x3f800000u))))).zw;

                    if ((uvec4(r5.z)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).w;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r6.xyxx)).xy)))).w;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

                        r7.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r6.x))))).x;

                        r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r6.y))))).y;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(r2.w))))).w;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r7.xyxx)))).xy;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(r6.xyxx)).xy)))).w;

                        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).z;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                        r6.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).x;

                        r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r5.z = (((uvec4(0u) - uvec4(r6.x)) + uvec4(r5.z))).z;

                        r5.z = (floatBitsToUint(vec4(ivec4(uvec4(r5.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r5.z))))).w;

                    } else {

                        r5.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                        r5.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.z))))).z;

                        r5.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r5.z))))).z;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                        r6.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).w;

                        r6.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r6.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r7.xy = (floatBitsToUint(max(uintBitsToFloat(r6.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(r7.xyxx)).xy)))).y;

                        r6.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r6.y))))).y;

                        r6.y = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) + uintBitsToFloat(uvec4(r6.w))))).y;

                        r7.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                        r6.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.y))))).z;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                        r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.y))))).y;

                        r8.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                        r8.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                        r8.xy = (floatBitsToUint((uintBitsToFloat(r8.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                        r8.yz = (selectBits(r6.xxzx, r8.xxyx, notEqual(r4.yyyy, uvec4(0u)))).yz;

                        r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.w)), uintBitsToFloat(uvec4(r8.y))))).y;

                        r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r8.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) + uintBitsToFloat(uvec4(r8.y))))).x;

                        r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r8.xzxx)).xy, (uintBitsToFloat(r8.xzxx)).xy)))).y;

                        r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                        r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r8.z))))).x;

                        r6.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r8.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r5.x = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r6.x))).x;

                        r5.x = (floatBitsToUint(vec4(ivec4(uvec4(r5.x))))).x;

                        r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) * uintBitsToFloat(uvec4(r5.x))))).y;

                        r4.y = ((uvec4(r4.y) & uvec4(r7.z))).y;

                        r4.y = (selectBits(uvec4(r4.y), uvec4(r6.y), notEqual(uvec4(r7.y), uvec4(0u)))).y;

                        r2.w = (selectBits(uvec4(r4.y), uvec4(r5.z), notEqual(uvec4(r7.x), uvec4(0u)))).w;

                    }

                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                    if ((uvec4(r5.w)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.z))))).x;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xwxx)))).xy;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

                        r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.y))))).y;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                        r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).y;

                        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.x = (((uvec4(0u) - uvec4(r4.y)) + uvec4(r4.x))).x;

                        r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

                    } else {

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).x;

                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.x))))).x;

                        r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zwzz))))))).xy;

                        r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).y;

                        r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r5.xz = (floatBitsToUint(max(uintBitsToFloat(r6.xxyx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xz;

                        r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

                        r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) + uintBitsToFloat(uvec4(r4.y))))).y;

                        r5.xzw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x40400000u, 0x40800000u))))).xzw;

                        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).z;

                        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.w))))).z;

                        r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).w;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.w))))).w;

                        r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                        r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                        r6.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                        r6.yz = (selectBits(r6.xxzx, r6.yywy, notEqual(r4.wwww, uvec4(0u)))).yz;

                        r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(r6.y))))).z;

                        r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) + uintBitsToFloat(uvec4(r6.y))))).x;

                        r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).z;

                        r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).w;

                        r5.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r4.w = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r5.y))).w;

                        r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

                        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                        r4.z = ((uvec4(r4.z) & uvec4(r5.w))).z;

                        r4.y = (selectBits(uvec4(r4.z), uvec4(r4.y), notEqual(uvec4(r5.z), uvec4(0u)))).y;

                        r3.z = (selectBits(uvec4(r4.y), uvec4(r4.x), notEqual(uvec4(r5.x), uvec4(0u)))).z;

                    }

                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                } else {

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41100000u))))).w;

                    if ((uvec4(r2.w)).x != 0u) {

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc126e979u))))).x;

                        r4.y = (uvec4(0x00000000u)).y;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(r2.yzyy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f99999au, 0x41933333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4126e979u))))).x;

                        r4.y = (uvec4(0x00000000u)).y;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(r2.yzyy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f99999au, 0x41933333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f99999au, 0x41333333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                    } else {

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41200000u))))).w;

                        if ((uvec4(r2.w)).x != 0u) {

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                            r5.y = (uvec4(0x00000000u)).y;

                            r4.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x414ccccdu)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                            r5.y = (uvec4(0x00000000u)).y;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x414ccccdu, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                        } else {

                            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41300000u))))).w;

                            if ((uvec4(r2.w)).x != 0u) {

                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                r4.y = (uvec4(0x00000000u)).y;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                r5.y = (uvec4(0x00000000u)).y;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyyz))))))).zw;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                r6.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r6.xyxx)))).xy;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r6.xyxx))))))).xy;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx)))) + uintBitsToFloat(r6.xyxx)))).xy;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                            } else {

                                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41400000u))))).w;

                                if ((uvec4(r2.w)).x != 0u) {

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbf3504f7u))))).w;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                    r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc151eb85u))))).x;

                                    r5.y = (uvec4(0x00000000u)).y;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x4159999au)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                    r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                    r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4151eb85u))))).x;

                                    r5.y = (uvec4(0x00000000u)).y;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x4159999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                    r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                    r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                    r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) + uintBitsToFloat(uvec4(r4.z))))).x;

                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.x))))).z;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).x;

                                    r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(uvec4(0xbf3504f7u, 0x3f3504f7u, 0x00000000u, 0x00000000u))).xy)))).y;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                    r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r4.x))))).w;

                                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                } else {

                                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41500000u))))).w;

                                    if ((uvec4(r2.w)).x != 0u) {

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                        r4.y = (uvec4(0x00000000u)).y;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                        r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                        r5.y = (uvec4(0x00000000u)).y;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                        r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyyz))))))).zw;

                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                        r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                        r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                        r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                    } else {

                                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41600000u))))).w;

                                        if ((uvec4(r2.w)).x != 0u) {

                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                            r4.y = (uvec4(0x00000000u)).y;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                            r5.y = (uvec4(0x00000000u)).y;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                            r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                            r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                        } else {

                                            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41700000u))))).w;

                                            if ((uvec4(r2.w)).x != 0u) {

                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                                r4.y = (uvec4(0x00000000u)).y;

                                                r4.xy = (floatBitsToUint((uintBitsToFloat(r2.yzyy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                            } else {

                                                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41800000u))))).w;

                                                if ((uvec4(r2.w)).x != 0u) {

                                                    r4.xyz = (floatBitsToUint((uintBitsToFloat(r2.zyzz) * uintBitsToFloat(uvec4(0x3ec80de5u, 0x3ec80de5u, 0x3f6ba637u, 0x00000000u))))).xyz;

                                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                                                    r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) + uintBitsToFloat(uvec4(r4.y))))).y;

                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc126e979u))))).x;

                                                    r4.y = (uvec4(0x00000000u)).y;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbec80de5u))))).z;

                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.z)))))))).x;

                                                    r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0xbec80de5u)) + uintBitsToFloat(uvec4(r4.z))))).y;

                                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4126e979u))))).x;

                                                    r5.y = (uvec4(0x00000000u)).y;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                    r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                    r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                                } else {

                                                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41880000u))))).w;

                                                    if ((uvec4(r2.w)).x != 0u) {

                                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                                                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                                    } else {

                                                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41900000u))))).w;

                                                        if ((uvec4(r2.w)).x != 0u) {

                                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbf3504f7u))))).w;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc151eb85u))))).x;

                                                            r5.y = (uvec4(0x00000000u)).y;

                                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x4159999au)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                            r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                            r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4151eb85u))))).x;

                                                            r5.y = (uvec4(0x00000000u)).y;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x4159999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                            r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) + uintBitsToFloat(uvec4(r4.z))))).x;

                                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).x;

                                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf3504f7u, 0x3f3504f7u))))).zw;

                                                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.z))))).y;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r4.x))))).w;

                                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.w)))))))).x;

                                                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(uvec4(r4.w))))).y;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                                            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                                        } else {

                                                            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41980000u))))).w;

                                                            if ((uvec4(r2.w)).x != 0u) {

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                                                r4.y = (uvec4(0x00000000u)).y;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyyz))))))).zw;

                                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                                                            } else {

                                                                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41a00000u))))).w;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                                                r4.y = (uvec4(0x00000000u)).y;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                                                r5.y = (uvec4(0x00000000u)).y;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                r5.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r5.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) + uintBitsToFloat(uvec4(r5.z))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.z))))).z;

                                                                r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                                r6.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                                r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx)))) + uintBitsToFloat(r6.xxyx)))).yz;

                                                                r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3f75c28fu, 0x41733333u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyzy))))))).yz;

                                                                r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.y))))).x;

                                                                r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                                                                r2.yz = (floatBitsToUint(max(uintBitsToFloat(r2.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                                r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).y;

                                                                r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

                                                                r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r4.x))))).y;

                                                                r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r3.z))))).y;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx)))) + uintBitsToFloat(r6.xyxx)))).xy;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                                r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                                r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.y))))).y;

                                                                r2.x = ((uvec4(r2.y) & uvec4(r2.w))).x;

                                                            }

                                                        }

                                                    }

                                                }

                                            }

                                        }

                                    }

                                }

                            }

                        }

                    }

                }

            }

        }

    }

}

r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x3e000000u))))).x;

r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.x)), uintBitsToFloat(uvec4(r2.x))))).x;

r2.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).w)), uintBitsToFloat(uvec4(0x3f000000u))))).x;

if ((uvec4(r2.x)).x != 0u) {

    r2.xy = (floatBitsToUint((uintBitsToFloat(r0.yxyy) * uintBitsToFloat(uvec4(0x41000000u, 0x41000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xc0000000u, 0xc0400000u, 0x00000000u, 0x00000000u))))).xy;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyx) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e800000u, 0x3e800000u))))).zw;

    r2.zw = (floatBitsToUint(roundEven(uintBitsToFloat(r2.zzzw)))).zw;

    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wzww)))) * uintBitsToFloat(uvec4(0x40800000u, 0x40800000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xyxx)))).xy;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40a00000u, 0x40a00000u))))).zw;

    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r2.z))))).z;

    r4.xy = (floatBitsToUint((uintBitsToFloat(r3.zzzz) * uintBitsToFloat(uvec4(0x3ebb67a1u, 0x3ebb67a1u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.zwzz)))).xy;

    r4.xy = (floatBitsToUint(floor(uintBitsToFloat(r4.xyxx)))).xy;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r4.x))))).z;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r3.zzzz) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u)) + uintBitsToFloat(r2.zzzw)))).zw;

    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), greaterThanEqual(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.w))))).z;

    r5.x = ((uvec4(r3.z) & uvec4(0x3f800000u))).x;

    r5.y = (selectBits(uvec4(0x3f800000u), uvec4(0x00000000u), notEqual(uvec4(r3.z), uvec4(0u)))).y;

    r4.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

    r4.zw = (floatBitsToUint((uintBitsToFloat(r4.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e586595u, 0x3e586595u))))).zw;

    r5.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf13cd36u, 0xbf13cd36u))))).zw;

    r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).x;

    r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).y;

    r6.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.zwzz)).xy, (uintBitsToFloat(r5.zwzz)).xy)))).z;

    r6.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r6.xyzx)))) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).xyz;

    r6.xyz = (floatBitsToUint(max(uintBitsToFloat(r6.xyzx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyz;

    r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

    r6.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r6.xyzx)))).xyz;

    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).z;

    r6.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).w;

    {
    vec4 angle = uintBitsToFloat(uvec4(r3.z));
    r7.x = (floatBitsToUint(sin(angle))).x;
    }

    {
    vec4 angle = uintBitsToFloat(uvec4(r6.w));
    r7.y = (floatBitsToUint(sin(angle))).y;
    }

    r7.xy = (floatBitsToUint((uintBitsToFloat(r7.xyxx) * uintBitsToFloat(uvec4(0x472aee8cu, 0x472aee8cu, 0x00000000u, 0x00000000u))))).xy;

    r7.xy = (floatBitsToUint(fract(uintBitsToFloat(r7.xyxx)))).xy;

    r7.xy = (floatBitsToUint((uintBitsToFloat(r7.xyxx) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(uvec4(0xbf800000u, 0xbf800000u, 0x00000000u, 0x00000000u))))).xy;

    r7.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r7.xyxx)).xy)))).x;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(r5.xxxy)))).zw;

    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).z;

    r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

    {
    vec4 angle = uintBitsToFloat(uvec4(r3.z));
    r5.x = (floatBitsToUint(sin(angle))).x;
    }

    {
    vec4 angle = uintBitsToFloat(uvec4(r2.z));
    r5.y = (floatBitsToUint(sin(angle))).y;
    }

    r2.zw = (floatBitsToUint((uintBitsToFloat(r5.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

    r2.zw = (floatBitsToUint(fract(uintBitsToFloat(r2.zzzw)))).zw;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

    r7.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).y;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f800000u, 0x3f800000u))))).zw;

    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x42fe3333u, 0x439bd99au, 0x00000000u, 0x00000000u))).xy)))).z;

    r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(uvec4(0x4386c000u, 0x43374ccdu, 0x00000000u, 0x00000000u))).xy)))).z;

    {
    vec4 angle = uintBitsToFloat(uvec4(r3.z));
    r4.x = (floatBitsToUint(sin(angle))).x;
    }

    {
    vec4 angle = uintBitsToFloat(uvec4(r2.z));
    r4.y = (floatBitsToUint(sin(angle))).y;
    }

    r2.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x472aee8cu, 0x472aee8cu))))).zw;

    r2.zw = (floatBitsToUint(fract(uintBitsToFloat(r2.zzzw)))).zw;

    r2.zw = (floatBitsToUint((uintBitsToFloat(r2.zzzw) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40000000u)) + uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf800000u, 0xbf800000u))))).zw;

    r7.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

    r4.xyz = (floatBitsToUint((uintBitsToFloat(r6.xyzx) * uintBitsToFloat(r7.xyzx)))).xyz;

    r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyzx)).xyz, (uintBitsToFloat(uvec4(0x428c0000u, 0x428c0000u, 0x428c0000u, 0x00000000u))).xyz)))).z;

    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x40c90fdau))))).w;

    r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x3f19999au)) + uintBitsToFloat(uvec4(0xbe99999au))))).z;

    {
    vec4 angle = uintBitsToFloat(uvec4(r2.w));
    r4.x = (floatBitsToUint(sin(angle))).x;
    r5.x = (floatBitsToUint(cos(angle))).x;
    }

    r4.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) * uintBitsToFloat(r4.xxxx)))).xy;

    r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(r5.x)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).y;

    r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(r5.x)) + uintBitsToFloat(uvec4(r4.y))))).z;

    r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.zzzz)))) + uintBitsToFloat(r5.yyzy)))).yz;

    if ((uvec4(r0.z)).x != 0u) {

        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41800000u))))).w;

        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

        if ((uvec4(r3.z)).x != 0u) {

            r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xzxx)))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

            r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x41800000u)) + uintBitsToFloat(uvec4(r4.y))))).y;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.x))))).x;

            r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xwxx)).xy, (uintBitsToFloat(r2.xwxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).w;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).z;

            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.w = (((uvec4(0u) - uvec4(r3.z)) + uvec4(r2.w))).w;

            r2.w = (floatBitsToUint(vec4(ivec4(uvec4(r2.w))))).w;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r2.x))))).x;

        } else {

            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

            r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x41800000u)) + uintBitsToFloat(uvec4(r2.w))))).w;

            r4.xy = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[135]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x00000000u))))).xy;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x41800000u, 0x41800000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).z;

            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

            r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

            r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc2000000u))))).z;

            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4113cd3au)) + uintBitsToFloat(uvec4(r2.z))))).z;

            r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.w))))).w;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

            r5.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r4.wwww, uvec4(0u)))).yz;

            r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(r5.y))))).z;

            r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) + uintBitsToFloat(uvec4(r5.y))))).x;

            r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

            r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).w;

            r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.w = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r5.x))).w;

            r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

            r3.z = (selectBits(uvec4(r4.z), uvec4(r3.z), notEqual(uvec4(r4.y), uvec4(0u)))).z;

            r2.x = (selectBits(uvec4(r3.z), uvec4(r2.w), notEqual(uvec4(r4.x), uvec4(0u)))).x;

        }

    } else {

        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40a00000u))))).w;

        if ((uvec4(r2.w)).x != 0u) {

            r4.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(uvec4(0x4099999au, 0x4099999au, 0xc099999au, 0xc099999au))))).xyzw;

            r5.yz = (floatBitsToUint((uintBitsToFloat(r4.wwyw) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(r2.yyzy)))).yz;

            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

            if ((uvec4(r3.z)).x != 0u) {

                r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.y))))).x;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r5.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r5.xxxz)))).xw;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xwxx)).xy)))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r5.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r5.xxxw)))).xw;

                r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.x))))).x;

                r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r5.w))))).y;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).z;

                r5.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r6.xxxy)))).xw;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xwxx)).xy, (uintBitsToFloat(r5.xwxx)).xy)))).z;

                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.x)))))))).x;

                r5.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.x))))).w;

                r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r5.x = (((uvec4(0u) - uvec4(r5.w)) + uvec4(r5.x))).x;

                r5.x = (floatBitsToUint(vec4(ivec4(uvec4(r5.x))))).x;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r5.x))))).z;

            } else {

                r5.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.yzyy)).xy, (uintBitsToFloat(r5.yzyy)).xy)))).x;

                r5.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.x))))).x;

                r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r5.x))))).x;

                r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.yzyy))))))).xy;

                r5.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).y;

                r5.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                r6.yw = (floatBitsToUint(max(uintBitsToFloat(r6.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                r5.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.ywyy)).xy, (uintBitsToFloat(r6.ywyy)).xy)))).w;

                r5.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.w))))).w;

                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.w)) + uintBitsToFloat(uvec4(r5.y))))).y;

                r7.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                r5.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.z))))).z;

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).w;

                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                r8.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                r8.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                r6.yw = (floatBitsToUint((uintBitsToFloat(r8.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                r6.yz = (selectBits(r6.xxzx, r6.yywy, notEqual(r2.wwww, uvec4(0u)))).yz;

                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.w)), uintBitsToFloat(uvec4(r6.y))))).w;

                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r6.y))))).x;

                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).w;

                r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).z;

                r5.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r5.z = (((uvec4(0u) - uvec4(r5.z)) + uvec4(r5.w))).z;

                r5.z = (floatBitsToUint(vec4(ivec4(uvec4(r5.z))))).z;

                r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r5.z))))).w;

                r2.w = ((uvec4(r2.w) & uvec4(r7.z))).w;

                r2.w = (selectBits(uvec4(r2.w), uvec4(r5.y), notEqual(uvec4(r7.y), uvec4(0u)))).w;

                r3.z = (selectBits(uvec4(r2.w), uvec4(r5.x), notEqual(uvec4(r7.x), uvec4(0u)))).z;

            }

            r5.xyzw = (floatBitsToUint((uintBitsToFloat(r4.xxyz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxyy) + uintBitsToFloat(r2.yzyz)))).xyzw;

            r4.xyz = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyzx)))).xyz;

            r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xyzx), uintBitsToFloat(uvec4(0x3f800000u, 0x3f800000u, 0x3f800000u, 0x00000000u))))).xyz;

            if ((uvec4(r6.x)).x != 0u) {

                r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.x))))).x;

                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xyxx)).xy)))).w;

                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r6.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r5.xxxy)))).xw;

                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r6.xwxx)).xy)))).w;

                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r6.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r6.xxxw)))).xw;

                r7.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r6.x))))).x;

                r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r6.w))))).y;

                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(r2.w))))).w;

                r6.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r7.xxxy)))).xw;

                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xwxx)).xy, (uintBitsToFloat(r6.xwxx)).xy)))).w;

                r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.x)))))))).x;

                r6.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.x))))).w;

                r6.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r6.x = (((uvec4(0u) - uvec4(r6.w)) + uvec4(r6.x))).x;

                r6.x = (floatBitsToUint(vec4(ivec4(uvec4(r6.x))))).x;

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r6.x))))).w;

            } else {

                r6.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).x;

                r6.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r6.x))))).x;

                r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r6.x))))).x;

                r7.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.xyxx))))))).xy;

                r6.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.y)), uintBitsToFloat(uvec4(r7.x))))).w;

                r6.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r6.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r7.yw = (floatBitsToUint(max(uintBitsToFloat(r7.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                r7.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.ywyy)).xy, (uintBitsToFloat(r7.ywyy)).xy)))).y;

                r7.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r7.y))))).y;

                r6.w = (floatBitsToUint((uintBitsToFloat(uvec4(r6.w)) + uintBitsToFloat(uvec4(r7.y))))).w;

                r8.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                r7.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.y))))).z;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).x;

                r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).x;

                r9.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).y;

                r9.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z)))))))).z;

                r9.xy = (floatBitsToUint((uintBitsToFloat(r9.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                r9.yz = (selectBits(r7.xxzx, r9.xxyx, notEqual(r4.xxxx, uvec4(0u)))).yz;

                r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.y)), uintBitsToFloat(uvec4(r9.y))))).x;

                r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r9.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x))))) + uintBitsToFloat(uvec4(r9.y))))).x;

                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r9.xzxx)).xy, (uintBitsToFloat(r9.xzxx)).xy)))).x;

                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                r5.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r9.z))))).y;

                r7.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r9.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r5.y = (((uvec4(0u) - uvec4(r5.y)) + uvec4(r7.x))).y;

                r5.y = (floatBitsToUint(vec4(ivec4(uvec4(r5.y))))).y;

                r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x))))) * uintBitsToFloat(uvec4(r5.y))))).x;

                r4.x = ((uvec4(r4.x) & uvec4(r8.z))).x;

                r4.x = (selectBits(uvec4(r4.x), uvec4(r6.w), notEqual(uvec4(r8.y), uvec4(0u)))).x;

                r2.w = (selectBits(uvec4(r4.x), uvec4(r6.x), notEqual(uvec4(r8.x), uvec4(0u)))).w;

            }

            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

            if ((uvec4(r6.y)).x != 0u) {

                r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.z))))).x;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xwxx)).xy)))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xwxx)))).xy;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xyxx)).xy)))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xyxx)))).xy;

                r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.x))))).x;

                r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r5.y))))).y;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r3.z))))).z;

                r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).z;

                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).x;

                r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r4.x = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r4.x))).x;

                r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

            } else {

                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.zwzz)).xy, (uintBitsToFloat(r5.zwzz)).xy)))).x;

                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.x))))).x;

                r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.zwzz))))))).xy;

                r6.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).x;

                r6.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r6.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r6.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                r5.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.ywyy)).xy, (uintBitsToFloat(r6.ywyy)).xy)))).y;

                r5.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.y))))).y;

                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) + uintBitsToFloat(uvec4(r6.x))))).y;

                r6.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                r7.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

                r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.w))))).z;

                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.y))))).y;

                r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                r7.yz = (floatBitsToUint((uintBitsToFloat(r7.yyzy) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x3f000000u, 0x00000000u))))).yz;

                r8.yz = (selectBits(r5.xxzx, r7.yyzy, notEqual(r4.yyyy, uvec4(0u)))).yz;

                r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.x)), uintBitsToFloat(uvec4(r8.y))))).y;

                r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                r8.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) + uintBitsToFloat(uvec4(r8.y))))).x;

                r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r8.xzxx)).xy, (uintBitsToFloat(r8.xzxx)).xy)))).y;

                r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r8.z))))).x;

                r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r8.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r5.x = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r5.z))).x;

                r5.x = (floatBitsToUint(vec4(ivec4(uvec4(r5.x))))).x;

                r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) * uintBitsToFloat(uvec4(r5.x))))).y;

                r4.y = ((uvec4(r4.y) & uvec4(r6.w))).y;

                r4.y = (selectBits(uvec4(r4.y), uvec4(r5.y), notEqual(uvec4(r6.y), uvec4(0u)))).y;

                r3.z = (selectBits(uvec4(r4.y), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

            }

            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

            r5.yz = (floatBitsToUint((uintBitsToFloat(r4.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(r2.yyzy)))).yz;

            if ((uvec4(r6.z)).x != 0u) {

                r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r5.y))))).x;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r5.xzxx)).xy)))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r5.xzxx)))).xy;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

                r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r4.y))))).y;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(r3.z))))).z;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).y;

                r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                r4.x = (((uvec4(0u) - uvec4(r4.y)) + uvec4(r4.x))).x;

                r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

            } else {

                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.yzyy)).xy, (uintBitsToFloat(r5.yzyy)).xy)))).x;

                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r4.x))))).x;

                r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.yzyy))))))).xy;

                r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).y;

                r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                r5.xy = (floatBitsToUint(max(uintBitsToFloat(r6.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(r5.xyxx)).xy)))).w;

                r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

                r5.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).zzzz), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r5.z))))).z;

                r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).z;

                r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

                r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                r6.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                r6.yz = (selectBits(r6.xxzx, r6.yywy, notEqual(r4.zzzz, uvec4(0u)))).yz;

                r4.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r6.y))))).z;

                r4.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) + uintBitsToFloat(uvec4(r6.y))))).x;

                r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).z;

                r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).w;

                r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r4.w = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r5.z))).w;

                r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

                r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                r4.z = ((uvec4(r4.z) & uvec4(r5.w))).z;

                r4.y = (selectBits(uvec4(r4.z), uvec4(r4.y), notEqual(uvec4(r5.y), uvec4(0u)))).y;

                r3.z = (selectBits(uvec4(r4.y), uvec4(r4.x), notEqual(uvec4(r5.x), uvec4(0u)))).z;

            }

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

        } else {

            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40c00000u))))).w;

            if ((uvec4(r2.w)).x != 0u) {

                r4.xyz = (floatBitsToUint((uintBitsToFloat(r2.zyzz) * uintBitsToFloat(uvec4(0x3ec80de5u, 0x3ec80de5u, 0x3f6ba637u, 0x00000000u))))).xyz;

                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) + uintBitsToFloat(uvec4(r4.y))))).y;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc126e979u))))).x;

                r4.y = (uvec4(0x00000000u)).y;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbec80de5u))))).z;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.z)))))))).x;

                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0xbec80de5u)) + uintBitsToFloat(uvec4(r4.z))))).y;

                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4126e979u))))).x;

                r5.y = (uvec4(0x00000000u)).y;

                r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41333333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

            } else {

                r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40e00000u))))).w;

                if ((uvec4(r2.w)).x != 0u) {

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                    r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0xc0b4fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                    r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

                    if ((uvec4(r3.z)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                        r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.w))))).y;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).w;

                        r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.x = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r4.x))).x;

                        r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

                    } else {

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).x;

                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                        r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

                        r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                        r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).w;

                        r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

                        r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                        r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                        r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                        r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                        r5.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                        r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r2.wwww, uvec4(0u)))).yz;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r5.y))))).w;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r5.y))))).x;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).w;

                        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                        r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).z;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

                        r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

                        r2.w = ((uvec4(r2.w) & uvec4(r6.z))).w;

                        r2.w = (selectBits(uvec4(r2.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

                        r3.z = (selectBits(uvec4(r2.w), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

                    }

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))).w;

                    r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x40b4fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))).w;

                    r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).w;

                    if ((uvec4(r4.w)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                        r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).w;

                        r4.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                        r5.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).x;

                        r5.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxx)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                        r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r4.w))))).y;

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).x;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0x400d0c80u))))).x;

                        r4.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r4.x))))).x;

                        r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).x;

                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                        r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                        r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.w)))))))).w;

                        r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.w))))).x;

                        r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r4.w = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r4.w))).w;

                        r4.w = (floatBitsToUint(vec4(ivec4(uvec4(r4.w))))).w;

                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) * uintBitsToFloat(uvec4(r4.x))))).x;

                    } else {

                        r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).w;

                        r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                        r4.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r4.w))))).w;

                        r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                        r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

                        r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                        r5.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).y;

                        r5.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.y))))).y;

                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) + uintBitsToFloat(uvec4(r5.y))))).y;

                        r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                        r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                        r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                        r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                        r7.xy = (floatBitsToUint((uintBitsToFloat(r7.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                        r7.yz = (selectBits(r5.xxzx, r7.xxyx, notEqual(r2.wwww, uvec4(0u)))).yz;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r7.y))))).w;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r7.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r7.y))))).x;

                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xzxx)).xy, (uintBitsToFloat(r7.xzxx)).xy)))).w;

                        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                        r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r7.z))))).z;

                        r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r7.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r5.x))).z;

                        r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                        r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

                        r2.w = ((uvec4(r2.w) & uvec4(r6.z))).w;

                        r2.w = (selectBits(uvec4(r2.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

                        r4.x = (selectBits(uvec4(r2.w), uvec4(r4.w), notEqual(uvec4(r6.x), uvec4(0u)))).x;

                    }

                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(r4.x))))).x;

                } else {

                    r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41000000u))))).w;

                    if ((uvec4(r2.w)).x != 0u) {

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                        r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40d930beu, 0x00000000u)) + uintBitsToFloat(r2.yyzy)))).yz;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).w;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

                        if ((uvec4(r3.z)).x != 0u) {

                            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).xw;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxw)))).xw;

                            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                            r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.w))))).y;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).z;

                            r4.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).xw;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xwxx)).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).w;

                            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                            r4.x = (((uvec4(0u) - uvec4(r4.w)) + uvec4(r4.x))).x;

                            r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

                        } else {

                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).x;

                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r4.x))))).x;

                            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).y;

                            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                            r5.yw = (floatBitsToUint(max(uintBitsToFloat(r5.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                            r4.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.ywyy)).xy, (uintBitsToFloat(r5.ywyy)).xy)))).w;

                            r4.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.w))))).w;

                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.y))))).y;

                            r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                            r4.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).w;

                            r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

                            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                            r5.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                            r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r2.wwww, uvec4(0u)))).yz;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r5.y))))).w;

                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) + uintBitsToFloat(uvec4(r5.y))))).x;

                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).w;

                            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).z;

                            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

                            r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                            r2.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w))))) * uintBitsToFloat(uvec4(r4.z))))).w;

                            r2.w = ((uvec4(r2.w) & uvec4(r6.z))).w;

                            r2.w = (selectBits(uvec4(r2.w), uvec4(r4.y), notEqual(uvec4(r6.y), uvec4(0u)))).w;

                            r3.z = (selectBits(uvec4(r2.w), uvec4(r4.x), notEqual(uvec4(r6.x), uvec4(0u)))).z;

                        }

                        r4.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxyy)))).xyzw;

                        r4.xyzw = (floatBitsToUint((uintBitsToFloat(r4.xyzw) * uintBitsToFloat(uvec4(0xc099999au, 0xc099999au, 0x4099999au, 0xc099999au)) + uintBitsToFloat(r2.yzyz)))).xyzw;

                        r5.xy = (floatBitsToUint((uintBitsToFloat(r1.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyxx)))).xy;

                        r5.zw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f800000u, 0x3f800000u))))).zw;

                        if ((uvec4(r5.z)).x != 0u) {

                            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).w;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r6.xyxx)).xy)))).w;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

                            r7.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r6.x))))).x;

                            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r6.y))))).y;

                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(r2.w))))).w;

                            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r7.xyxx)))).xy;

                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(r6.xyxx)).xy)))).w;

                            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).z;

                            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                            r6.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).x;

                            r5.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r5.z = (((uvec4(0u) - uvec4(r6.x)) + uvec4(r5.z))).z;

                            r5.z = (floatBitsToUint(vec4(ivec4(uvec4(r5.z))))).z;

                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) * uintBitsToFloat(uvec4(r5.z))))).w;

                        } else {

                            r5.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                            r5.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r5.z))))).z;

                            r5.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r5.z))))).z;

                            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                            r6.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).w;

                            r6.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r6.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r7.xy = (floatBitsToUint(max(uintBitsToFloat(r6.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r6.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(r7.xyxx)).xy)))).y;

                            r6.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r6.y))))).y;

                            r6.y = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) + uintBitsToFloat(uvec4(r6.w))))).y;

                            r7.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                            r6.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).w;

                            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.y))))).z;

                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                            r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.y))))).y;

                            r8.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                            r8.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                            r8.xy = (floatBitsToUint((uintBitsToFloat(r8.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                            r8.yz = (selectBits(r6.xxzx, r8.xxyx, notEqual(r4.yyyy, uvec4(0u)))).yz;

                            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.w)), uintBitsToFloat(uvec4(r8.y))))).y;

                            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                            r8.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) + uintBitsToFloat(uvec4(r8.y))))).x;

                            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r8.xzxx)).xy, (uintBitsToFloat(r8.xzxx)).xy)))).y;

                            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                            r5.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r8.z))))).x;

                            r6.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r8.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                            r5.x = (((uvec4(0u) - uvec4(r5.x)) + uvec4(r6.x))).x;

                            r5.x = (floatBitsToUint(vec4(ivec4(uvec4(r5.x))))).x;

                            r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) * uintBitsToFloat(uvec4(r5.x))))).y;

                            r4.y = ((uvec4(r4.y) & uvec4(r7.z))).y;

                            r4.y = (selectBits(uvec4(r4.y), uvec4(r6.y), notEqual(uvec4(r7.y), uvec4(0u)))).y;

                            r2.w = (selectBits(uvec4(r4.y), uvec4(r5.z), notEqual(uvec4(r7.x), uvec4(0u)))).w;

                        }

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                        if ((uvec4(r5.w)).x != 0u) {

                            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.z))))).x;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xwxx)).xy)))).z;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xwxx)))).xy;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0xbf967914u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r4.xyxx)))).xy;

                            r6.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.x))))).x;

                            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.y))))).y;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                            r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                            r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r3.z))))).z;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r3.zzzz)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r6.xyxx)))).xy;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).x;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r6.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                            r4.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.x))))).y;

                            r4.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                            r4.x = (((uvec4(0u) - uvec4(r4.y)) + uvec4(r4.x))).x;

                            r4.x = (floatBitsToUint(vec4(ivec4(uvec4(r4.x))))).x;

                            r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) * uintBitsToFloat(uvec4(r4.x))))).z;

                        } else {

                            r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).x;

                            r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r4.x))))).x;

                            r6.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zwzz))))))).xy;

                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r6.y)), uintBitsToFloat(uvec4(r6.x))))).w;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.yz = (floatBitsToUint(max(uintBitsToFloat(r6.xxyx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).y;

                            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r4.y))))).w;

                            r5.xzw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x00000000u, 0x40400000u, 0x40800000u))))).xzw;

                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.w))))).z;

                            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).z;

                            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

                            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r6.x))))).y;

                            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r6.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r6.z)))))))).z;

                            r6.yw = (floatBitsToUint((uintBitsToFloat(r7.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                            r6.yz = (selectBits(r6.xxzx, r6.yywy, notEqual(r4.zzzz, uvec4(0u)))).yz;

                            r4.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r6.y))))).y;

                            r4.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                            r6.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y))))) + uintBitsToFloat(uvec4(r6.y))))).x;

                            r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r6.xzxx)).xy, (uintBitsToFloat(r6.xzxx)).xy)))).y;

                            r4.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.y))))).y;

                            r4.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r6.z))))).z;

                            r4.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r6.z)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.z = (((uvec4(0u) - uvec4(r4.z)) + uvec4(r4.w))).z;

                            r4.z = (floatBitsToUint(vec4(ivec4(uvec4(r4.z))))).z;

                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.y)))))))).y;

                            r4.y = ((uvec4(r4.y) & uvec4(r5.w))).y;

                            r1.w = (selectBits(uvec4(r4.y), uvec4(r1.w), notEqual(uvec4(r5.z), uvec4(0u)))).w;

                            r3.z = (selectBits(uvec4(r1.w), uvec4(r4.x), notEqual(uvec4(r5.x), uvec4(0u)))).z;

                        }

                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).x;

                    } else {

                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41100000u))))).w;

                        if ((uvec4(r1.w)).x != 0u) {

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc126e979u))))).x;

                            r4.y = (uvec4(0x00000000u)).y;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(r2.yzyy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f99999au, 0x41933333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).w;

                            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4126e979u))))).x;

                            r4.y = (uvec4(0x00000000u)).y;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(r2.yzyy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f99999au, 0x41933333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f99999au, 0x41333333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                        } else {

                            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41200000u))))).w;

                            if ((uvec4(r1.w)).x != 0u) {

                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                r5.y = (uvec4(0x00000000u)).y;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x414ccccdu)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).w;

                                r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                r5.y = (uvec4(0x00000000u)).y;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x414ccccdu, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                            } else {

                                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41300000u))))).w;

                                if ((uvec4(r1.w)).x != 0u) {

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                    r4.y = (uvec4(0x00000000u)).y;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).w;

                                    r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                    r5.y = (uvec4(0x00000000u)).y;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyyz))))))).zw;

                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                    r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                    r6.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r6.xyxx)))).xy;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r6.xyxx))))))).xy;

                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx)))) + uintBitsToFloat(r6.xyxx)))).xy;

                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                } else {

                                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41400000u))))).w;

                                    if ((uvec4(r1.w)).x != 0u) {

                                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbf3504f7u))))).w;

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                        r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc151eb85u))))).x;

                                        r5.y = (uvec4(0x00000000u)).y;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                        r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x4159999au)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                        r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4151eb85u))))).x;

                                        r5.y = (uvec4(0x00000000u)).y;

                                        r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x4159999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                        r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                        r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                        r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                        r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                        r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w)))))))).x;

                                        r4.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(uvec4(0xbf3504f7u, 0x3f3504f7u, 0x00000000u, 0x00000000u))).xy)))).y;

                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                    } else {

                                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41500000u))))).w;

                                        if ((uvec4(r1.w)).x != 0u) {

                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                            r4.y = (uvec4(0x00000000u)).y;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).w;

                                            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                            r5.y = (uvec4(0x00000000u)).y;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                            r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyyz))))))).zw;

                                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                            r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                            r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                        } else {

                                            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41600000u))))).w;

                                            if ((uvec4(r1.w)).x != 0u) {

                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                                r4.y = (uvec4(0x00000000u)).y;

                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).w;

                                                r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                                r5.y = (uvec4(0x00000000u)).y;

                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                            } else {

                                                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41700000u))))).w;

                                                if ((uvec4(r1.w)).x != 0u) {

                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                                    r4.y = (uvec4(0x00000000u)).y;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(r2.yzyy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).w;

                                                    r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                    r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                                } else {

                                                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41800000u))))).w;

                                                    if ((uvec4(r1.w)).x != 0u) {

                                                        r4.xyz = (floatBitsToUint((uintBitsToFloat(r2.zyzz) * uintBitsToFloat(uvec4(0x3ec80de5u, 0x3ec80de5u, 0x3f6ba637u, 0x00000000u))))).xyz;

                                                        r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.x)))))))).x;

                                                        r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) + uintBitsToFloat(uvec4(r4.y))))).y;

                                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc126e979u))))).x;

                                                        r4.y = (uvec4(0x00000000u)).y;

                                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                        r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).w;

                                                        r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbec80de5u))))).w;

                                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f6ba637u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.w)))))))).x;

                                                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0xbec80de5u)) + uintBitsToFloat(uvec4(r4.z))))).y;

                                                        r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4126e979u))))).x;

                                                        r5.y = (uvec4(0x00000000u)).y;

                                                        r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41c00000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                        r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                        r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                        r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                                    } else {

                                                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41880000u))))).w;

                                                        if ((uvec4(r1.w)).x != 0u) {

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).w;

                                                            r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                            r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                            r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                            r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                            r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                                        } else {

                                                            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41900000u))))).w;

                                                            if ((uvec4(r1.w)).x != 0u) {

                                                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xbf3504f7u))))).w;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc151eb85u))))).x;

                                                                r5.y = (uvec4(0x00000000u)).y;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r4.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x4159999au)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x4151eb85u))))).x;

                                                                r5.y = (uvec4(0x00000000u)).y;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(r4.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xyxx))))))).xy;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x4159999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                                r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).z;

                                                                r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r4.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).x;

                                                                r4.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.x))))).x;

                                                                r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.x))))).z;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w)))))))).x;

                                                                r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf3504f7u, 0x3f3504f7u))))).zw;

                                                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.w)) + uintBitsToFloat(uvec4(r4.z))))).y;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.w)))))))).x;

                                                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(uvec4(r4.w))))).y;

                                                                r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41866666u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                                r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                                r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                                r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                                            } else {

                                                                r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41980000u))))).w;

                                                                if ((uvec4(r1.w)).x != 0u) {

                                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                                                    r4.y = (uvec4(0x00000000u)).y;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                    r2.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).w;

                                                                    r2.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.w))))).w;

                                                                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.w))))).w;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyyz))))))).zw;

                                                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).w;

                                                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                                    r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3f75c28fu, 0x41733333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.xyxx))))))).xy;

                                                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                                                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                    r4.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(r4.xyxx)).xy)))).z;

                                                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r2.w))))).x;

                                                                } else {

                                                                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41a00000u))))).w;

                                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc1828f5cu))))).x;

                                                                    r4.y = (uvec4(0x00000000u)).y;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                    r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).w;

                                                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                    r3.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                    r3.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.z))))).z;

                                                                    r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.z))))).w;

                                                                    r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x41828f5cu))))).x;

                                                                    r5.y = (uvec4(0x00000000u)).y;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyz) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy))))))).zw;

                                                                    r4.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41866666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.zzzw))))))).zw;

                                                                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.w)), uintBitsToFloat(uvec4(r4.z))))).z;

                                                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                    r4.zw = (floatBitsToUint(max(uintBitsToFloat(r4.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                    r4.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.zwzz)).xy, (uintBitsToFloat(r4.zwzz)).xy)))).z;

                                                                    r4.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r4.z))))).z;

                                                                    r3.z = (floatBitsToUint((uintBitsToFloat(uvec4(r3.z)) + uintBitsToFloat(uvec4(r4.z))))).z;

                                                                    r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r3.z))))).w;

                                                                    r6.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r2.z))))).x;

                                                                    r6.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.y)))))))).y;

                                                                    r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx)))) + uintBitsToFloat(r6.xxyx)))).yz;

                                                                    r2.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3f75c28fu, 0x41733333u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yyzy))))))).yz;

                                                                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.y))))).z;

                                                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                    r2.yz = (floatBitsToUint(max(uintBitsToFloat(r2.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                                    r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).y;

                                                                    r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

                                                                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r3.z))))).y;

                                                                    r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.w))))).y;

                                                                    r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r5.xxxy)))) + uintBitsToFloat(r6.xxxy)))).zw;

                                                                    r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f75c28fu, 0x41733333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                                                    r3.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).z;

                                                                    r3.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r3.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                                                                    r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                    r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).z;

                                                                    r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                                                                    r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) + uintBitsToFloat(uvec4(r3.z))))).z;

                                                                    r2.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r2.y))))).y;

                                                                    r2.x = ((uvec4(r1.w) & uvec4(r2.y))).x;

                                                                }

                                                            }

                                                        }

                                                    }

                                                }

                                            }

                                        }

                                    }

                                }

                            }

                        }

                    }

                }

            }

        }

    }

    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x3e000000u))))).w;

    r1.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(r1.x))))).x;

}

r1.x = (floatBitsToUint((uintBitsToFloat(uvec4(r1.x)) + uintBitsToFloat(uvec4(0xbcf5c28fu))))).x;

r1.x = (floatBitsToUint(clamp((uintBitsToFloat(uvec4(r1.x)) * uintBitsToFloat(uvec4(0xc2055556u))), 0.0, 1.0))).x;

r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.x)) * uintBitsToFloat(uvec4(0xc0000000u)) + uintBitsToFloat(uvec4(0x40400000u))))).w;

r1.x = (floatBitsToUint((uintBitsToFloat(uvec4(r1.x)) * uintBitsToFloat(uvec4(r1.x))))).x;

r1.x = (floatBitsToUint((uintBitsToFloat(uvec4(r1.x)) * uintBitsToFloat(uvec4(r1.w))))).x;

r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r1.x))))).w;

r0.xy = (floatBitsToUint((uintBitsToFloat(r0.wwww) * uintBitsToFloat(floatBitsToUint(cb0[133]).xxxx) + uintBitsToFloat(r0.xyxx)))).xy;

r1.z = (uvec4(0x3f800000u)).z;

r0.xy = (floatBitsToUint((uintBitsToFloat(r0.xyxx) * uintBitsToFloat(r1.yzyy) + uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

r0.xy = (floatBitsToUint((uintBitsToFloat(r0.xyxx) * uintBitsToFloat(floatBitsToUint(cb0[130]).zwzz)))).xy;

r1.xyzw = (floatBitsToUint(texture(t0, (uintBitsToFloat(r0.xyxx)).xy))).xyzw;

if ((uvec4(r0.z)).x != 0u) {

    r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))).x;

    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).y;

    if ((uvec4(r0.y)).x != 0u) {

        r3.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r3.y))))).x;

        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r3.xwxx)).xy)))).y;

        r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yyyy)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3fcf1bbdu, 0xbf967914u, 0x00000000u)) + uintBitsToFloat(r3.xxwx)))).yz;

        r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.yzyy)).xy)))).w;

        r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0xbfcf1bbdu, 0xbf967914u, 0x00000000u)) + uintBitsToFloat(r0.yyzy)))).yz;

        r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.y))))).x;

        r2.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x40000000u)) + uintBitsToFloat(uvec4(r0.z))))).y;

        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).y;

        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x400d0c80u))))).y;

        r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

        r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.x)), uintBitsToFloat(uvec4(r0.y))))).x;

        r0.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.xxxx)))) * uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r2.xyxx)))).xy;

        r0.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.xyxx)).xy, (uintBitsToFloat(r0.xyxx)).xy)))).x;

        r0.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.x))))).x;

        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).y;

        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y)))))))).y;

        r0.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.y))))).z;

        r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

        r0.y = (((uvec4(0u) - uvec4(r0.z)) + uvec4(r0.y))).y;

        r0.y = (floatBitsToUint(vec4(ivec4(uvec4(r0.y))))).y;

        r0.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(r0.x))))).x;

    } else {

        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.ywyy)).xy, (uintBitsToFloat(r3.ywyy)).xy)))).y;

        r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

        r0.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(0x40000000u)) + uintBitsToFloat(uvec4(r0.y))))).y;

        r0.zw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[135]).xxxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x40000000u, 0x40400000u))))).zw;

        r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x40000000u, 0x40000000u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.ywyy))))))).xy;

        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

        r2.yw = (floatBitsToUint(max(uintBitsToFloat(r2.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

        r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.ywyy)).xy, (uintBitsToFloat(r2.ywyy)).xy)))).y;

        r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.y))))).w;

        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0800000u))))).y;

        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3f93cd3eu)) + uintBitsToFloat(uvec4(r3.w))))).z;

        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r2.x))))).w;

        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.w))))).w;

        r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r2.x))))).y;

        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z)))))))).z;

        r3.xz = (floatBitsToUint((uintBitsToFloat(r4.yyzy) * uintBitsToFloat(uvec4(0x3f000000u, 0x00000000u, 0x3f000000u, 0x00000000u))))).xz;

        r4.yz = (selectBits(r2.xxzx, r3.xxzx, notEqual(r2.wwww, uvec4(0u)))).yz;

        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r4.y))))).x;

        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x))))) + uintBitsToFloat(uvec4(r4.y))))).x;

        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).x;

        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

        r2.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).y;

        r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

        r2.y = (((uvec4(0u) - uvec4(r2.y)) + uvec4(r2.z))).y;

        r2.y = (floatBitsToUint(vec4(ivec4(uvec4(r2.y))))).y;

        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x)))))))).x;

        r0.w = (selectBits(uvec4(r2.x), uvec4(r1.w), notEqual(uvec4(r0.w), uvec4(0u)))).w;

        r0.x = (selectBits(uvec4(r0.w), uvec4(r0.y), notEqual(uvec4(r0.z), uvec4(0u)))).x;

    }

} else {

    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40a00000u))))).y;

    if ((uvec4(r0.y)).x != 0u) {

        r2.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(uvec4(0x3f19999au, 0x3f19999au, 0xbf19999au, 0xbf19999au))))).xyzw;

        r4.yz = (floatBitsToUint((uintBitsToFloat(r2.wwyw) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(r3.yywy)))).yz;

        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).y;

        r0.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

        if ((uvec4(r0.z)).x != 0u) {

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

            r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3fcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).zw;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbfcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r0.zzzw)))).zw;

            r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.z))))).x;

            r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r0.w))))).y;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.z))))).z;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e907443u, 0xbf1c9689u)) + uintBitsToFloat(r5.xxxy)))).zw;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

            r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.z))))).z;

        } else {

            r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).w;

            r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w)) + uintBitsToFloat(uvec4(r0.w))))).w;

            r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[137]).wwww) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r3.xz = (floatBitsToUint(max(uintBitsToFloat(r5.xxyx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xz;

            r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xzxx)).xy, (uintBitsToFloat(r3.xzxx)).xy)))).x;

            r3.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.x))))).x;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r3.x))))).w;

            r4.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

            r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.y))))).y;

            r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

            r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

            r5.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r0.yyyy, uvec4(0u)))).yz;

            r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r5.y))))).y;

            r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) + uintBitsToFloat(uvec4(r5.y))))).x;

            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).y;

            r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

            r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).x;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.x = (((uvec4(0u) - uvec4(r3.x)) + uvec4(r3.z))).x;

            r3.x = (floatBitsToUint(vec4(ivec4(uvec4(r3.x))))).x;

            r0.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) * uintBitsToFloat(uvec4(r3.x))))).y;

            r0.y = ((uvec4(r0.y) & uvec4(r4.w))).y;

            r0.y = (selectBits(uvec4(r0.y), uvec4(r1.w), notEqual(uvec4(r4.y), uvec4(0u)))).y;

            r0.z = (selectBits(uvec4(r0.y), uvec4(r0.w), notEqual(uvec4(r4.x), uvec4(0u)))).z;

        }

        r4.yz = (floatBitsToUint((uintBitsToFloat(r2.xxxx) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(r3.yywy)))).yz;

        r5.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyzx)))).xyz;

        r6.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xyzx), uintBitsToFloat(uvec4(0x3f800000u, 0x3f800000u, 0x3f800000u, 0x00000000u))))).xyz;

        if ((uvec4(r6.x)).x != 0u) {

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).y;

            r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r0.yw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yyyy)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3fcf1bbdu, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).yw;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.ywyy)).xy)))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.yw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0xbfcf1bbdu, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r0.yyyw)))).yw;

            r7.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.y))))).x;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r0.w))))).y;

            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).y;

            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x400d0c80u))))).y;

            r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

            r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.x)), uintBitsToFloat(uvec4(r0.y))))).y;

            r0.yw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yyyy)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3e907443u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r7.xxxy)))).yw;

            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.ywyy)).xy, (uintBitsToFloat(r0.ywyy)).xy)))).y;

            r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r7.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

            r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.y))))).y;

        } else {

            r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).w;

            r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x)) + uintBitsToFloat(uvec4(r0.w))))).w;

            r7.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r7.y)), uintBitsToFloat(uvec4(r7.x))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r3.xz = (floatBitsToUint(max(uintBitsToFloat(r7.xxyx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xz;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xzxx)).xy, (uintBitsToFloat(r3.xzxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

            r4.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

            r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r7.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).x;

            r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r3.x))))).x;

            r8.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r7.x))))).y;

            r8.z = (floatBitsToUint((uintBitsToFloat(uvec4(r7.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r7.z)))))))).z;

            r5.xw = (floatBitsToUint((uintBitsToFloat(r8.yyyz) * uintBitsToFloat(uvec4(0x3f000000u, 0x00000000u, 0x00000000u, 0x3f000000u))))).xw;

            r7.yz = (selectBits(r7.xxzx, r5.xxwx, notEqual(r3.xxxx, uvec4(0u)))).yz;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(r7.y))))).x;

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r7.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x))))) + uintBitsToFloat(uvec4(r7.y))))).x;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r7.xzxx)).xy, (uintBitsToFloat(r7.xzxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r7.z))))).x;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r7.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.x = (((uvec4(0u) - uvec4(r3.x)) + uvec4(r3.z))).x;

            r3.x = (floatBitsToUint(vec4(ivec4(uvec4(r3.x))))).x;

            r2.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x))))) * uintBitsToFloat(uvec4(r3.x))))).x;

            r2.x = ((uvec4(r2.x) & uvec4(r4.w))).x;

            r1.w = (selectBits(uvec4(r2.x), uvec4(r1.w), notEqual(uvec4(r4.y), uvec4(0u)))).w;

            r0.y = (selectBits(uvec4(r1.w), uvec4(r0.w), notEqual(uvec4(r4.x), uvec4(0u)))).y;

        }

        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.z))))).y;

        r2.yz = (floatBitsToUint((uintBitsToFloat(r2.yyzy) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(r3.yywy)))).yz;

        if ((uvec4(r6.y)).x != 0u) {

            r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

            r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3fcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).zw;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbfcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r0.zzzw)))).zw;

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.z))))).x;

            r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r0.w))))).y;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r0.z))))).z;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e907443u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).zw;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

            r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.z))))).z;

        } else {

            r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

            r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y)) + uintBitsToFloat(uvec4(r0.w))))).w;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

            r6.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

            r2.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.y))))).y;

            r7.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

            r7.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

            r3.xz = (floatBitsToUint((uintBitsToFloat(r7.yyzy) * uintBitsToFloat(uvec4(0x3f000000u, 0x00000000u, 0x3f000000u, 0x00000000u))))).xz;

            r4.yz = (selectBits(r4.xxzx, r3.xxzx, notEqual(r2.yyyy, uvec4(0u)))).yz;

            r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(r4.y))))).x;

            r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x))))) + uintBitsToFloat(uvec4(r4.y))))).x;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r2.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).y;

            r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r2.y = (((uvec4(0u) - uvec4(r2.y)) + uvec4(r2.z))).y;

            r2.y = (floatBitsToUint(vec4(ivec4(uvec4(r2.y))))).y;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x)))))))).x;

            r2.x = ((uvec4(r2.x) & uvec4(r6.w))).x;

            r1.w = (selectBits(uvec4(r2.x), uvec4(r1.w), notEqual(uvec4(r6.y), uvec4(0u)))).w;

            r0.z = (selectBits(uvec4(r1.w), uvec4(r0.w), notEqual(uvec4(r6.x), uvec4(0u)))).z;

        }

        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

        r2.yz = (floatBitsToUint((uintBitsToFloat(r2.wwww) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(r3.yywy)))).yz;

        if ((uvec4(r6.z)).x != 0u) {

            r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

            r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3fcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).zw;

            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).w;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbfcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r0.zzzw)))).zw;

            r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.z))))).x;

            r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r0.w))))).y;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

            r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(r0.z))))).z;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e907443u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).zw;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

            r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

            r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.z))))).z;

        } else {

            r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

            r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

            r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).z)) + uintBitsToFloat(uvec4(r0.w))))).w;

            r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(floatBitsToUint(cb0[138]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

            r2.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).zzzz), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

            r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

            r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

            r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).z;

            r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.z))))).z;

            r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

            r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

            r4.yw = (floatBitsToUint((uintBitsToFloat(r5.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

            r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r2.zzzz, uvec4(0u)))).yz;

            r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r4.y))))).z;

            r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) + uintBitsToFloat(uvec4(r4.y))))).x;

            r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

            r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

            r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).x;

            r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

            r3.x = (((uvec4(0u) - uvec4(r3.x)) + uvec4(r3.z))).x;

            r3.x = (floatBitsToUint(vec4(ivec4(uvec4(r3.x))))).x;

            r2.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) * uintBitsToFloat(uvec4(r3.x))))).z;

            r2.z = ((uvec4(r2.z) & uvec4(r2.w))).z;

            r1.w = (selectBits(uvec4(r2.z), uvec4(r1.w), notEqual(uvec4(r2.y), uvec4(0u)))).w;

            r0.z = (selectBits(uvec4(r1.w), uvec4(r0.w), notEqual(uvec4(r2.x), uvec4(0u)))).z;

        }

        r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

    } else {

        r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40c00000u))))).y;

        if ((uvec4(r0.y)).x != 0u) {

            r0.yzw = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x3ec80de5u, 0x3f6ba637u, 0xbec80de5u))))).yzw;

            r2.xy = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x3f6ba637u, 0x3f6ba637u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.ywyy))))))).xy;

            r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3ec80de5u, 0xbec80de5u)) + uintBitsToFloat(r0.zzzz)))).zw;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfa6e979u))))).x;

            r4.y = (uvec4(0x00000000u)).y;

            r0.yz = (floatBitsToUint((uintBitsToFloat(r2.xxzx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx))))))).yz;

            r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40400000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

            r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

            r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

            r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fa6e979u))))).x;

            r4.y = (uvec4(0x00000000u)).y;

            r0.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40400000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

            r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3fb33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xxxy))))))).zw;

            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

            r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

            r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

        } else {

            r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x40e00000u))))).y;

            if ((uvec4(r0.y)).x != 0u) {

                r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).y;

                r2.yz = (floatBitsToUint((uintBitsToFloat(r0.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0xbf34fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                r0.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

                if ((uvec4(r0.z)).x != 0u) {

                    r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                    r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

                    r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3fcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).zw;

                    r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).w;

                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbfcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r0.zzzw)))).zw;

                    r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.z))))).x;

                    r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r0.w))))).y;

                    r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                    r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                    r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.z))))).z;

                    r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e907443u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).zw;

                    r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                    r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                    r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                    r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

                    r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

                    r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

                    r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.z))))).z;

                } else {

                    r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

                    r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

                    r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r0.w))))).w;

                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[137]).wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r2.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                    r2.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                    r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

                    r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

                    r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.y))))).y;

                    r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                    r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                    r4.yw = (floatBitsToUint((uintBitsToFloat(r5.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                    r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r0.yyyy, uvec4(0u)))).yz;

                    r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r4.y))))).y;

                    r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) + uintBitsToFloat(uvec4(r4.y))))).x;

                    r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).y;

                    r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                    r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

                    r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r2.z = (((uvec4(0u) - uvec4(r2.z)) + uvec4(r3.x))).z;

                    r2.z = (floatBitsToUint(vec4(ivec4(uvec4(r2.z))))).z;

                    r0.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) * uintBitsToFloat(uvec4(r2.z))))).y;

                    r0.y = ((uvec4(r0.y) & uvec4(r2.w))).y;

                    r0.y = (selectBits(uvec4(r0.y), uvec4(r1.w), notEqual(uvec4(r2.y), uvec4(0u)))).y;

                    r0.z = (selectBits(uvec4(r0.y), uvec4(r0.w), notEqual(uvec4(r2.x), uvec4(0u)))).z;

                }

                r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))).y;

                r2.yz = (floatBitsToUint((uintBitsToFloat(r0.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x3f34fdf4u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).x)), uintBitsToFloat(uvec4(0x3f800000u))))).w;

                if ((uvec4(r0.w)).x != 0u) {

                    r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                    r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).w;

                    r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.wwww)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).xw;

                    r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xwxx)).xy)))).w;

                    r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.wwww)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0x00000000u, 0xbf967914u)) + uintBitsToFloat(r2.xxxw)))).xw;

                    r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.x))))).x;

                    r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r2.w))))).y;

                    r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).w;

                    r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(0x400d0c80u))))).w;

                    r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.w))))).w;

                    r2.xw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.wwww)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0x00000000u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).xw;

                    r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xwxx)).xy, (uintBitsToFloat(r2.xwxx)).xy)))).w;

                    r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w)))))))).w;

                    r2.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).x;

                    r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                    r1.w = (((uvec4(0u) - uvec4(r2.x)) + uvec4(r1.w))).w;

                    r1.w = (floatBitsToUint(vec4(ivec4(uvec4(r1.w))))).w;

                    r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r1.w))))).w;

                } else {

                    r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

                    r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                    r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r1.w))))).w;

                    r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                    r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).x;

                    r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                    r2.yw = (floatBitsToUint(max(uintBitsToFloat(r4.xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yw;

                    r2.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.ywyy)).xy, (uintBitsToFloat(r2.ywyy)).xy)))).y;

                    r2.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.y))))).y;

                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) + uintBitsToFloat(uvec4(r2.x))))).x;

                    r5.xyz = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x40800000u, 0x00000000u))))).xyz;

                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).y;

                    r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

                    r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.y))))).y;

                    r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                    r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                    r2.zw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f000000u, 0x3f000000u))))).zw;

                    r4.yz = (selectBits(r4.xxzx, r2.zzwz, notEqual(r0.yyyy, uvec4(0u)))).yz;

                    r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r4.y))))).y;

                    r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                    r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) + uintBitsToFloat(uvec4(r4.y))))).x;

                    r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).y;

                    r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                    r2.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).y;

                    r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                    r2.y = (((uvec4(0u) - uvec4(r2.y)) + uvec4(r2.z))).y;

                    r2.y = (floatBitsToUint(vec4(ivec4(uvec4(r2.y))))).y;

                    r0.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) * uintBitsToFloat(uvec4(r2.y))))).y;

                    r0.y = ((uvec4(r0.y) & uvec4(r5.z))).y;

                    r0.y = (selectBits(uvec4(r0.y), uvec4(r2.x), notEqual(uvec4(r5.y), uvec4(0u)))).y;

                    r0.w = (selectBits(uvec4(r0.y), uvec4(r1.w), notEqual(uvec4(r5.x), uvec4(0u)))).w;

                }

                r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).x;

            } else {

                r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41000000u))))).y;

                if ((uvec4(r0.y)).x != 0u) {

                    r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))).y;

                    r2.yz = (floatBitsToUint((uintBitsToFloat(r0.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3f5930beu, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                    r0.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[136]).w)), uintBitsToFloat(uvec4(0x3f800000u))))).z;

                    if ((uvec4(r0.z)).x != 0u) {

                        r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r2.y))))).x;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r2.xzxx)).xy)))).z;

                        r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3fcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r2.xxxz)))).zw;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).w;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbfcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r0.zzzw)))).zw;

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.z))))).x;

                        r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r0.w))))).y;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                        r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.z))))).z;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e907443u, 0xbf1c9689u)) + uintBitsToFloat(r4.xxxy)))).zw;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                        r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                        r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r4.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

                        r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

                        r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.z))))).z;

                    } else {

                        r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.yzyy)).xy, (uintBitsToFloat(r2.yzyy)).xy)))).w;

                        r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

                        r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[137]).w))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r0.w))))).w;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[137]).wwww)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.yzyy))))))).xy;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r4.y)), uintBitsToFloat(uvec4(r4.x))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r4.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                        r2.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[136]).wwww), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                        r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

                        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r2.z))))).z;

                        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r4.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                        r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.y))))).y;

                        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r4.x))))).y;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r4.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r4.z)))))))).z;

                        r4.yw = (floatBitsToUint((uintBitsToFloat(r5.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                        r4.yz = (selectBits(r4.xxzx, r4.yywy, notEqual(r0.yyyy, uvec4(0u)))).yz;

                        r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r4.y))))).y;

                        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) + uintBitsToFloat(uvec4(r4.y))))).x;

                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).y;

                        r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                        r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).z;

                        r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r2.z = (((uvec4(0u) - uvec4(r2.z)) + uvec4(r3.x))).z;

                        r2.z = (floatBitsToUint(vec4(ivec4(uvec4(r2.z))))).z;

                        r0.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y))))) * uintBitsToFloat(uvec4(r2.z))))).y;

                        r0.y = ((uvec4(r0.y) & uvec4(r2.w))).y;

                        r0.y = (selectBits(uvec4(r0.y), uvec4(r1.w), notEqual(uvec4(r2.y), uvec4(0u)))).y;

                        r0.z = (selectBits(uvec4(r0.y), uvec4(r0.w), notEqual(uvec4(r2.x), uvec4(0u)))).z;

                    }

                    r2.xyz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) * uintBitsToFloat(floatBitsToUint(cb0[138]).xyyx)))).xyz;

                    r4.yz = (floatBitsToUint((uintBitsToFloat(r2.xxxx) * uintBitsToFloat(uvec4(0x00000000u, 0xbf19999au, 0xbf19999au, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                    r0.yw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxy), uintBitsToFloat(uvec4(0x00000000u, 0x3f800000u, 0x00000000u, 0x3f800000u))))).yw;

                    if ((uvec4(r0.y)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).y;

                        r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r3.xz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yyyy)))) * uintBitsToFloat(uvec4(0x3fcf1bbdu, 0x00000000u, 0xbf967914u, 0x00000000u)) + uintBitsToFloat(r4.xxzx)))).xz;

                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r3.xzxx)).xy)))).y;

                        r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r3.xz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yyyy)))) * uintBitsToFloat(uvec4(0xbfcf1bbdu, 0x00000000u, 0xbf967914u, 0x00000000u)) + uintBitsToFloat(r3.xxzx)))).xz;

                        r5.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r3.x))))).x;

                        r5.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r3.z))))).y;

                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).y;

                        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(0x400d0c80u))))).y;

                        r0.y = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(0x00000000u))))).y;

                        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(r0.y))))).y;

                        r3.xz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yyyy)))) * uintBitsToFloat(uvec4(0x3e907443u, 0x00000000u, 0xbf1c9689u, 0x00000000u)) + uintBitsToFloat(r5.xxyx)))).xz;

                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xzxx)).xy, (uintBitsToFloat(r3.xzxx)).xy)))).y;

                        r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r5.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r1.w)))))))).w;

                        r2.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r1.w))))).w;

                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r1.w = (((uvec4(0u) - uvec4(r2.w)) + uvec4(r1.w))).w;

                        r1.w = (floatBitsToUint(vec4(ivec4(uvec4(r1.w))))).w;

                        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) * uintBitsToFloat(uvec4(r1.w))))).y;

                    } else {

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).w;

                        r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                        r1.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).x))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r1.w))))).w;

                        r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[138]).xxxx)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                        r2.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).w;

                        r2.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r3.xz = (floatBitsToUint(max(uintBitsToFloat(r5.xxyx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xz;

                        r3.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r3.xzxx)).xy, (uintBitsToFloat(r3.xzxx)).xy)))).x;

                        r3.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r3.x))))).x;

                        r2.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.w)) + uintBitsToFloat(uvec4(r3.x))))).w;

                        r4.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).xxxx), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                        r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).x;

                        r2.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.x))))).x;

                        r6.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                        r6.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                        r5.yw = (floatBitsToUint((uintBitsToFloat(r6.yyyz) * uintBitsToFloat(uvec4(0x00000000u, 0x3f000000u, 0x00000000u, 0x3f000000u))))).yw;

                        r5.yz = (selectBits(r5.xxzx, r5.yywy, notEqual(r2.xxxx, uvec4(0u)))).yz;

                        r2.x = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r5.y))))).x;

                        r2.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.x)), uintBitsToFloat(uvec4(0x00000000u))))).x;

                        r5.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x))))) + uintBitsToFloat(uvec4(r5.y))))).x;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r5.xzxx)).xy, (uintBitsToFloat(r5.xzxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r5.z))))).x;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r5.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.x = (((uvec4(0u) - uvec4(r3.x)) + uvec4(r3.z))).x;

                        r3.x = (floatBitsToUint(vec4(ivec4(uvec4(r3.x))))).x;

                        r2.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.x))))) * uintBitsToFloat(uvec4(r3.x))))).x;

                        r2.x = ((uvec4(r2.x) & uvec4(r4.w))).x;

                        r2.x = (selectBits(uvec4(r2.x), uvec4(r2.w), notEqual(uvec4(r4.y), uvec4(0u)))).x;

                        r0.y = (selectBits(uvec4(r2.x), uvec4(r1.w), notEqual(uvec4(r4.x), uvec4(0u)))).y;

                    }

                    r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.z))))).y;

                    r4.yz = (floatBitsToUint((uintBitsToFloat(r2.yyzy) * uintBitsToFloat(uvec4(0x00000000u, 0x3f19999au, 0xbf19999au, 0x00000000u)) + uintBitsToFloat(r3.yywy)))).yz;

                    if ((uvec4(r0.w)).x != 0u) {

                        r4.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r4.y))))).x;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0x3f4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

                        r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3fcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r4.xxxz)))).zw;

                        r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(uvec4(0xbf4f1bbdu, 0xbf167914u, 0x00000000u, 0x00000000u))).xy, (uintBitsToFloat(r0.zwzz)).xy)))).w;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.wwww)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbfcf1bbdu, 0xbf967914u)) + uintBitsToFloat(r0.zzzw)))).zw;

                        r2.x = (floatBitsToUint(abs(uintBitsToFloat(uvec4(r0.z))))).x;

                        r2.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r0.w))))).y;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(uvec4(0x3e907443u, 0xbf1c9689u, 0x00000000u, 0x00000000u))).xy)))).z;

                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) * uintBitsToFloat(uvec4(0x400d0c80u))))).z;

                        r0.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(r0.z))))).z;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e907443u, 0xbf1c9689u)) + uintBitsToFloat(r2.xxxy)))).zw;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                        r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.x)) * uintBitsToFloat(uvec4(0xbf1c9689u))))).w;

                        r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r2.y)) * uintBitsToFloat(uvec4(0x3e907443u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.w)))))))).w;

                        r1.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.w))))).w;

                        r0.w = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.w = (((uvec4(0u) - uvec4(r1.w)) + uvec4(r0.w))).w;

                        r0.w = (floatBitsToUint(vec4(ivec4(uvec4(r0.w))))).w;

                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) * uintBitsToFloat(uvec4(r0.z))))).z;

                    } else {

                        r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.yzyy)).xy, (uintBitsToFloat(r4.yzyy)).xy)))).w;

                        r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

                        r0.w = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(floatBitsToUint(cb0[138]).y))))) * uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) + uintBitsToFloat(uvec4(r0.w))))).w;

                        r5.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[138]).yyyy)))) * uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r4.yzyy))))))).xy;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r5.y)), uintBitsToFloat(uvec4(r5.x))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r2.xy = (floatBitsToUint(max(uintBitsToFloat(r5.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                        r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                        r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                        r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                        r2.xyw = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(floatBitsToUint(cb0[137]).yyyy), uintBitsToFloat(uvec4(0x40000000u, 0x40400000u, 0x00000000u, 0x40800000u))))).xyw;

                        r3.x = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0xc0000000u))))).x;

                        r5.z = (floatBitsToUint((uintBitsToFloat(uvec4(r2.z)) * uintBitsToFloat(uvec4(0x3f13cd36u)) + uintBitsToFloat(uvec4(r4.z))))).z;

                        r2.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.z)) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).z;

                        r2.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r2.z))))).z;

                        r4.y = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z))))) * uintBitsToFloat(uvec4(0x3fddb3d9u)) + uintBitsToFloat(uvec4(r5.x))))).y;

                        r4.z = (floatBitsToUint((uintBitsToFloat(uvec4(r5.x)) * uintBitsToFloat(uvec4(0xbfddb3d9u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r5.z)))))))).z;

                        r4.xy = (floatBitsToUint((uintBitsToFloat(r4.yzyy) * uintBitsToFloat(uvec4(0x3f000000u, 0x3f000000u, 0x00000000u, 0x00000000u))))).xy;

                        r4.yz = (selectBits(r5.xxzx, r4.xxyx, notEqual(r2.zzzz, uvec4(0u)))).yz;

                        r2.z = (floatBitsToUint(max(uintBitsToFloat(uvec4(r3.x)), uintBitsToFloat(uvec4(r4.y))))).z;

                        r2.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r2.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r4.x = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) + uintBitsToFloat(uvec4(r4.y))))).x;

                        r2.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r4.xzxx)).xy, (uintBitsToFloat(r4.xzxx)).xy)))).z;

                        r2.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.z))))).z;

                        r3.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r4.z))))).x;

                        r3.z = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(r4.z)), uintBitsToFloat(uvec4(0x00000000u))))).z;

                        r3.x = (((uvec4(0u) - uvec4(r3.x)) + uvec4(r3.z))).x;

                        r3.x = (floatBitsToUint(vec4(ivec4(uvec4(r3.x))))).x;

                        r2.z = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r2.z))))) * uintBitsToFloat(uvec4(r3.x))))).z;

                        r2.z = ((uvec4(r2.z) & uvec4(r2.w))).z;

                        r1.w = (selectBits(uvec4(r2.z), uvec4(r1.w), notEqual(uvec4(r2.y), uvec4(0u)))).w;

                        r0.z = (selectBits(uvec4(r1.w), uvec4(r0.w), notEqual(uvec4(r2.x), uvec4(0u)))).z;

                    }

                    r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                } else {

                    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41100000u))))).y;

                    if ((uvec4(r0.y)).x != 0u) {

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfa6e979u))))).x;

                        r2.y = (uvec4(0x00000000u)).y;

                        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) + uintBitsToFloat(r3.yywy)))).yz;

                        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3e19999au, 0x40133333u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                        r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                        r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                        r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fa6e979u))))).x;

                        r2.y = (uvec4(0x00000000u)).y;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e19999au, 0x40133333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3e19999au, 0x3fb33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xxxy))))))).zw;

                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                        r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                        r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                    } else {

                        r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41200000u))))).y;

                        if ((uvec4(r0.y)).x != 0u) {

                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                            r4.y = (uvec4(0x00000000u)).y;

                            r0.yz = (floatBitsToUint((uintBitsToFloat(r2.xxyx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx))))))).yz;

                            r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x3fcccccdu, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                            r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                            r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                            r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                            r4.y = (uvec4(0x00000000u)).y;

                            r0.zw = (floatBitsToUint((uintBitsToFloat(r2.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3fcccccdu)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                            r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                            r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                            r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                        } else {

                            r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41300000u))))).y;

                            if ((uvec4(r0.y)).x != 0u) {

                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                r2.y = (uvec4(0x00000000u)).y;

                                r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) + uintBitsToFloat(r3.yywy)))).yz;

                                r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                                r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                r4.y = (uvec4(0x00000000u)).y;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r5.xxxy)))).zw;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r5.xxxy))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy)))) + uintBitsToFloat(r5.xxxy)))).zw;

                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                            } else {

                                r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41400000u))))).y;

                                if ((uvec4(r0.y)).x != 0u) {

                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                    r0.yz = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0xbf3504f7u, 0x3f3504f7u, 0x00000000u))))).yz;

                                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfd1eb85u))))).x;

                                    r4.y = (uvec4(0x00000000u)).y;

                                    r2.zw = (floatBitsToUint((uintBitsToFloat(r2.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                    r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3fd9999au)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                    r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                    r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                    r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).w;

                                    r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                                    r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) + uintBitsToFloat(uvec4(r1.w))))).w;

                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fd1eb85u))))).x;

                                    r4.y = (uvec4(0x00000000u)).y;

                                    r2.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                    r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fd9999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                    r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                    r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                    r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                                    r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r1.w))))).w;

                                    r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x3f3504f7u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r0.y)))))))).x;

                                    r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0xbf3504f7u)) + uintBitsToFloat(uvec4(r0.z))))).y;

                                    r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xxyx))))))).yz;

                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                    r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                    r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                    r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                    r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r1.w))))).y;

                                    r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.w))))).x;

                                } else {

                                    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41500000u))))).y;

                                    if ((uvec4(r0.y)).x != 0u) {

                                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                        r2.y = (uvec4(0x00000000u)).y;

                                        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) + uintBitsToFloat(r3.yywy)))).yz;

                                        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                                        r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                        r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                        r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                        r4.y = (uvec4(0x00000000u)).y;

                                        r0.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                        r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                        r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                        r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r4.xxxy)))).zw;

                                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                        r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                        r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                    } else {

                                        r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41600000u))))).y;

                                        if ((uvec4(r0.y)).x != 0u) {

                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                            r2.y = (uvec4(0x00000000u)).y;

                                            r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) + uintBitsToFloat(r3.yywy)))).yz;

                                            r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                                            r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                            r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                            r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                            r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                            r4.y = (uvec4(0x00000000u)).y;

                                            r0.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                            r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                            r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r4.xxxy)))).zw;

                                            r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                            r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                            r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                            r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                            r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                        } else {

                                            r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41700000u))))).y;

                                            if ((uvec4(r0.y)).x != 0u) {

                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                                r2.y = (uvec4(0x00000000u)).y;

                                                r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) + uintBitsToFloat(r3.yywy)))).yz;

                                                r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                                                r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                                r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                                r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                                r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xxxy))))))).zw;

                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                                r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                            } else {

                                                r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41800000u))))).y;

                                                if ((uvec4(r0.y)).x != 0u) {

                                                    r0.yzw = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0x3ec80de5u, 0x3f6ba637u, 0xbec80de5u))))).yzw;

                                                    r2.xy = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x3f6ba637u, 0x3f6ba637u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.ywyy))))))).xy;

                                                    r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3ec80de5u, 0xbec80de5u)) + uintBitsToFloat(r0.zzzz)))).zw;

                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfa6e979u))))).x;

                                                    r4.y = (uvec4(0x00000000u)).y;

                                                    r0.yz = (floatBitsToUint((uintBitsToFloat(r2.xxzx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxyx))))))).yz;

                                                    r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40400000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                                                    r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                                    r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                    r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                    r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                                    r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                                    r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                                    r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fa6e979u))))).x;

                                                    r4.y = (uvec4(0x00000000u)).y;

                                                    r0.zw = (floatBitsToUint((uintBitsToFloat(r2.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                    r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40400000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                                    r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                                    r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                    r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                    r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                                    r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                                    r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                                    r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                                } else {

                                                    r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41880000u))))).y;

                                                    if ((uvec4(r0.y)).x != 0u) {

                                                        r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yywy))))))).yz;

                                                        r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                                        r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                        r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                        r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                                        r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                                        r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                                        r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                        r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                        r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xxxy))))))).zw;

                                                        r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                                        r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                        r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                        r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                                        r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                                        r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                                        r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                                    } else {

                                                        r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41900000u))))).y;

                                                        if ((uvec4(r0.y)).x != 0u) {

                                                            r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                            r0.yz = (floatBitsToUint((uintBitsToFloat(r3.wwww) * uintBitsToFloat(uvec4(0x00000000u, 0xbf3504f7u, 0x3f3504f7u, 0x00000000u))))).yz;

                                                            r2.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xbfd1eb85u))))).x;

                                                            r4.y = (uvec4(0x00000000u)).y;

                                                            r2.zw = (floatBitsToUint((uintBitsToFloat(r2.xxxy) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                            r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3fd9999au)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                                            r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                                            r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                            r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).w;

                                                            r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                                                            r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) + uintBitsToFloat(uvec4(r1.w))))).w;

                                                            r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x3fd1eb85u))))).x;

                                                            r4.y = (uvec4(0x00000000u)).y;

                                                            r2.xy = (floatBitsToUint((uintBitsToFloat(r2.xyxx) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx))))))).xy;

                                                            r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3fd9999au, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                            r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                            r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                            r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                            r2.x = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).x;

                                                            r2.x = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r2.x))))).x;

                                                            r1.w = (floatBitsToUint((uintBitsToFloat(uvec4(r1.w)) + uintBitsToFloat(uvec4(r2.x))))).w;

                                                            r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r1.w))))).w;

                                                            r2.xy = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x3f3504f7u, 0x3f3504f7u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r0.yzyy))))))).xy;

                                                            r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyy) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0xbf3504f7u, 0x3f3504f7u)) + uintBitsToFloat(r0.zzzz)))).zw;

                                                            r2.xyzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x40066666u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xzyw))))))).xyzw;

                                                            r0.yz = (floatBitsToUint(max(uintBitsToFloat(r2.yywy), uintBitsToFloat(r2.xxzx)))).yz;

                                                            r0.yz = (floatBitsToUint(min(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                            r2.xyzw = (floatBitsToUint(max(uintBitsToFloat(r2.xyzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xyzw;

                                                            r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).w;

                                                            r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                                                            r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r1.w))))).y;

                                                            r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.y)), uintBitsToFloat(uvec4(r0.w))))).y;

                                                            r0.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).w;

                                                            r0.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.w))))).w;

                                                            r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) + uintBitsToFloat(uvec4(r0.z))))).z;

                                                            r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                                        } else {

                                                            r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41980000u))))).y;

                                                            if ((uvec4(r0.y)).x != 0u) {

                                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                                                r2.y = (uvec4(0x00000000u)).y;

                                                                r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxyx)))) + uintBitsToFloat(r3.yywy)))).yz;

                                                                r0.yz = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x3df5c28fu, 0x40066666u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.yyzy))))))).yz;

                                                                r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).w;

                                                                r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r0.yz = (floatBitsToUint(max(uintBitsToFloat(r0.yyzy), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).yz;

                                                                r0.y = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.yzyy)).xy, (uintBitsToFloat(r0.yzyy)).xy)))).y;

                                                                r0.y = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.y))))).y;

                                                                r0.y = (floatBitsToUint((uintBitsToFloat(uvec4(r0.y)) + uintBitsToFloat(uvec4(r0.w))))).y;

                                                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r3.yyyw))))))).zw;

                                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                                                r0.y = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).y;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                                r4.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r4.xxxy)))).zw;

                                                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x3ff33333u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                                                r0.x = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.z)), uintBitsToFloat(uvec4(r0.y))))).x;

                                                            } else {

                                                                r0.y = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).x)), uintBitsToFloat(uvec4(0x41a00000u))))).y;

                                                                r2.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0xc0028f5cu))))).x;

                                                                r2.y = (uvec4(0x00000000u)).y;

                                                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xxxy)))) + uintBitsToFloat(r3.yyyw)))).zw;

                                                                r0.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r0.zzzw))))))).zw;

                                                                r1.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).w;

                                                                r1.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r1.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r0.zw = (floatBitsToUint(max(uintBitsToFloat(r0.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r0.z = (floatBitsToUint(vec4(dot((uintBitsToFloat(r0.zwzz)).xy, (uintBitsToFloat(r0.zwzz)).xy)))).z;

                                                                r0.z = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r0.z))))).z;

                                                                r0.z = (floatBitsToUint((uintBitsToFloat(uvec4(r0.z)) + uintBitsToFloat(uvec4(r1.w))))).z;

                                                                r4.x = (floatBitsToUint((uintBitsToFloat(uvec4(floatBitsToUint(cb0[135]).z)) * uintBitsToFloat(uvec4(0x40028f5cu))))).x;

                                                                r4.y = (uvec4(0x00000000u)).y;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(r3.yyyw) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xxxy))))))).zw;

                                                                r2.zw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x3df5c28fu, 0x40066666u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.zzzw))))))).zw;

                                                                r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.w)), uintBitsToFloat(uvec4(r2.z))))).w;

                                                                r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r2.zw = (floatBitsToUint(max(uintBitsToFloat(r2.zzzw), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).zw;

                                                                r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.zwzz)).xy, (uintBitsToFloat(r2.zwzz)).xy)))).w;

                                                                r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                                                                r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) + uintBitsToFloat(uvec4(r1.w))))).w;

                                                                r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).z;

                                                                r5.x = (floatBitsToUint((uintBitsToFloat(uvec4(r3.y)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(uvec4(r3.w))))).x;

                                                                r5.y = (floatBitsToUint((uintBitsToFloat(uvec4(r3.w)) * uintBitsToFloat(uvec4(0x80000000u)) + uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(uvec4(r3.y)))))))).y;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r2.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                                r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                                r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).w;

                                                                r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                                                                r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) + uintBitsToFloat(uvec4(r1.w))))).w;

                                                                r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).z;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r4.xyxx)))) + uintBitsToFloat(r5.xyxx)))).xy;

                                                                r2.xy = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(floatBitsToUint(cb0[135]).zzzz)))) * uintBitsToFloat(uvec4(0x3df5c28fu, 0x3ff33333u, 0x00000000u, 0x00000000u)) + uintBitsToFloat(floatBitsToUint(abs(uintBitsToFloat(r2.xyxx))))))).xy;

                                                                r0.w = (floatBitsToUint(max(uintBitsToFloat(uvec4(r2.y)), uintBitsToFloat(uvec4(r2.x))))).w;

                                                                r0.w = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(0x00000000u))))).w;

                                                                r2.xy = (floatBitsToUint(max(uintBitsToFloat(r2.xyxx), uintBitsToFloat(uvec4(0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u))))).xy;

                                                                r1.w = (floatBitsToUint(vec4(dot((uintBitsToFloat(r2.xyxx)).xy, (uintBitsToFloat(r2.xyxx)).xy)))).w;

                                                                r1.w = (floatBitsToUint(sqrt(uintBitsToFloat(uvec4(r1.w))))).w;

                                                                r0.w = (floatBitsToUint((uintBitsToFloat(uvec4(r0.w)) + uintBitsToFloat(uvec4(r1.w))))).w;

                                                                r0.z = (floatBitsToUint(min(uintBitsToFloat(uvec4(r0.w)), uintBitsToFloat(uvec4(r0.z))))).z;

                                                                r0.x = ((uvec4(r0.z) & uvec4(r0.y))).x;

                                                            }

                                                        }

                                                    }

                                                }

                                            }

                                        }

                                    }

                                }

                            }

                        }

                    }

                }

            }

        }

    }

}

r0.x = (selectBits(uvec4(0u), uvec4(0xffffffffu), lessThan(uintBitsToFloat(uvec4(0x00000000u)), uintBitsToFloat(uvec4(r0.x))))).x;

r0.yzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint((-uintBitsToFloat(r1.xxyz)))) + uintBitsToFloat(floatBitsToUint(cb0[131]).xxyz)))).yzw;

r0.yzw = (floatBitsToUint((uintBitsToFloat(floatBitsToUint(cb0[131]).wwww) * uintBitsToFloat(r0.yyzw) + uintBitsToFloat(r1.xxyz)))).yzw;

o0.xyz = (selectBits(r0.yzwy, r1.xyzx, notEqual(r0.xxxx, uvec4(0u)))).xyz;

o0.w = (uvec4(0x3f800000u)).w;

fragColor = uintBitsToFloat(o0);
if (uHitTest == 1) { fragColor = vec4(vec3(r0.x == 0u ? 1.0 : 0.0), 1.0); }
return;
}
