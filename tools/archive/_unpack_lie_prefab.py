"""临时脚本：列 prefab bundle 里的对象（只读，不写任何东西到游戏目录）"""
import sys, collections
import UnityPy

P = r"D:/冒险岛online/mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w/prefab_92f0a4d0c9ccb93c6b19fd0343b50120.bundle"

env = UnityPy.load(P)
cnt = collections.Counter()
rows = []
for obj in env.objects:
    t = obj.type.name
    cnt[t] += 1
    try:
        if t in ("Texture2D", "Sprite", "Material", "Shader", "MonoBehaviour", "Mesh", "TextAsset"):
            d = obj.read()
            nm = getattr(d, "m_Name", None) or getattr(d, "name", "?")
            extra = ""
            if t == "Texture2D":
                extra = "%dx%d fmt=%s" % (getattr(d, "m_Width", 0), getattr(d, "m_Height", 0),
                                          getattr(d, "m_TextureFormat", "?"))
            rows.append((t, nm, extra, obj.path_id))
    except Exception as e:
        rows.append((t, "<read fail %s>" % type(e).__name__, "", obj.path_id))

print("=== 类型统计 ===")
for k, v in cnt.most_common():
    print("  %-18s %d" % (k, v))
print("\n=== 关键对象 ===")
for t, nm, extra, pid in sorted(rows, key=lambda r: (r[0], str(r[1]))):
    print("  %-14s %-46s %-22s pid=%s" % (t, str(nm)[:46], extra, pid))
