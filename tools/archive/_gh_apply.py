"""把扫描出的 GitHub 节点写进 hosts（需管理员权限）。

与 _gh_scan.py --apply 的区别：**不重扫**，只拿命令行给的 IP 写盘 + 刷 DNS。
方便先用普通权限扫好，再单独提权跑这一步。

用法：python tools/_gh_apply.py 1.2.3.4 5.6.7.8 ...
"""
import os
import subprocess
import sys
import time

HOSTS = r"C:\Windows\System32\drivers\etc\hosts"
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "logs", "gh_apply.log")


def say(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))


def main():
    ips = [a for a in sys.argv[1:] if a.count(".") == 3]
    open(LOG, "w", encoding="utf-8").close()
    if not ips:
        say("没有给 IP，退出")
        return 1
    say("待写入 %d 个：%s" % (len(ips), ", ".join(ips)))
    try:
        with open(HOSTS, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        keep = [l for l in lines
                if not l.strip().endswith("github.com")
                or l.strip().startswith("#")]
        keep.append("# GitHub（%s 扫描选出，失效请重跑 tools/_gh_scan.py）"
                    % time.strftime("%H:%M"))
        for ip in ips:
            keep.append("%-15s github.com" % ip)
        with open(HOSTS, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("\n".join(keep) + "\n")
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
        say("已写入 hosts 并刷新 DNS")
        return 0
    except Exception as e:
        say("失败：%r" % (e,))
        return 2


if __name__ == "__main__":
    sys.exit(main())
