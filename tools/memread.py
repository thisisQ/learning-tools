# -*- coding: utf-8 -*-
r"""北斗客户端内存读取（只读）——给开发提供真值。

只读：不写内存、不注入、不改任何东西。

两种用法
--------
**常驻模式（推荐）**：以管理员运行一次 `tools\mem_serv_admin.bat`，
之后所有命令都用普通权限跑，自动走本地服务，不用再点 UAC。

**直连模式**：直接以管理员跑命令（每次都要提权）。

命令
----
    probe                 能不能读、内存布局
    scan <x>              全私有堆扫 int32 == x（--float 扫 float32）
    next <x>              在候选里按新值再筛一轮
    show                  看候选地址当前的值
    peek <addr> [n]       十六进制查看
    trace <addr> [sec]    监视变化，写 logs/mem_trace.jsonl（需管理员直连）
    reset                 清空候选
    pos                   读已锁定的角色坐标
    state                 读坐标 + 上帧 + +0x3C（一次往返，给 20Hz 采样用）
    serve                 启动本地服务（管理员）

找坐标的套路（不需要知道版本偏移）
----
    1. 游戏里 `!pos` 得到真值 x/y
    2. scan <x>            -> 候选
    3. 走一段，再 `!pos`
    4. next <新x>          -> 通常剩几十个
    5. 重复，最后剩几个；trace 确认走一步值跟着变

候选存在 logs/mem_cand.json，跨进程调用接着用。
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as w
import json
import os
import socket
import sys
import threading
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, "logs")
CAND_FILE = os.path.join(LOGS, "mem_cand.json")
POS_FILE = os.path.join(LOGS, "pos_addr.json")
TRACE_FILE = os.path.join(LOGS, "mem_trace.jsonl")

RPC_PORT = 9500

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi = ctypes.WinDLL("advapi32", use_last_error=True)

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
MEM_IMAGE = 0x1000000
MEM_MAPPED = 0x40000

PAGE_READONLY = 0x02
PAGE_READWRITE = 0x04
PAGE_WRITECOPY = 0x08
PAGE_EXECUTE_READ = 0x20
PAGE_EXECUTE_READWRITE = 0x40
PAGE_EXECUTE_WRITECOPY = 0x80

READABLE = {PAGE_READONLY, PAGE_READWRITE, PAGE_WRITECOPY,
            PAGE_EXECUTE_READ, PAGE_EXECUTE_READWRITE, PAGE_EXECUTE_WRITECOPY}

TH32CS_SNAPPROCESS = 0x00000002


# ---------------------------------------------------------------- 结构体

class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", w.DWORD),
        ("cntUsage", w.DWORD),
        ("th32ProcessID", w.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", w.DWORD),
        ("cntThreads", w.DWORD),
        ("th32ParentProcessID", w.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", w.DWORD),
        ("szExeFile", ctypes.c_char * 260),
    ]


class MBI(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", w.DWORD),
        ("__align1", w.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", w.DWORD),
        ("Protect", w.DWORD),
        ("Type", w.DWORD),
        ("__align2", w.DWORD),
    ]


k32.VirtualQueryEx.argtypes = [w.HANDLE, ctypes.c_void_p,
                               ctypes.POINTER(MBI), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t

k32.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = w.BOOL

k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
k32.OpenProcess.restype = w.HANDLE


# ---------------------------------------------------------------- 权限

def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def enable_debug_priv() -> bool:
    TOKEN_ADJUST_PRIVILEGES = 0x0020
    TOKEN_QUERY = 0x0008
    SE_PRIVILEGE_ENABLED = 0x0002

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", w.DWORD), ("HighPart", ctypes.c_long)]

    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Luid", LUID), ("Attributes", w.DWORD)]

    class TOKEN_PRIVILEGES(ctypes.Structure):
        _fields_ = [("PrivilegeCount", w.DWORD),
                    ("Privileges", LUID_AND_ATTRIBUTES * 1)]

    htok = w.HANDLE()
    if not advapi.OpenProcessToken(k32.GetCurrentProcess(),
                                   TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
                                   ctypes.byref(htok)):
        return False
    luid = LUID()
    if not advapi.LookupPrivilegeValueW(None, "SeDebugPrivilege", ctypes.byref(luid)):
        k32.CloseHandle(htok)
        return False
    tp = TOKEN_PRIVILEGES()
    tp.PrivilegeCount = 1
    tp.Privileges[0].Luid = luid
    tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
    ok = advapi.AdjustTokenPrivileges(htok, False, ctypes.byref(tp),
                                      ctypes.sizeof(tp), None, None)
    err = ctypes.get_last_error()
    k32.CloseHandle(htok)
    return bool(ok) and err == 0


# ---------------------------------------------------------------- 进程

def find_pid(names=("BeiDou.exe",)) -> list:
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (0, -1):
        return []
    pe = PROCESSENTRY32()
    pe.dwSize = ctypes.sizeof(PROCESSENTRY32)
    out = []
    if k32.Process32First(snap, ctypes.byref(pe)):
        while True:
            nm = pe.szExeFile.decode("mbcs", "replace")
            if any(nm.lower() == n.lower() for n in names):
                out.append((pe.th32ProcessID, nm))
            if not k32.Process32Next(snap, ctypes.byref(pe)):
                break
    k32.CloseHandle(snap)
    return out


def open_proc(pid: int):
    for rights in (PROCESS_VM_READ | PROCESS_QUERY_INFORMATION,
                   PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION):
        h = k32.OpenProcess(rights, False, pid)
        if h:
            return h, rights
    return None, ctypes.get_last_error()


def regions(h):
    mbi = MBI()
    addr = 0
    while addr < 0x80000000:
        n = k32.VirtualQueryEx(h, ctypes.c_void_p(addr),
                               ctypes.byref(mbi), ctypes.sizeof(mbi))
        if not n:
            break
        base = mbi.BaseAddress or 0
        size = mbi.RegionSize or 0
        if size == 0:
            break
        yield base, size, mbi.State, mbi.Protect, mbi.Type
        addr = base + size


# ---------------------------------------------------------------- 读写

_NREAD = ctypes.c_size_t()


def _read_raw(h, addr: int, size: int) -> bytes:
    buf = ctypes.create_string_buffer(size)
    if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, size, ctypes.byref(_NREAD)):
        return b""
    return buf.raw[:_NREAD.value]


def read_mem(h, addr: int, size: int):
    data = _read_raw(h, addr, size)
    return data or None


def read_segments(h, addr: int, size: int):
    """返回 [(相对偏移, bytes)]；整段不通就逐页试，坏页跳过。"""
    data = _read_raw(h, addr, size)
    if len(data) == size:
        return [(0, data)]
    out = []
    for o in range(0, size, 0x1000):
        n = min(0x1000, size - o)
        d = _read_raw(h, addr + o, n)
        if d:
            out.append((o, d))
    return out


def read_i32(h, addr: int):
    b = read_mem(h, addr, 4)
    return None if not b or len(b) < 4 else int(np.frombuffer(b, dtype=np.int32)[0])


def read_f32(h, addr: int):
    b = read_mem(h, addr, 4)
    return None if not b or len(b) < 4 else float(np.frombuffer(b, dtype=np.float32)[0])


def scan_value(h, value, as_float=False, scope="private", quiet=False):
    hits = []
    t0 = time.time()
    scanned = 0
    for base, size, state, protect, mtype in regions(h):
        if state != MEM_COMMIT or (protect & 0xFF) not in READABLE:
            continue
        if scope == "private" and mtype != MEM_PRIVATE:
            continue
        if scope == "image" and mtype != MEM_IMAGE:
            continue
        off = 0
        while off < size:
            want = min(1 << 20, size - off)
            for rel, buf in read_segments(h, base + off, want):
                usable = (len(buf) // 4) * 4
                if usable:
                    if as_float:
                        far = np.frombuffer(buf[:usable], dtype=np.float32)
                        idx = np.nonzero(np.abs(far - value) < 1e-3)[0]
                    else:
                        arr = np.frombuffer(buf[:usable], dtype=np.uint8).view(np.int32)
                        idx = np.nonzero(arr == value)[0]
                    for i in idx:
                        hits.append(base + off + rel + int(i) * 4)
                    scanned += usable
            off += want
    if not quiet:
        print("[scan] %.1f MB  %.2fs  命中 %d" %
              (scanned / 1048576.0, time.time() - t0, len(hits)))
    return hits


# ---------------------------------------------------------------- 候选

def save_cand(hits, value, kind):
    os.makedirs(LOGS, exist_ok=True)
    tmp = CAND_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"value": value, "kind": kind, "hits": hits,
                   "t": time.time()}, f)
    os.replace(tmp, CAND_FILE)


def load_cand():
    if not os.path.exists(CAND_FILE):
        return None
    try:
        with open(CAND_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_pos(addr, pid=None, note=""):
    os.makedirs(LOGS, exist_ok=True)
    tmp = POS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"addr": addr, "pid": pid, "note": note,
                   "t": time.time()}, f)
    os.replace(tmp, POS_FILE)


def load_pos():
    if not os.path.exists(POS_FILE):
        return None
    try:
        with open(POS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ---------------------------------------------------------------- 执行核心

def fail(text, need="", **extra):
    d = {"ok": False, "text": text, "need": need, "lines": []}
    d.update(extra)
    return d


def ok(text, lines=None, **extra):
    d = {"ok": True, "text": text, "lines": lines or []}
    d.update(extra)
    return d


def execute(cmd, p):
    """在有 handle 的前提下执行命令。返回 dict。"""
    if cmd == "probe":
        lines = ["管理员权限 = %s" % is_admin(),
                 "SeDebugPrivilege = %s" % enable_debug_priv()]
        procs = find_pid()
        if not procs:
            lines.append("没找到 BeiDou.exe —— 客户端没启动。")
            return ok("", lines)
        pid, nm = procs[0]
        lines.append("进程 %s pid=%d" % (nm, pid))
        h, rights = open_proc(pid)
        if not h:
            return fail("OpenProcess 失败 err=%d" % rights, need="server",
                        lines=lines)
        try:
            lines.append("OpenProcess OK rights=0x%04X" % rights)
            wow = w.BOOL()
            k32.IsWow64Process(h, ctypes.byref(wow))
            lines.append("32 位进程(WOW64) = %s" % bool(wow.value))
            total = priv = 0
            img_base = None
            for base, size, state, protect, mtype in regions(h):
                if state == MEM_COMMIT and (protect & 0xFF) in READABLE:
                    total += size
                    if mtype == MEM_PRIVATE:
                        priv += size
                    if img_base is None and mtype == MEM_IMAGE:
                        img_base = base
            lines.append("可读已提交 = %.1f MB（私有堆 %.1f MB）"
                         % (total / 1048576.0, priv / 1048576.0))
            if img_base:
                head = read_mem(h, img_base, 64)
                lines.append("镜像基址 0x%08X 前16字节 = %s"
                             % (img_base, head[:16].hex() if head else "读不到"))
                if head and head[:2] == b"MZ":
                    lines.append("MZ 头正常 —— 可正常读取")
            return ok("", lines)
        finally:
            k32.CloseHandle(h)

    procs = find_pid()
    if not procs:
        return fail("没找到 BeiDou.exe，先启动游戏客户端。")
    h, rights = open_proc(procs[0][0])
    if not h:
        return fail("OpenProcess 失败 err=%d（非管理员读不了，需启动本地服务）"
                    % rights, need="server")
    try:
        if cmd == "scan":
            val = p["value"]
            hits = scan_value(h, val, as_float=p.get("as_float", False),
                              scope=p.get("scope", "private"), quiet=True)
            pair = p.get("pair")
            if pair is not None and not p.get("as_float"):
                want = int(round(pair))
                # 坐标常成对存放（Point 是相邻两个 int），前后各试一次
                hits = [a for a in hits
                        if read_i32(h, a + 4) == want or read_i32(h, a - 4) == want]
            save_cand(hits, val, "float" if p.get("as_float") else "int")
            if len(hits) == 1:
                save_pos(hits[0], note="auto")
            lines = ["0x%08X" % x for x in hits[:40]]
            extra = "，已锁定为坐标地址" if len(hits) == 1 else ""
            return ok("候选 %d 个%s" % (len(hits), extra), lines)

        if cmd == "next":
            cand = load_cand()
            if not cand:
                return fail("没有候选，先 scan。")
            as_float = cand.get("kind") == "float"
            pair = p.get("pair")
            keep = []
            for addr in cand["hits"]:
                v = read_f32(h, addr) if as_float else read_i32(h, addr)
                if v is None:
                    continue
                hit = abs(v - p["value"]) < 1e-3 if as_float else (v == p["value"])
                if hit and pair is not None and not as_float:
                    hit = read_i32(h, addr + 4) == int(round(pair))
                if hit:
                    keep.append(addr)
            save_cand(keep, p["value"], cand.get("kind", "int"))
            if len(keep) == 1:
                save_pos(keep[0], note="auto")
            lines = ["0x%08X" % x for x in keep[:40]]
            extra = "，已锁定为坐标地址" if len(keep) == 1 else ""
            return ok("上一轮 %d -> 现在 %d%s"
                      % (len(cand["hits"]), len(keep), extra), lines)

        if cmd == "pos":
            pa = load_pos()
            if not pa:
                return fail("还没锁定坐标地址。先用 scan <x> --pair <y> 再 next <x2> --pair <y2>。")
            addr = pa["addr"]
            x = read_i32(h, addr)
            y = read_i32(h, addr + 4)
            if x is None or y is None:
                return fail("地址 0x%08X 读不到了（客户端可能重启过，要重新定位）" % addr)
            return ok("x=%s  y=%s  addr=0x%08X" % (x, y, addr), x=x, y=y)

        if cmd == "state":
            # 一次往返读齐 x/y/上帧/爬绳候选，避免 40Hz 下每个字段一次 RPC
            pa = load_pos()
            if not pa:
                return fail("还没锁定坐标地址。先用 scan <x> --pair <y> 再 next <x2> --pair <y2>。")
            addr = pa["addr"]
            x = read_i32(h, addr)
            y = read_i32(h, addr + 4)
            if x is None or y is None:
                return fail("地址 0x%08X 读不到了（客户端可能重启过，要重新定位）" % addr)
            px = read_i32(h, addr + 8)
            py = read_i32(h, addr + 0xC)
            fl = read_i32(h, addr + 0x3C)
            return ok("x=%s  y=%s  上帧=(%s,%s)  +3C=%s  addr=0x%08X"
                      % (x, y, px, py, fl, addr),
                      x=x, y=y, px=px, py=py, flag3c=fl, addr=addr)

        if cmd == "setpos":
            addr = int(p["addr"], 0) if isinstance(p["addr"], str) else int(p["addr"])
            x = read_i32(h, addr)
            y = read_i32(h, addr + 4)
            if x is None or y is None:
                return fail("0x%08X 读不到" % addr)
            save_pos(addr, note="manual")
            return ok("已锁定 0x%08X = (%s, %s)" % (addr, x, y), x=x, y=y)

        if cmd == "show":
            cand = load_cand()
            if not cand:
                return fail("没有候选。")
            as_float = cand.get("kind") == "float"
            lines = []
            for addr in cand["hits"][:60]:
                v = read_f32(h, addr) if as_float else read_i32(h, addr)
                lines.append("0x%08X = %s" % (addr, v))
            return ok("value=%s kind=%s hits=%d"
                      % (cand["value"], cand["kind"], len(cand["hits"])), lines)

        if cmd == "peek":
            addr = int(p["addr"], 0) if isinstance(p["addr"], str) else int(p["addr"])
            size = int(p.get("size", 64))
            data = read_mem(h, addr, size)
            if not data:
                return fail("读不到 0x%08X" % addr)
            lines = ["0x%08X  %d 字节" % (addr, len(data))]
            for i in range(0, len(data), 16):
                row = data[i:i + 16]
                hexs = " ".join("%02X" % b for b in row)
                txt = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
                lines.append("+%04X  %-47s  %s" % (i, hexs, txt))
            ints = np.frombuffer(data[:(len(data) // 4) * 4], dtype=np.int32)
            lines.append("int32: %s" % list(ints[:16]))
            flts = np.frombuffer(data[:(len(data) // 4) * 4], dtype=np.float32)
            lines.append("float: %s" % [round(float(x), 2) for x in flts[:16]])
            return ok("", lines)

        if cmd == "read":
            addr = int(p["addr"], 0) if isinstance(p["addr"], str) else int(p["addr"])
            return ok("", [str(read_i32(h, addr))], value=read_i32(h, addr))

        if cmd == "trace":
            addr = int(p["addr"], 0) if isinstance(p["addr"], str) else int(p["addr"])
            sec = float(p.get("sec", 10.0))
            interval = float(p.get("interval", 0.1))
            as_float = p.get("as_float", False)
            os.makedirs(LOGS, exist_ok=True)
            t_end = time.time() + sec
            n = 0
            with open(TRACE_FILE, "a", encoding="utf-8") as f:
                while time.time() < t_end:
                    v = read_f32(h, addr) if as_float else read_i32(h, addr)
                    if v is not None:
                        f.write(json.dumps({"t": round(time.time(), 3),
                                            "addr": addr, "v": v}) + "\n")
                        f.flush()
                        n += 1
                    time.sleep(interval)
            return ok("写入 %d 条 -> %s" % (n, TRACE_FILE))

        return fail("未知命令 %s" % cmd)
    finally:
        k32.CloseHandle(h)


# ---------------------------------------------------------------- RPC

_MTIME = [0.0]
_LIVE = [None]      # 当前在用的执行模块；热重载后换新，不依赖 reload(__main__)


def _maybe_reload():
    """源码改了自动热重载，省得每次改都要重启服务。

    不能用 importlib.reload(__main__)：以脚本方式启动时 __main__ 没有 spec，
    reload 会直接抛 ImportError，而 print 落在服务窗口里没人看得见 —— 表现就是
    「改了代码、服务还在跑老版本」。改成按路径加载成独立模块。
    """
    try:
        m = os.path.getmtime(os.path.abspath(__file__))
    except OSError:
        return
    if _MTIME[0] == 0.0:
        _MTIME[0] = m
        _LIVE[0] = sys.modules.get("__main__")
        return
    if m == _MTIME[0]:
        return
    try:
        import importlib.util
        path = os.path.abspath(__file__)
        spec = importlib.util.spec_from_file_location("memread_live", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _LIVE[0] = mod
        _MTIME[0] = m
        print("[reload] 代码已更新")
    except Exception as e:
        print("[reload] 失败（继续用旧代码）: %s" % e)


def rpc(cmd, params, timeout=180.0):
    s = socket.create_connection(("127.0.0.1", RPC_PORT), timeout=timeout)
    try:
        s.sendall(json.dumps({"cmd": cmd, "p": params}).encode("utf-8"))
        s.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            b = s.recv(65536)
            if not b:
                break
            chunks.append(b)
        return json.loads(b"".join(chunks).decode("utf-8"))
    finally:
        s.close()


def serve(port=RPC_PORT):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("127.0.0.1", port))
    except OSError as e:
        print("端口 %d 绑定失败：%s（服务可能已在运行）" % (port, e))
        return 1
    srv.listen(16)
    print("=" * 50)
    print(" memread 本地服务已启动  127.0.0.1:%d" % port)
    print(" 保持此窗口开启；关掉即停止。")
    print(" 其它命令可直接用普通权限运行。")
    print("=" * 50)
    print(" 管理员权限 = %s" % is_admin())
    print(" SeDebugPrivilege = %s" % enable_debug_priv())

    def handle(conn):
        try:
            conn.settimeout(300)
            chunks = []
            while True:
                b = conn.recv(65536)
                if not b:
                    break
                chunks.append(b)
            req = json.loads(b"".join(chunks).decode("utf-8"))
            cmd = req.get("cmd", "")
            _maybe_reload()
            mod = _LIVE[0] or sys.modules.get("__main__")
            fn = getattr(mod, "execute", execute) if mod else execute
            res = fn(cmd, req.get("p") or {})
            conn.sendall(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            print("[%s] %s -> %s" % (time.strftime("%H:%M:%S"), cmd,
                                     res.get("text") or ("%d 行" % len(res.get("lines", [])))))
        except Exception as e:
            try:
                conn.sendall(json.dumps({"ok": False, "text": "服务端异常: %s" % e,
                                         "lines": []}).encode("utf-8"))
            except Exception:
                pass
        finally:
            conn.close()

    try:
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=handle, args=(conn,), daemon=True).start()
    except KeyboardInterrupt:
        print("\n服务停止。")
    finally:
        srv.close()
    return 0


def dispatch(cmd, params):
    """本地能直连就直连，否则走服务。"""
    r = execute(cmd, params)
    if r.get("need") == "server":
        try:
            return rpc(cmd, params)
        except OSError:
            return fail("读不到进程，本地服务也没启动。\n"
                        "请以管理员运行 tools\\mem_serv_admin.bat 开服务。")
    return r


def show(r):
    if r.get("text"):
        print(r["text"])
    for line in r.get("lines") or []:
        print("  " + line)


# ---------------------------------------------------------------- CLI

def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    p = argparse.ArgumentParser(description="北斗客户端只读内存工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("probe", help="检测可读性与权限").set_defaults(cmd_name="probe")
    sub.add_parser("show", help="看候选当前值").set_defaults(cmd_name="show")
    sub.add_parser("reset", help="清空候选").set_defaults(cmd_name="reset")
    sub.add_parser("pos", help="读已锁定的角色坐标").set_defaults(cmd_name="pos")
    sub.add_parser("state", help="读坐标 + 上帧 + +0x3C（一次往返）").set_defaults(cmd_name="state")

    sp = sub.add_parser("setpos", help="手动锁定坐标地址")
    sp.add_argument("addr")
    sp.set_defaults(cmd_name="setpos")

    sp = sub.add_parser("scan", help="全堆扫描一个值")
    sp.add_argument("value", type=float)
    sp.add_argument("--float", action="store_true")
    sp.add_argument("--pair", type=float, default=None,
                    help="同时要求相邻 int 等于该值（找 x/y 成对存放）")
    sp.add_argument("--scope", default="private", choices=["private", "image", "all"])
    sp.set_defaults(cmd_name="scan")

    sp = sub.add_parser("next", help="在候选里按新值筛")
    sp.add_argument("value", type=float)
    sp.add_argument("--pair", type=float, default=None,
                    help="同时要求 addr+4 等于该值（y 坐标）")
    sp.set_defaults(cmd_name="next")

    sp = sub.add_parser("peek", help="十六进制查看")
    sp.add_argument("addr")
    sp.add_argument("size", nargs="?", type=int, default=64)
    sp.set_defaults(cmd_name="peek")

    sp = sub.add_parser("read", help="读一个 int32")
    sp.add_argument("addr")
    sp.set_defaults(cmd_name="read")

    sp = sub.add_parser("trace", help="监视地址变化")
    sp.add_argument("addr")
    sp.add_argument("--sec", type=float, default=10.0)
    sp.add_argument("--interval", type=float, default=0.1)
    sp.add_argument("--float", action="store_true")
    sp.set_defaults(cmd_name="trace")

    sp = sub.add_parser("serve", help="启动本地服务（管理员）")
    sp.add_argument("--port", type=int, default=RPC_PORT)
    sp.set_defaults(cmd_name="serve")

    a = p.parse_args()

    if a.cmd_name == "serve":
        sys.exit(serve(a.port))

    if a.cmd_name == "reset":
        if os.path.exists(CAND_FILE):
            os.remove(CAND_FILE)
        print("候选已清空。")
        sys.exit(0)

    params = {}
    if a.cmd_name == "scan":
        params = {"value": float(a.value) if a.float else int(round(a.value)),
                  "as_float": a.float, "scope": a.scope, "pair": a.pair}
    elif a.cmd_name == "next":
        params = {"value": a.value, "pair": a.pair}
    elif a.cmd_name == "setpos":
        params = {"addr": a.addr}
    elif a.cmd_name == "peek":
        params = {"addr": a.addr, "size": a.size}
    elif a.cmd_name == "read":
        params = {"addr": a.addr}
    elif a.cmd_name == "trace":
        params = {"addr": a.addr, "sec": a.sec,
                  "interval": a.interval, "as_float": a.float}

    r = dispatch(a.cmd_name, params)
    show(r)
    sys.exit(0 if r.get("ok") else 1)


if __name__ == "__main__":
    main()
