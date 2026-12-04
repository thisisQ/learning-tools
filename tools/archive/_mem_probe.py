"""只读探测：目标进程是否可读、位数、模块基址。不做任何写入。"""
import ctypes
import ctypes.wintypes as w
import sys

k32 = ctypes.windll.kernel32

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
MAX_PATH = 260


class MODULEENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", w.DWORD),
        ("th32ModuleID", w.DWORD),
        ("th32ProcessID", w.DWORD),
        ("GlblcntUsage", w.DWORD),
        ("ProccntUsage", w.DWORD),
        ("modBaseAddr", ctypes.POINTER(ctypes.c_byte)),
        ("modBaseSize", w.DWORD),
        ("hModule", w.HMODULE),
        ("szModule", ctypes.c_char * 256),
        ("szExePath", ctypes.c_char * MAX_PATH),
    ]


def main():
    pid = int(sys.argv[1])
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        print("OpenProcess 失败，GetLastError=%d" % k32.GetLastError())
        print("（5=拒绝访问，需要管理员；87=参数错；1168=找不到进程）")
        return 1
    print("OpenProcess OK  handle=0x%X" % h)

    wow = w.BOOL()
    k32.IsWow64Process(h, ctypes.byref(wow))
    print("WOW64(32位进程) =", bool(wow.value))

    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    me = MODULEENTRY32()
    me.dwSize = ctypes.sizeof(MODULEENTRY32)
    mods = []
    if k32.Module32First(snap, ctypes.byref(me)):
        while True:
            base = ctypes.cast(me.modBaseAddr, ctypes.c_void_p).value or 0
            mods.append((me.szModule.decode("mbcs", "replace"), base, me.modBaseSize,
                         me.szExePath.decode("mbcs", "replace")))
            if not k32.Module32Next(snap, ctypes.byref(me)):
                break
    k32.CloseHandle(snap)

    print("模块数 =", len(mods))
    for name, base, size, path in mods[:12]:
        print("  %-24s base=0x%08X size=0x%08X  %s" % (name, base, size, path))

    if mods:
        name, base, size, _ = mods[0]
        buf = ctypes.create_string_buffer(64)
        n = ctypes.c_size_t()
        ok = k32.ReadProcessMemory(h, ctypes.c_void_p(base), buf, 64, ctypes.byref(n))
        print("读主模块头 64 字节 -> %s, 读到 %d 字节" % (bool(ok), n.value))
        print("  前16字节:", buf.raw[:16].hex())
    k32.CloseHandle(h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
