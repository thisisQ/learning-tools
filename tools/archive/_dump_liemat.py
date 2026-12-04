"""临时脚本：导出 LieDetectorMat 的全部属性 + 相关 shader + 石头贴图"""
import sys, json, os
import UnityPy

P = r"D:/冒险岛online/mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w/prefab_92f0a4d0c9ccb93c6b19fd0343b50120.bundle"
env = UnityPy.load(P)

TEX_PID = 4531412716391052671

mat = None
for obj in env.objects:
    if obj.type.name == "Material" and obj.path_id == TEX_PID:
        mat = obj.read()
        break
if mat is None:
    raise SystemExit("没找到 LieDetectorMat")

print("=== Material: %s ===" % mat.m_Name)
print("shader ptr:", mat.m_Shader)
save = mat.m_SavedProperties
print("\n--- m_Floats ---")
try:
    for k, v in (save.m_Floats or []):
        print("  %-28s %.6f" % (k, v))
except Exception as e:
    print("  floats 读法不同:", e, type(save.m_Floats))
print("\n--- m_Colors ---")
try:
    for k, c in (save.m_Colors or []):
        print("  %-28s r=%.4f g=%.4f b=%.4f a=%.4f" % (k, c.r, c.g, c.b, c.a))
except Exception as e:
    print("  colors 读法不同:", e)
print("\n--- m_TexEnvs ---")
tex_pids = []
try:
    for k, t in (save.m_TexEnvs or []):
        tp = None
        try:
            tp = t.m_Texture.m_PathID
        except Exception:
            pass
        o = t.m_Texture.m_Offset
        s = t.m_Texture.m_Scale
        print("  %-28s tex_pid=%s offset=(%.3f,%.3f) scale=(%.3f,%.3f)" % (k, tp, o.x, o.y, s.x, s.y))
        tex_pids.append(tp)
except Exception as e:
    print("  texenvs 读法不同:", e)

# 找 shader
print("\n=== Shaders ===")
for obj in env.objects:
    if obj.type.name == "Shader":
        d = obj.read()
        nm = getattr(d, "m_Name", "?")
        print("  %-40s pid=%s" % (nm, obj.path_id))

# 石头贴图候选名
print("\n=== 名字里带 stone/rock/arena/lie 的贴图 ===")
hits = []
for obj in env.objects:
    if obj.type.name == "Texture2D":
        d = obj.read()
        nm = str(getattr(d, "m_Name", ""))
        low = nm.lower()
        if any(k in low for k in ("stone", "rock", "arena", "lie", "detect", "bg", "floor")):
            hits.append((nm, getattr(d, "m_Width", 0), getattr(d, "m_Height", 0), obj.path_id))
for nm, w, h, pid in hits[:60]:
    print("  %-46s %dx%d pid=%s" % (nm[:46], w, h, pid))
print("  共 %d 张" % len(hits))
