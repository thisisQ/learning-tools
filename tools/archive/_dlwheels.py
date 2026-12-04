"""临时脚本：从清华源挑 cp313-win_amd64 / py3-none-any 轮子并带进度下载。
pip 在本机解析不了索引（from versions: none），所以手工取包。
用法: python tools/_dlwheels.py brotli attrs fsspec ...
"""
import os, re, sys, urllib.request

INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple/%s/"
OUT = os.path.join(os.path.dirname(__file__), "..", "logs", "_pipdl")
PREF = [
    r"cp313-cp313-win_amd64\.whl$",
    r"cp313-abi3-win_amd64\.whl$",
    r"cp313-cp313t-win_amd64\.whl$",
    r"py3-none-any\.whl$",
    r"py2\.py3-none-any\.whl$",
    r"cp313-cp313-win32\.whl$",
    r"py2-none-any\.whl$",
]


def pick(pkg):
    with urllib.request.urlopen(INDEX % pkg, timeout=40) as f:
        html = f.read().decode("utf-8", "replace")
    links = re.findall(r'href="([^"#]+\.whl)', html)
    if not links:
        return None
    # 取版本号最大的，再按优先级挑
    def ver(u):
        m = re.search(r"-(\d+(?:\.\d+)*)-", os.path.basename(u))
        return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)
    links.sort(key=ver, reverse=True)
    top_ver = ver(links[0])
    same = [u for u in links if ver(u) == top_ver]
    for pat in PREF:
        for u in same:
            if re.search(pat, u):
                return u
    return None


def dl(pkg):
    u = pick(pkg)
    if not u:
        print("  [跳过] %s 找不到合适轮子" % pkg)
        return False
    name = os.path.basename(u)
    dst = os.path.join(OUT, name)
    if os.path.exists(dst):
        print("  [已有] %s  %d B" % (name, os.path.getsize(dst)))
        return True
    url = urllib.parse.urljoin("https://pypi.tuna.tsinghua.edu.cn/simple/%s/" % pkg, u)
    print("  -> %s" % name)
    with urllib.request.urlopen(url, timeout=120) as r, open(dst, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        last = -10
        while True:
            b = r.read(65536)
            if not b:
                break
            f.write(b)
            got += len(b)
            if total:
                pct = got * 100 // total
                if pct >= last + 10:
                    bar = "#" * (pct // 5) + "." * (20 - pct // 5)
                    print("     [%s] %3d%%  %d/%d B" % (bar, pct, got, total), end="\r", flush=True)
                    last = pct
    print("     %s  %d B  完成" % (name, got))
    return True


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    import urllib.parse
    ok = 0
    for p in sys.argv[1:]:
        print("== %s ==" % p)
        if dl(p):
            ok += 1
    print("下载成功 %d/%d" % (ok, len(sys.argv) - 1))
