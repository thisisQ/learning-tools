# -*- coding: utf-8 -*-
"""只读：从北斗服务端 REST 拉测谎记录的 12 个真值字段。

为什么存在：
  客户端 ijl15.dll 的逐帧 ndjson dump 是死代码（`cmp [ebx+0x1dc],0` 全 DLL 只有
  1 处读、0 处写，结构体 memset 清零后再无人赋值），拿逐帧真值只能读进程内存，
  属侵入手段，不做。但客户端每局结束会上报一个 12 字段汇总包，服务端把它塞进
  `LieDetectorRecordVO` 并挂在 `GET /api/lie-detector/records`（需 JWT）。
  这个探针就是把那条出口接上——只读，不动服务端、不动数据库。

登录协议（反编译 AuthController/AuthService/SubmitBody 得到，试错确认）：
  POST /auth/v1/login
  body: {"requestId":"<uuid>","data":{"username":"admin","password":"admin"}}
  注意 key 是 `username` 不是 `name`；字段名写错时服务端会执行
  `SELECT * FROM accounts WHERE name = null`，返回「账号或密码错误」（40002），
  极易误判成密码错。排查手法：临时开 MySQL general_log 看真实 SQL。

用法：
  python tools/lie/probe_server_records.py                 # 列表 + 存 logs/lie_records.json
  python tools/lie/probe_server_records.py --json-only     # 只刷文件
  python tools/lie/probe_server_records.py --base http://127.0.0.1:8686
"""
import argparse
import json
import math
import os
import sys
import urllib.request

BASE = "http://127.0.0.1:8686"
USER = "admin"
PASSWORD = "admin"
OUT = os.path.join("logs", "lie_records.json")


def _post(url, payload):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def login(base):
    uuid = "00000000-0000-0000-0000-0000000000aa"
    j = _post(base + "/auth/v1/login",
              {"requestId": uuid,
               "data": {"username": USER, "password": PASSWORD}})
    if j.get("code") != 20000:
        raise RuntimeError("登录失败：%s %s" % (j.get("code"), j.get("message")))
    return j["data"]["token"]


def fetch(base=BASE):
    tok = login(base)
    j = _get(base + "/api/lie-detector/records", tok)
    if j.get("code") != 20000:
        raise RuntimeError("取记录失败：%s %s" % (j.get("code"), j.get("message")))
    return j["data"]


def table(rows):
    rows = sorted(rows, key=lambda x: x["sessionId"])
    print("%-4s %-8s %7s %7s %8s %8s %8s %6s %5s  %s"
          % ("sid", "status", "hit%", "pass%", "errPx", "speed", "spin", "shape", "R", "createdAt"))
    Rs = []
    for r in rows:
        w = abs(r["targetSpinDegS"]) * math.pi / 180.0
        R = r["targetSpeedPxS"] / w if w > 1e-9 else 0.0
        Rs.append(R)
        print("%-4d %-8s %6.2f%% %6.2f%% %8.2f %8.2f %+8.2f %6d %5.1f  %s"
              % (r["sessionId"], r["status"], r["hitRatio"] * 100, r["passRatio"] * 100,
                 r["meanErrorPx"], r["targetSpeedPxS"], r["targetSpinDegS"],
                 r["shapeIdx"], R, r["createdAt"]))
    if Rs:
        print("\nR = speed/|spin| : min %.1f max %.1f mean %.1f"
              % (min(Rs), max(Rs), sum(Rs) / len(Rs)))
    if len(rows) > 2:
        xs = [r["meanErrorPx"] for r in rows]
        ys = [r["hitRatio"] for r in rows]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
        den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
        if den > 1e-9:
            print("corr(hitRatio, meanErrorPx) = %.3f" % (num / den))
    pos = [r for r in rows if r["targetSpinDegS"] > 0]
    neg = [r for r in rows if r["targetSpinDegS"] < 0]
    if pos and neg:
        print("spin>0 %d 局 hit均值 %.2f%% | spin<0 %d 局 hit均值 %.2f%%"
              % (len(pos), 100 * sum(r["hitRatio"] for r in pos) / len(pos),
                 len(neg), 100 * sum(r["hitRatio"] for r in neg) / len(neg)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--json-only", action="store_true")
    a = ap.parse_args()
    rows = fetch(a.base)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"data": rows}, f, ensure_ascii=False, indent=1)
    if not a.json_only:
        table(rows)
    print("\n已写入 %s（%d 条）" % (OUT, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
