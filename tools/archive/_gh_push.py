"""在 SNI 阻断期反复尝试推送（github.com 直连被动态阻断，逐个 IP 轮换）。

用法：python tools/_gh_push.py [--max-rounds 8]
成功判据：远端 refs/heads/main 的 sha 等于本地 HEAD。
"""
import subprocess
import sys
import time

IPS = ["20.205.243.166", "20.205.243.161", "20.27.177.113", "140.82.113.4",
       "140.82.114.4", "20.87.245.0", "20.200.245.247", "20.207.73.82"]

CLEAN = ["-u", "http_proxy", "-u", "https_proxy", "-u", "HTTP_PROXY",
         "-u", "HTTPS_PROXY", "-u", "ALL_PROXY", "-u", "all_proxy"]


def run(args, timeout=90):
    return subprocess.run(["env"] + CLEAN + ["git", "-c", "http.proxy=", "-c", "https.proxy="]
                          + args, capture_output=True, text=True, timeout=timeout)


def head():
    return run(["rev-parse", "HEAD"]).stdout.strip()


def remote(ip):
    r = run(["-c", "http.curloptResolve=github.com:443:%s" % ip, "ls-remote", "origin", "main"])
    for line in r.stdout.splitlines():
        if line.endswith("refs/heads/main"):
            return line.split()[0]
    return None


def main():
    rounds = 8
    if "--max-rounds" in sys.argv:
        rounds = int(sys.argv[sys.argv.index("--max-rounds") + 1])
    want = head()
    print("local HEAD %s" % want[:9])
    for i in range(rounds):
        for ip in IPS:
            try:
                cur = remote(ip)
            except subprocess.TimeoutExpired:
                continue
            if cur is None:
                print("  r%d %-16s ls-remote 失败" % (i + 1, ip))
                continue
            if cur == want:
                print("  远端已是 %s，无需推送" % want[:9])
                return 0
            print("  r%d %-16s ls-remote OK (远端 %s)，尝试 push" % (i + 1, ip, cur[:9]))
            r = run(["-c", "http.curloptResolve=github.com:443:%s" % ip, "push", "origin", "main"], 180)
            if r.returncode == 0:
                print("  PUSH OK")
                print(r.stdout.strip()[:400])
                return 0
            print("       push 失败: %s" % (r.stderr.strip().splitlines() or ["?"])[-1][:120])
        time.sleep(5)
    print("全部轮次失败")
    return 1


if __name__ == "__main__":
    sys.exit(main())
