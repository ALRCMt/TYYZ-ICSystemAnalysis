# -*- coding: utf-8 -*-
"""
crack_s89.py —— 只解 S8/S9 的一把 KeyA，再异或出四把。

流程:
  1. nfc-list 读 UID（或 --uid 指定）
  2. UID 推导 S1-3 / S4 密钥
  3. 用 ConPTY 跑 mfocx64（默认模式：-x 3；不喂 h.dic），一旦第 8/9 扇区解出 KeyA 就杀掉进程
  4. 用固定异或关系算出 S8A/S8B/S9A/S9B
  5. 把 S1-3 / S4 / S8 / S9 的全部密钥追加进 auto_keys\\h.dic（小写、自动去重）
  6. 默认用这些密钥重新读卡，把完整 dump 保存为当前目录的 <UID>.dump

用法:
  python crack_s89.py                    # 默认：64 位 mfocx64 + -x 3（不喂 h.dic）
  python crack_s89.py --uid 3DE6F4C1
  python crack_s89.py --with-hist        # 同时给 mfoc 喂 auto_keys/h.dic 历史密钥
  python crack_s89.py --dry-run          # 只算已知密钥
  python crack_s89.py --no-dump          # 不自动保存 dump
  python crack_s89.py --dump-dir dumps   # 指定 dump 目录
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
DEFAULT_PCR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PCR-mini")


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


def dump_card(pcr, env, uid_hex, known_keys, out_dir, timeout=60):
    """用已经解出的密钥重新读卡，把完整 dump 写到 out_dir 下的 <UID>.dump。"""
    exe = os.path.join(pcr, "nfc-bin", "mfocx64.exe")
    if not os.path.exists(exe):
        return None, "找不到 %s" % exe
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        return None, "建目录失败: %s" % e
    final_path = os.path.join(out_dir, "%s.dump" % uid_hex.upper())
    tmp_path = final_path + ".tmp"
    try:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    except OSError:
        pass

    args = ["-x", "3"]
    for k in known_keys:
        args += ["-k", hex6(k)]
    args += ["-O", tmp_path]
    print("\n[*] 重新读卡生成完整 dump: %s" % final_path)
    out, rc = run_console([exe] + args, pcr, env, timeout=timeout)
    if not os.path.exists(tmp_path):
        return None, "mfoc 没有生成 dump（exit=%s）\n%s" % (rc, (out or "")[-1200:])
    try:
        data = open(tmp_path, "rb").read()
    except OSError as e:
        return None, "读 dump 失败: %s" % e
    if len(data) < 1024 or len(data) % 16 != 0:
        try: os.remove(tmp_path)
        except OSError: pass
        return None, "dump 大小异常: %d 字节" % len(data)
    if data[:4].lower() != bytes.fromhex(uid_hex).lower():
        try: os.remove(tmp_path)
        except OSError: pass
        return None, "dump UID 不匹配: %s" % data[:4].hex().upper()
    try:
        os.replace(tmp_path, final_path)
    except OSError as e:
        return None, "改名失败: %s" % e
    return final_path, None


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
    for name in ("mfocx64.exe",):
        try:
            subprocess.run(["taskkill", "/F", "/IM", name],
                           capture_output=True, timeout=10)
        except Exception:
            pass


def make_dict_detector():
    state = {"sector": 0, "summ": {}}

    def det(buf):
        for m in re.finditer(r"验证第(\d+)扇区", buf):
            state["sector"] = int(m.group(1))
        for m in re.finditer(r"sector:\s*(\d+),\s*type", buf, re.I):
            state["sector"] = int(m.group(1))
        for m in re.finditer(
                r"Sector\s+(\d+)\s+-\s+Found\s+Key A:\s*([0-9a-fA-F]{12})\s+Found\s+Key B:\s*([0-9a-fA-F]{12})",
                buf):
            state["summ"][int(m.group(1))] = (m.group(2).lower(), m.group(3).lower())
        phase1_done = ("Using sector 00 as an exploit sector" in buf
                       or "Auth with all sectors succeeded" in buf
                       or "We have all sectors encrypted with the default keys" in buf
                       or "Please first detect a key and add it to the historical key" in buf)
        if phase1_done and (8 in state["summ"] or 9 in state["summ"]):
            return ("summary", dict(state["summ"]))
        for m in re.finditer(r"Found Key:\s*A\s*\[([0-9a-fA-F]{12})\]", buf):
            if state["sector"] >= 8:
                return ("dict", state["sector"], m.group(1).lower())
        return None

    return det


def main():
    ap = argparse.ArgumentParser(description="只解 S8/S9 KeyA 并异或出四把")
    ap.add_argument("--uid", help="手动指定 UID（8 位 hex）")
    ap.add_argument("--with-hist", action="store_true", help="把 auto_keys\\h.dic 的历史密钥也传给 mfoc（默认不扫描）")
    ap.add_argument("--dry-run", action="store_true", help="只算已知密钥")
    ap.add_argument("--no-dump", action="store_true", help="解出密钥后不自动重新读卡保存 dump")
    ap.add_argument("--dump-dir", default=None, help="dump 保存目录（默认当前目录）")
    args = ap.parse_args()

    pcr = DEFAULT_PCR
    if not os.path.isdir(pcr):
        print("[!] 找不到本地运行集: %s" % pcr)
        return 2
    if not os.path.exists(os.path.join(pcr, "nfc-bin", "mfocx64.exe")):
        print("[!] 缺少 mfocx64.exe: %s" % os.path.join(pcr, "nfc-bin", "mfocx64.exe"))
        return 2
    if not os.path.exists(os.path.join(pcr, "PN532CardReader.pdb")):
        print("[!] 缺少标记文件: %s（缺少它 mfocx64 会静默退出）" % os.path.join(pcr, "PN532CardReader.pdb"))
        return 2
    env = dict(os.environ)
    # 这个 PCR 版本实际读的是 config/libnfc.conf；根目录那份只作兼容
    conf_path = os.path.join(pcr, "config", "libnfc.conf")
    if not os.path.exists(conf_path):
        conf_path = os.path.join(pcr, "libnfc.conf")
    env["LIBNFC_CONF"] = conf_path

    card_uid = None if args.dry_run else read_uid(pcr)
    if args.uid:
        uid_hex = args.uid
        if card_uid and card_uid.lower() != uid_hex.lower():
            print("[!] 注意：读卡器上这张卡的 UID 是 %s，和你指定的 %s 不一致，改用实际卡上的 UID"
                  % (card_uid, uid_hex))
            uid_hex = card_uid
    else:
        uid_hex = card_uid
    if not uid_hex:
        try:
            uid_hex = input("没读到卡，手动输入 UID（8 位 hex）: ").strip()
        except EOFError:
            print("[!] 没读到卡，也没有可输入的 UID")
            return 2
    uid_hex = re.sub(r"[^0-9a-fA-F]", "", uid_hex)
    if len(uid_hex) != 8:
        print("[!] UID 必须是 8 位十六进制")
        return 2
    uid = bytes.fromhex(uid_hex)

    k1, s4a, s4b = derive_keys(uid)
    print("")
    print("UID: %s   模式: 默认" % spaced(uid))
    print("已知: S1 %s | S4A %s | S4B %s" % (hex6(k1), hex6(s4a), hex6(s4b)))

    if args.dry_run:
        print("\n[DryRun] 只算已知密钥")
        return 0

    exe_name = "mfocx64.exe"
    exe = os.path.join(pcr, "nfc-bin", exe_name)
    mfoc_args = ["-x", "3"]
    mfoc_args += ["-k", hex6(k1), "-k", hex6(s4a), "-k", hex6(s4b)]
    if args.with_hist:
        hdic = os.path.join(pcr, "auto_keys", "h.dic")
        try:
            with open(hdic, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    k = line.strip()
                    if re.fullmatch(r"[0-9a-fA-F]{12}", k):
                        mfoc_args += ["-k", k]
        except OSError:
            pass
    mfoc_args += ["-O", os.path.join(pcr, "out.mfd")]

    print("\n[*] 跑默认模式: %s %s" % (exe_name, " ".join(mfoc_args)))
    print("    流程：默认/已知密钥认证 → nested → 失败后退回 already broken keys 候选库扫描")
    print("    实时输出；第 8/9 扇区第一个 KeyA 出来就停")
    print("    ---- mfoc 输出开始 ----")
    found, buf = stream_pty(exe, mfoc_args, pcr, env, make_dict_detector())
    kill_leftovers()

    if not found or not found[1]:
        print("\n[!] 没解出密钥")
        return 1

    if found[0] == "summary":
        keys = found[1]
        def pick(sec):
            v = keys.get(sec)
            return (bytes.fromhex(v[0]), bytes.fromhex(v[1])) if v else (None, None)
        a8, b8 = pick(8)
        a9, b9 = pick(9)
        s8a = a8 or (xor6(a9, T1) if a9 else None)
        s9a = a9 or (xor6(s8a, T1) if s8a else None)
        s8b = b8 or (xor6(s8a, T2) if s8a else None)
        s9b = b9 or (xor6(s9a, T2) if s9a else None)
        if not (s8a and s8b and s9a and s9b):
            print("\n[!] 第一阶段只拿到部分密钥，信息不足")
            return 1
        blank = all(x == b"\xff" * 6 for x in (s8a, s8b, s9a, s9b))
        print("\n[+] 第一阶段就找到了 S8/S9 密钥（不需要破解）%s" % ("——这是空白/未加密卡，全部是 FF" if blank else ""))
    else:
        sector, key_hex = found[1], found[2]
        print("\n[+] 第 %d 扇区 KeyA = %s，已停止" % (sector, key_hex))
        kb = bytes.fromhex(key_hex)
        s8a = xor6(kb, T1) if sector == 9 else kb
        s8b = xor6(s8a, T2)
        s9a = xor6(s8a, T1)
        s9b = xor6(s9a, T2)

    print("")
    print("================ 结果 ================")
    print("UID     : %s" % spaced(uid))
    print("S8 KeyA : %s" % hex6(s8a))
    print("S8 KeyB : %s" % hex6(s8b))
    print("S9 KeyA : %s" % hex6(s9a))
    print("S9 KeyB : %s" % hex6(s9b))
    print("======================================")

    added = append_hdic(pcr, [k1, s4a, s4b, s8a, s8b, s9a, s9b])
    if added:
        print("\n[+] 已写入 h.dic: %s" % ", ".join(added))
    else:
        print("\n[+] h.dic 里已有这些密钥，未重复写入")

    if not args.no_dump:
        dump_dir = os.path.abspath(args.dump_dir) if args.dump_dir else os.getcwd()
        dump_path, dump_err = dump_card(
            pcr, env, uid_hex, [k1, s4a, s4b, s8a, s8b, s9a, s9b], dump_dir
        )
        if dump_path:
            print("[+] dump 已保存: %s" % dump_path)
        else:
            print("[!] dump 保存失败: %s" % dump_err)

    return 0


if __name__ == "__main__":
    sys.exit(main())
