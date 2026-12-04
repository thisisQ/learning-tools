"""并发扫描 github.com 可用节点（TLS 握手 + 真实 HTTP 请求判定）。

本机对 SNI=github.com 的连接被针对性阻断，但封锁是动态的：
部分节点会间歇放行。这里从 GitHub 官方公布的 web 段里抽样，
找出此刻能完成 TLS 握手并返回 HTTP 响应的 IP，写入 hosts。

用法：python tools/_gh_scan.py [--apply]
    --apply  把最优 IP 写进 hosts 并刷新 DNS
"""
import concurrent.futures as cf
import socket
import ssl
import subprocess
import sys
import time

HOSTS = r"C:\Windows\System32\drivers\etc\hosts"
SNI = "github.com"
PATH = "/login/device"

cands = []

# 已知曾经过的节点（优先测）
cands += ["4.237.22.38", "20.233.83.145", "20.26.156.215", "20.87.245.0",
          "20.175.192.147", "20.200.245.247", "20.207.73.82", "20.199.39.232",
          "20.201.28.151", "57.155.223.240", "20.205.243.161", "20.205.243.166"]

# 140.82.112.0/20
for c in range(112, 128):
    for d in (1, 3, 4, 5, 6, 25, 100, 121):
        cands.append("140.82.%d.%d" % (c, d))
# 143.55.64.0/20
for c in range(64, 80):
    for d in (1, 3, 100):
        cands.append("143.55.%d.%d" % (c, d))
# 192.30.252.0/22
for c in range(252, 256):
    for d in (1, 3, 100):
        cands.append("192.30.%d.%d" % (c, d))
# 185.199.108.0/22
for c in range(108, 112):
    for d in (1, 3):
        cands.append("185.199.%d.%d" % (c, d))

cands = list(dict.fromkeys(cands))
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def probe(ip):
    t0 = time.time()
    try:
        raw = socket.create_connection((ip, 443), timeout=3.5)
    except Exception:
        return None
    try:
        s = CTX.wrap_socket(raw, server_hostname=SNI)
    except Exception:
        raw.close()
        return None
    try:
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: curl/8\r\n"
               "Accept: */*\r\nConnection: close\r\n\r\n" % (PATH, SNI))
        s.sendall(req.encode())
        s.settimeout(4.0)
        buf = b""
        while len(buf) < 400:
            chunk = s.recv(400)
            if not chunk:
                break
            buf += chunk
    except Exception:
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass
    if not buf.startswith(b"HTTP/"):
        return None
    first = buf.split(b"\r\n", 1)[0].decode("latin1")
    code = first.split(" ")[1] if " " in first else "?"
    if code not in ("200", "301", "302"):
        return None
    return (ip, code, round(time.time() - t0, 2))


def main():
    print("扫描 %d 个候选..." % len(cands), flush=True)
    good = []
    with cf.ThreadPoolExecutor(max_workers=64) as ex:
        for r in ex.map(probe, cands):
            if r:
                good.append(r)
                print("  OK %-16s %s %ss" % r, flush=True)
    good.sort(key=lambda r: r[2])
    print("\n可用 %d 个" % len(good))
    if not good:
        return 1

    if "--apply" in sys.argv:
        with open(HOSTS, encoding="utf-8") as f:
            lines = f.read().splitlines()
        keep = [l for l in lines
                if not l.strip().endswith("github.com") or l.strip().startswith("#")]
        keep.append("# GitHub（%s 自动扫描选出，失效请重跑 tools/_gh_scan.py）"
                    % time.strftime("%H:%M"))
        for ip, _, _ in good[:8]:
            keep.append("%-15s github.com" % ip)
        with open(HOSTS, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("\n".join(keep) + "\n")
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
        print("已写入 hosts（前 %d 个）并刷新 DNS" % min(8, len(good)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
