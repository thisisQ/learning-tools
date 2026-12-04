"""临时脚本 v2：解剖 LieDetectorMat 的 texenv / shader 属性表"""
import UnityPy

P = r"D:/冒险岛online/mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w/prefab_92f0a4d0c9ccb93c6b19fd0343b50120.bundle"
MAT_PID = 4531412716391052671
SHADER_PID = -5258447350592386080

env = UnityPy.load(P)
objs = {o.path_id: o for o in env.objects}

mat = objs[MAT_PID].read()
sp = mat.m_SavedProperties
print("=== SavedProperties 结构 ===")
print("  type:", type(sp).__name__, "| attrs:", [a for a in dir(sp) if a.startswith("m_")])
te = sp.m_TexEnvs
print("  m_TexEnvs:", type(te).__name__, "len", len(te))
if te:
    e0 = te[0]
    print("  item0:", type(e0).__name__, "| attrs:", [a for a in dir(e0) if not a.startswith("__")][:14])
    print("  item0 repr:", repr(e0)[:300])

print("\n=== 逐条 texenv ===")
for item in te:
    try:
        k = item[0] if isinstance(item, (list, tuple)) else getattr(item, "first", "?")
        v = item[1] if isinstance(item, (list, tuple)) else getattr(item, "second", None)
        tp = getattr(v, "m_Texture", None)
        pid = getattr(tp, "m_PathID", None)
        scale = getattr(v, "m_Scale", None)
        off = getattr(v, "m_Offset", None)
        nm = None
        if pid and pid in objs:
            try:
                nm = objs[pid].read().m_Name
            except Exception:
                nm = "<read fail>"
        print("  %-24s pid=%-22s %-30s scale=%s offset=%s" % (k, pid, str(nm)[:30], scale, off))
    except Exception as ex:
        print("  解析失败:", ex, repr(item)[:200])

print("\n=== Shader %d ===" % SHADER_PID)
sh = objs[SHADER_PID].read()
print("  name:", repr(getattr(sh, "m_Name", "?")))
pf = getattr(sh, "m_ParsedForm", None)
if pf:
    print("  --- PropInfo ---")
    for p in (pf.m_PropInfo.m_Props or []):
        try:
            print("    %-24s type=%-10s desc=%-30s def=%s" % (
                p.m_Name, getattr(p.m_PropType, "m_Type", p.m_PropType), p.m_Description,
                [round(x, 4) for x in (p.m_DefValue or [])]))
        except Exception as ex:
            print("    ", ex)
    print("  --- SubShaders ---")
    for s in (pf.m_SubShaders or []):
        print("    %s  passes=%d" % (getattr(s, "m_Name", ""), len(s.m_Passes or [])))
