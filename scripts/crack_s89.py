# -*- coding: utf-8 -*-
"""
crack_s89.py —— 只解 S8/S9 的一把 KeyA，再异或出四把。

流程:
  1. nfc-list 读 UID（或 --uid 指定）
  2. UID 推导 S1-3 / S4 密钥
  3. 用 ConPTY 跑 mfocx64（实时输出），一旦第 8/9 扇区解出 KeyA 就杀掉进程
  4. 用固定异或关系算出 S8A/S8B/S9A/S9B
  5. 把 S1-3 / S4 / S8 / S9 的全部密钥追加进 auto_keys\\h.dic（小写、自动去重）

用法:
  python crack_s89.py                    # 默认：字典模式
  python crack_s89.py --uid 3DE6F4C1
  python crack_s89.py --mode dark        # mfcuk 爆破
  python crack_s89.py --mode hard        # HardNested
  python crack_s89.py --dry-run          # 只算已知密钥
"""
import os
import re
import sys
import time
import queue
import codecs
import argparse
import subprocess
import threading

try:
    from winpty import PtyProcess
except Exception as e:
    print("[!] 缺少 pywinpty，请先: python -m pip install pywinpty")
    print("    " + str(e))
    sys.exit(2)

# 被重定向/管道时用 UTF-8，避免中文乱码；控制台里保持 Python 默认（正常显示）
if not sys.stdout.isatty():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

T1 = bytes([0x00, 0x01, 0x20, 0x00, 0x00, 0x04])   # S9A = S8A ^ T1
T2 = bytes([0x60, 0x84, 0x2D, 0x00, 0x00, 0x0C])   # KeyB = KeyA ^ T2
DEFAULT_PCR = r"C:\工具Tools\PCR532"


def hex6(b):
    return "".join("%02X" % x for x in b)


def spaced(b):
    return " ".join("%02X" % x for x in b)


def xor6(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def derive_keys(uid):
    u = list(uid)
    k1 = bytes([u[1] ^ 0x1B, u[3] ^ 0x93, u[2] ^ 0x24,
                u[3] ^ 0xEA, u[1] ^ 0x26, u[0] ^ 0x89])
    s4a = bytes([0x04, u[0] ^ 0xFF, u[1] ^ 0xFF,
                 u[2] ^ 0xFF, u[3] ^ 0xFF, 0x81])
    s4b = bytes([0xA2, 0x02, 0x0B, 0xC0, 0x71, 0x8D])
    return k1, s4a, s4b


def run_console(cmd, cwd, env, timeout=20):
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True,
                           timeout=timeout, stdin=subprocess.DEVNULL)
        raw = (p.stdout or b"") + (p.stderr or b"")
        return raw.decode("gbk", "replace"), p.returncode
    except Exception as e:
        return str(e), -1


def read_uid(pcr):
    env = dict(os.environ)
    env["LIBNFC_CONF"] = os.path.join(pcr, "libnfc.conf")
    out, _ = run_console([os.path.join(pcr, "nfc-bin", "nfc-list.exe")], pcr, env)
    m = re.search(r"UID \(NFCID1\):\s*((?:[0-9a-fA-F]{2}\s*)+)", out)
    if not m:
        print(out)
        return None
    return "".join(m.group(1).split())


def stream_pty(exe, args, cwd, env, detector):
    """在 ConPTY 里跑程序，实时打印输出；detector(buf) 返回非 None 时停止。"""
    try:
        pty = PtyProcess.spawn([exe] + args, cwd=cwd, env=env, dimensions=(40, 200))
    except Exception as e:
        print("[!] 启动失败: %s" % e)
        return None, ""

    q = queue.Queue()
    reader_done = {"v": False}

    def reader():
        while True:
            try:
                data = pty.fileobj.recv(4096)
            except Exception:
                break
            if not data:
                break
            q.put(data)
        reader_done["v"] = True

    threading.Thread(target=reader, daemon=True).start()

    pending = b""

    def smart_decode(data):
        nonlocal pending
        pending += data
        if not pending:
            return ""
        try:
            text = pending.decode("utf-8")
            pending = b""
            return text
        except UnicodeDecodeError as e:
            if e.start >= len(pending) - 3:
                head, pending = pending[:e.start], pending[e.start:]
                try:
                    return head.decode("utf-8")
                except Exception:
                    return ""
            try:
                text = pending.decode("gbk")
                pending = b""
                return text
            except Exception:
                text = pending.decode("utf-8", "replace")
                pending = b""
                return text
    buf = ""
    found = None
    t0 = time.time()
    last_beat = time.time()

    while True:
        got = False
        while True:
            try:
                data = q.get_nowait()
            except queue.Empty:
                break
            got = True
            text = smart_decode(data)
            if text:
                sys.stdout.write(text)
                sys.stdout.flush()
                buf += text
                if len(buf) > 200000:
                    buf = buf[-100000:]
        if got:
            last_beat = time.time()

        found = detector(buf)
        if found:
            break
        if not pty.isalive() and q.empty():
            break
        # pywinpty 的 isalive 有时在子进程退出后仍为 True，用 reader 线程结束兜底
        if reader_done["v"] and q.empty():
            time.sleep(0.3)
            if reader_done["v"] and q.empty():
                break
        if time.time() - last_beat >= 5:
            sys.stdout.write("\n[i] running %ds, waiting for output...\n" % int(time.time() - t0))
            sys.stdout.flush()
            last_beat = time.time()
        time.sleep(0.05)

    try:
        if pty.isalive():
            pty.terminate(force=True)
    except Exception:
        pass
    return found, buf


def append_hdic(pcr, keys):
    """把密钥追加到 auto_keys/h.dic（小写、去重）。"""
    path = os.path.join(pcr, "auto_keys", "h.dic")
    existing = set()
    ends_with_nl = True
    if os.path.exists(path):
        raw = open(path, "rb").read()
        ends_with_nl = (len(raw) == 0) or raw.endswith(b"\n") or raw.endswith(b"\r")
        for line in raw.decode("utf-8", "replace").splitlines():
            t = re.sub(r"[^0-9a-fA-F]", "", line).lower()
            if len(t) == 12:
                existing.add(t)
    added = []
    for k in keys:
        t = hex6(k).lower()
        if t not in existing:
            existing.add(t)
            added.append(t)
    if not added:
        return []
    with open(path, "a", encoding="utf-8", newline="") as f:
        if not ends_with_nl:
            f.write("\r\n")
        for t in added:
            f.write(t + "\r\n")
    return added


def kill_leftovers():
    for name in ("mfocx64.exe", "mfoc.exe", "mfcuk.exe", "libnfc_hardnested.exe"):
        try:
            subprocess.run(["taskkill", "/F", "/IM", name],
                           capture_output=True, timeout=10)
        except Exception:
            pass


def make_detector(pattern, sector_from_buf=False):
    state = {"sector": 0}

    def det(buf):
        if sector_from_buf:
            for m in re.finditer(r"验证第(\d+)扇区", buf):
                state["sector"] = int(m.group(1))
        for m in re.finditer(pattern, buf):
            if not sector_from_buf or state["sector"] >= 8:
                return (state["sector"], m.group(1).lower())
        if sector_from_buf:
            for m in re.finditer(r"Sector\s+(\d+)\s+-\s+Found\s+Key A:\s*([0-9a-fA-F]{12})", buf):
                sec = int(m.group(1))
                if sec in (8, 9):
                    return (sec, m.group(2).lower())
        return None

    return det


def main():
    ap = argparse.ArgumentParser(description="只解 S8/S9 KeyA 并异或出四把")
    ap.add_argument("--uid", help="手动指定 UID（8 位 hex）")
    ap.add_argument("--mode", choices=["dict", "dark", "hard"], default="dict",
                    help="dict=字典(默认) / dark=mfcuk爆破 / hard=HardNested")
    ap.add_argument("--target", choices=["S8", "S9"], default="S9",
                    help="hard 模式要解哪个扇区")
    ap.add_argument("--pcr", default=DEFAULT_PCR, help="PCR532 目录")
    ap.add_argument("--dry-run", action="store_true", help="只算已知密钥")
    ap.add_argument("--skip-default", action="store_true", help="mfoc 加 -C：跳过内置的十几万把默认密钥库")
    ap.add_argument("--force-hard", action="store_true", help="mfoc 加 -F：强制走 HardNested")
    ap.add_argument("--with-hist", action="store_true", help="把 auto_keys\\h.dic 也加进扫描（默认不加，省时间）")
    ap.add_argument("--mfoc32", action="store_true", help="改用 32 位 mfoc.exe（另一个工具，试试速度）")
    ap.add_argument("--baud", type=int, default=0, help="临时把 libnfc.conf 的波特率改成这个值（如 230400），结束恢复")
    args = ap.parse_args()

    pcr = args.pcr
    env = dict(os.environ)
    env["LIBNFC_CONF"] = os.path.join(pcr, "libnfc.conf")

    conf_path = os.path.join(pcr, "libnfc.conf")
    conf_backup = None
    if args.baud:
        try:
            conf_backup = open(conf_path, encoding="utf-8", errors="replace").read()
            new_conf = re.sub(r"(pn532_uart:[^:]+:)\d+", r"\g<1>%d" % args.baud, conf_backup)
            open(conf_path, "w", encoding="utf-8").write(new_conf)
            print("[i] 临时把 libnfc.conf 波特率改成 %d" % args.baud)
        except Exception as e:
            print("[!] 改 libnfc.conf 失败: %s" % e)
            conf_backup = None

    uid_hex = args.uid or read_uid(pcr)
    if not uid_hex:
        uid_hex = input("没读到卡，手动输入 UID（8 位 hex）: ").strip()
    uid_hex = re.sub(r"[^0-9a-fA-F]", "", uid_hex)
    if len(uid_hex) != 8:
        print("[!] UID 必须是 8 位十六进制")
        return 2
    uid = bytes.fromhex(uid_hex)

    k1, s4a, s4b = derive_keys(uid)
    print("")
    print("UID: %s   模式: %s" % (spaced(uid), args.mode))
    print("已知: S1 %s | S4A %s | S4B %s" % (hex6(k1), hex6(s4a), hex6(s4b)))

    if args.dry_run:
        print("\n[DryRun] 只算已知密钥")
        return 0

    found = None

    if args.mode == "dict":
        exe_name = "mfoc.exe" if args.mfoc32 else "mfocx64.exe"
        exe = os.path.join(pcr, "nfc-bin", exe_name)
        hdic = os.path.join(pcr, "auto_keys", "h.dic")
        mfoc_args = ["-k", hex6(k1), "-k", hex6(s4a), "-k", hex6(s4b)]
        if args.skip_default:
            mfoc_args += ["-C", "1"]   # 这个 64 位版的 -C 要带参数，否则会吃掉后面的 -O
        if args.force_hard:
            mfoc_args.append("-F")
        if args.with_hist and os.path.exists(hdic):
            mfoc_args += ["-f", hdic]
        mfoc_args += ["-O", os.path.join(pcr, "out.mfd")]
        print("\n[*] 跑字典: mfocx64 %s" % " ".join(mfoc_args))
        print("    实时输出；第 8/9 扇区第一个 KeyA 出来就停（mfoc 固定先扫 S8，拿到任意一把即可推出四把）")
        print("    ---- mfoc 输出开始 ----")
        det = make_detector(r"Found Key:\s*A\s*\[([0-9a-fA-F]{12})\]", sector_from_buf=True)
        found, buf = stream_pty(exe, mfoc_args, pcr, env, det)

    elif args.mode == "dark":
        exe = os.path.join(pcr, "nfc-bin", "mfcuk.exe")
        mfcuk_args = ["-C", "-R", "8:A", "-v", "2", "-w", "6", "-s", "250", "-S", "250"]
        print("\n[*] 爆破 S8 KeyA: mfcuk -C -R 8:A")
        sys.stdout.flush()
        det = make_detector(r"recovered KEY\s*:\s*\[([0-9a-fA-F]{12})\]")
        found, buf = stream_pty(exe, mfcuk_args, pcr, env, det)

    else:
        block = "32" if args.target == "S8" else "36"
        exe = os.path.join(pcr, "nfc-bin", "libnfc_hardnested.exe")
        hn_args = [hex6(k1), "4", "A", block, "A"]
        print("\n[*] HardNested %s KeyA（块 %s）" % (args.target, block))
        sys.stdout.flush()
        det = make_detector(r"Key\s*=\s*\[([0-9a-fA-F]{12})\]")
        found, buf = stream_pty(exe, hn_args, pcr, env, det)

    kill_leftovers()

    if not found or not found[1]:
        print("\n[!] 没解出密钥")
        print("  - 字典没命中: 换 --mode dark 或 --mode hard")
        if conf_backup is not None:
            try:
                open(conf_path, "w", encoding="utf-8").write(conf_backup)
                print("[i] 已恢复 libnfc.conf")
            except Exception:
                pass
        return 1

    sector, key_hex = found
    print("\n[+] 第 %d 扇区 KeyA = %s，已停止" % (sector, key_hex))

    kb = bytes.fromhex(key_hex)
    s8a = xor6(kb, T1) if sector == 9 else kb
    s8b = xor6(s8a, T2)
    s9a = xor6(s8a, T1)
    s9b = xor6(s9a, T2)

    print("")
    print("================ 结果 ================")
    print("UID     : %s" % spaced(uid))
    print("S8 KeyA : %s" % spaced(s8a))
    print("S8 KeyB : %s" % spaced(s8b))
    print("S9 KeyA : %s" % spaced(s9a))
    print("S9 KeyB : %s" % spaced(s9b))
    print("S8A hex : %s" % hex6(s8a))
    print("======================================")

    added = append_hdic(pcr, [k1, s4a, s4b, s8a, s8b, s9a, s9b])
    if added:
        print("\n[+] 已写入 h.dic: %s" % ", ".join(added))
    else:
        print("\n[+] h.dic 里已有这些密钥，未重复写入")
    if conf_backup is not None:
        try:
            open(conf_path, "w", encoding="utf-8").write(conf_backup)
            print("[i] 已恢复 libnfc.conf")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
