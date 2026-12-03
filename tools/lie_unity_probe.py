"""从真机客户端 AssetBundle 里读测谎石盘的材质与底图（只读，不写游戏目录）。

用途：给 `tools/lie_render.py` 的 replica 提供"原版是谁"的硬证据——
材质名、_MainTex 贴图名与尺寸、_Resolution，以及直接落盘的底图 PNG。

依赖：UnityPy（本机 pip 解析不了索引，轮子手工装在 logs/_pipdl/）。

用法：
    python tools/lie_unity_probe.py                 # 打印材质与贴图信息 + 落盘底图
    python tools/lie_unity_probe.py --list tex      # 只列 Texture2D 名字
    python tools/lie_unity_probe.py --list mat      # 只列 Material
"""
import argparse
import os
import sys

BUNDLE = (r"D:/冒险岛online/mxdclassic/Maplestory_Classic_Data/"
          r"StreamingAssets/aa/w/prefab_92f0a4d0c9ccb93c6b19fd0343b50120.bundle")

# 实测定位出来的对象（写死 pid，避免每次遍历 5 万个对象）
MAT_PID = 4531412716391052671        # LieDetectorMat
TEX_PID = -1395494392159242129       # Lie_detector_bg_tile_0

OUT_PNG = os.path.join(os.path.dirname(__file__), "..", "data", "lie_webgl",
                       "Lie_detector_bg_tile_0.png")


def load(path):
    import UnityPy
    env = UnityPy.load(path)
    return env, {o.path_id: o for o in env.objects}


def dump_material(objs):
    m = objs[MAT_PID].read()
    print("Material: %s" % m.m_Name)
    print("  shader  : %s" % m.m_Shader.m_PathID)
    sp = m.m_SavedProperties
    print("  --- floats ---")
    for k, v in (sp.m_Floats or []):
        print("    %-26s %.6f" % (k, v))
    print("  --- colors ---")
    for k, c in (sp.m_Colors or []):
        print("    %-26s (%.4f, %.4f, %.4f, %.4f)" % (k, c.r, c.g, c.b, c.a))
    print("  --- textures ---")
    for k, t in (sp.m_TexEnvs or []):
        pid = t.m_Texture.m_PathID
        nm = "?"
        if pid and pid in objs:
            try:
                nm = objs[pid].read().m_Name
            except Exception:
                nm = "<read fail>"
        s, o = t.m_Scale, t.m_Offset
        print("    %-26s %-28s pid=%-20s scale=(%.2f,%.2f) offset=(%.2f,%.2f)"
              % (k, nm, pid, s.x, s.y, o.x, o.y))
    return m


def dump_texture(env, objs, pid, save=True):
    """StreamData 贴图需要自己按 offset 从 .resS 里切，obj.image 会走 fmod 而失败。"""
    import numpy as np
    o = objs[pid]
    d = o.read()
    w, h = d.m_Width, d.m_Height
    fmt = d.m_TextureFormat
    print("Texture : %s  %dx%d  format=%s  mip=%d  imageSize=%d"
          % (d.m_Name, w, h, fmt, d.m_MipCount, d.m_CompleteImageSize))
    raw = d.image_data
    if not raw:
        sd = d.m_StreamData
        print("  数据在 .resS: offset=%d path=%s" % (sd.offset, sd.path))
        key = [k for k in env.file.files if k.endswith(".resS")]
        if not key:
            print("  bundle 里没有 .resS，放弃")
            return None
        rd = env.file.files[key[0]]
        rd.Position = sd.offset
        raw = rd.read_bytes(d.m_CompleteImageSize)
    if fmt != 3:                      # 3 = RGB24；其它格式这里不解
        print("  只处理 RGB24(3)，当前 %s，请换 texture2ddecoder 解" % fmt)
        return None
    a = np.frombuffer(raw, np.uint8).reshape(h, w, 3)[::-1]   # Unity 自下而上
    if save:
        from PIL import Image
        os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
        Image.fromarray(a).save(OUT_PNG)
        print("  -> %s" % os.path.abspath(OUT_PNG))
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default=BUNDLE)
    ap.add_argument("--list", choices=["tex", "mat", "shader"])
    a = ap.parse_args()
    if not os.path.exists(a.bundle):
        sys.exit("bundle 不存在: %s" % a.bundle)
    print("bundle: %s  (%.1f MB)" % (a.bundle, os.path.getsize(a.bundle) / 1e6))
    env, objs = load(a.bundle)
    if a.list:
        want = {"tex": "Texture2D", "mat": "Material", "shader": "Shader"}[a.list]
        for o in env.objects:
            if o.type.name == want:
                try:
                    nm = o.read().m_Name
                except Exception:
                    nm = "?"
                print("  %-50s pid=%s" % (str(nm)[:50], o.path_id))
        return
    dump_material(objs)
    print()
    dump_texture(env, objs, TEX_PID)


if __name__ == "__main__":
    main()
