package top.tyyz2415.cardreader

import android.content.Context
import android.hardware.usb.UsbDeviceConnection
import android.hardware.usb.UsbManager
import com.hoho.android.usbserial.driver.UsbSerialDriver
import com.hoho.android.usbserial.driver.UsbSerialPort
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import kotlin.math.min

/**
 * USB OTG 外接 PN532 读卡器（CH340 / CP2102 / FTDI 等 USB 串口）。
 *
 * 协议与桌面网页 pn532.js / writer.js 一致：115200 8N1，16 字节 0x55 唤醒前导 +
 * SAMConfiguration 连续发送，然后 GetFirmwareVersion / InListPassiveTarget /
 * MIFARE 认证、读块、写块。
 *
 * 连接保持打开（connect → read/write → close），供 App 的「连接 USB 设备」使用。
 */
class UsbPn532Reader(
    private val context: Context,
    private val driver: UsbSerialDriver
) {

    private class Frame(val ack: Boolean, val cmd: Int, val data: ByteArray)
    private class FoundCard(val uid: ByteArray, val tg: Int)
    private class WriteRes(val index: Int, val ok: Boolean, val status: Int)
    private class Job(val s: Int, val keyA: ByteArray, val keyB: ByteArray, val from: String)

    private var connection: UsbDeviceConnection? = null
    private var port: UsbSerialPort? = null
    private var serial: Pn532Serial? = null
    var firmware: String = ""
        private set
    val isOpen: Boolean get() = serial != null
    val deviceName: String get() = driver.device.deviceName ?: "USB 串口"

    private inner class Pn532Serial(private val usbPort: UsbSerialPort) {
        private val buf = ArrayList<Byte>(512)

        private fun write(data: ByteArray) {
            usbPort.write(data, 1000)
        }

        private fun buildFrame(cmd: ByteArray): ByteArray {
            val len = cmd.size + 1
            val lcs = (0x100 - (len and 0xFF)) and 0xFF
            val body = byteArrayOf(0xD4.toByte()) + cmd
            var sum = 0
            for (b in body) sum = (sum + (b.toInt() and 0xFF)) and 0xFF
            val dcs = (0x100 - sum) and 0xFF
            val out = ArrayList<Byte>(7 + body.size)
            out.add(0x00); out.add(0x00); out.add(0xFF.toByte())
            out.add(len.toByte()); out.add(lcs.toByte())
            for (b in body) out.add(b)
            out.add(dcs.toByte()); out.add(0x00)
            return out.toByteArray()
        }

        private fun readMore(timeoutMs: Int): Boolean {
            val tmp = ByteArray(256)
            return try {
                val n = usbPort.read(tmp, timeoutMs)
                if (n > 0) {
                    for (i in 0 until n) buf.add(tmp[i])
                    true
                } else false
            } catch (_: Exception) {
                false
            }
        }

        fun drain(ms: Int) {
            val end = System.currentTimeMillis() + ms
            while (System.currentTimeMillis() < end) {
                if (!readMore(30)) Thread.sleep(10)
            }
            buf.clear()
        }

        private fun readFrame(deadline: Long): Frame {
            while (true) {
                var start = 0
                while (start + 2 < buf.size &&
                    !((buf[start].toInt() and 0xFF) == 0 &&
                      (buf[start + 1].toInt() and 0xFF) == 0 &&
                      (buf[start + 2].toInt() and 0xFF) == 0xFF)
                ) start++
                if (start > 0) repeat(start) { buf.removeAt(0) }

                if (buf.size >= 6) {
                    val len = buf[3].toInt() and 0xFF
                    if (len == 0 && (buf[4].toInt() and 0xFF) == 0xFF) {
                        repeat(6) { buf.removeAt(0) }
                        return Frame(true, 0, ByteArray(0))
                    }
                    if (len != 0xFF && buf.size >= 7 + len) {
                        val frame = ByteArray(7 + len) { buf[it] }
                        val lcsOk = ((frame[3].toInt() + frame[4].toInt()) and 0xFF) == 0
                        repeat(7 + len) { buf.removeAt(0) }
                        if (lcsOk) {
                            val body = frame.copyOfRange(5, 5 + len)
                            if (body.isEmpty()) continue
                            val tfi = body[0].toInt() and 0xFF
                            if (tfi != 0xD5) continue
                            val cmd = body[1].toInt() and 0xFF
                            return Frame(false, cmd, body.copyOfRange(2, body.size))
                        }
                        continue
                    }
                }

                val remain = deadline - System.currentTimeMillis()
                if (remain <= 0) throw IOException("等待 PN532 响应超时")
                readMore(min(80, remain.toInt()).coerceAtLeast(10))
            }
        }

        /**
         * 首次上电/重插：PN532 UART 处于 LowVBat，必须把 16 字节 0x55 唤醒前导
         * 与 SAMConfiguration 帧紧挨着连续写，中间不能停几十毫秒。
         */
        fun handshake(): Boolean {
            val wake = ByteArray(16)
            wake[0] = 0x55
            wake[1] = 0x55
            val combined = wake + buildFrame(byteArrayOf(0x14, 0x01))
            for (attempt in 0 until 2) {
                try {
                    write(combined)
                    val deadline = System.currentTimeMillis() + 1000
                    while (System.currentTimeMillis() < deadline) {
                        val f = readFrame(deadline)
                        if (f.ack) continue
                        if (f.cmd == 0x15) return true
                    }
                } catch (_: Exception) {
                }
                drain(80)
            }
            return false
        }

        fun cmd(cmd: ByteArray, timeoutMs: Int): ByteArray {
            write(buildFrame(cmd))
            val deadline = System.currentTimeMillis() + timeoutMs
            while (System.currentTimeMillis() < deadline) {
                val f = readFrame(deadline)
                if (f.ack) continue
                if (f.cmd == ((cmd[0].toInt() + 1) and 0xFF)) return f.data
            }
            throw IOException("PN532 命令无响应")
        }

        fun close() {
            try {
                buf.clear()
            } catch (_: Exception) {
            }
        }
    }

    // ==================== 连接 / 断开 ====================

    fun connect(): String {
        if (serial != null) return firmware
        val manager = context.getSystemService(Context.USB_SERVICE) as? UsbManager
            ?: throw IOException("系统不支持 USB Host")
        val p = driver.ports.firstOrNull() ?: throw IOException("串口设备没有可用端口")
        val conn = manager.openDevice(driver.device)
            ?: throw IOException("无法打开 USB 串口设备（可能被其他 App 占用）")
        try {
            p.open(conn)
            p.setParameters(
                115200,
                UsbSerialPort.DATABITS_8,
                UsbSerialPort.STOPBITS_1,
                UsbSerialPort.PARITY_NONE
            )
            val s = Pn532Serial(p)
            var ready = false
            // 先按桌面/libnfc 的默认姿态 DTR=false/RTS=false；不行再试 true/true
            for (sig in listOf(false to false, true to true)) {
                try {
                    p.setDTR(sig.first)
                    p.setRTS(sig.second)
                } catch (_: Exception) {
                }
                Thread.sleep(40)
                if (s.handshake()) {
                    ready = true
                    break
                }
                s.drain(80)
            }
            if (!ready) throw IOException("PN532 无响应：请确认外接读卡器已通过 OTG 连接、供电正常")
            val fw = s.cmd(byteArrayOf(0x02), 1000)
            firmware = fw.joinToString(" ") { "%02X".format(it.toInt() and 0xFF) }
            connection = conn
            port = p
            serial = s
            return firmware
        } catch (e: Exception) {
            try { p.close() } catch (_: Exception) {}
            try { conn.close() } catch (_: Exception) {}
            throw e
        }
    }

    fun close() {
        val s = serial
        val p = port
        val c = connection
        serial = null
        port = null
        connection = null
        firmware = ""
        try { s?.close() } catch (_: Exception) {}
        try { p?.close() } catch (_: Exception) {}
        try { c?.close() } catch (_: Exception) {}
    }

    // ==================== 读卡 ====================

    fun read(k8: ByteArray?, k9: ByteArray?): String {
        val pn = serial ?: return errorJson("USB 读卡器未连接，请先在读卡页连接 USB 设备")
        return try {
            val found = pollCard(pn)
                ?: return errorJson("未找到卡片：请把卡贴到外接读卡器上后再试")
            val uid = found.uid
            val tg = found.tg
            val blocks = JSONObject()
            val errors = JSONArray()
            var blockCount = 0

            fun putBlock(block: Int, data: ByteArray) {
                blocks.put(block.toString(), Keys.toHex(data))
                blockCount++
            }

            fun readTrailer(block: Int): ByteArray? = try {
                readBlock(pn, tg, block)
            } catch (_: Exception) {
                null
            }

            fun readSector(sector: Int, keyA: ByteArray, keyB: ByteArray, defAcc: ByteArray): Boolean {
                val base = sector * 4
                if (!authKey(pn, tg, base, keyA, uid, false)) {
                    errors.put("S$sector 认证失败")
                    return false
                }
                for (b in 0..2) putBlock(base + b, readBlock(pn, tg, base + b))
                val tr = readTrailer(base + 3)
                putBlock(base + 3, makeTrailer(keyA, keyB, tr, defAcc))
                return true
            }

            // Sector 0（默认 KeyA FF，含尾块）
            try {
                if (!authKey(pn, tg, 0, Keys.DEFAULT_KEY, uid, false)) throw IOException("认证失败")
                for (b in 0..2) putBlock(b, readBlock(pn, tg, b))
                val tr = readTrailer(3)
                putBlock(3, makeTrailer(Keys.DEFAULT_KEY, Keys.DEFAULT_KEY, tr,
                    byteArrayOf(0xFF.toByte(), 0x07, 0x80.toByte(), 0x69)))
            } catch (e: Exception) {
                errors.put("S0 读取失败：" + (e.message ?: ""))
            }

            // Sector 1-3：UID 推导 KeyA（=KeyB）
            val k123 = Keys.deriveS123(uid)
            for (s in 1..3) {
                try {
                    readSector(s, k123, k123, byteArrayOf(0xFF.toByte(), 0x07, 0x80.toByte(), 0x69))
                } catch (e: Exception) {
                    errors.put("S$s 读取失败：" + (e.message ?: ""))
                }
            }

            // Sector 4：水控2
            val k4 = Keys.deriveS4A(uid)
            try {
                readSector(4, k4, Keys.S4B, byteArrayOf(0x7F, 0x07, 0x88.toByte(), 0x69))
            } catch (e: Exception) {
                errors.put("S4 读取失败：" + (e.message ?: ""))
            }

            // Sector 8/9：水控1，需要手动密钥（KeyA，自动推 KeyB）
            if (k8 != null && k9 != null) {
                for ((sector, key) in listOf(8 to k8, 9 to k9)) {
                    try {
                        readSector(sector, key, Keys.xor6(key, Keys.T2),
                            byteArrayOf(0x78, 0x77, 0x88.toByte(), 0xBB.toByte()))
                    } catch (e: Exception) {
                        errors.put("S$sector 读取失败：" + (e.message ?: ""))
                    }
                }
            } else {
                errors.put("S8/S9 未提供密钥，跳过水控1")
            }

            // 空闲扇区 5–7、10–15：默认密钥 FF
            for (s in listOf(5, 6, 7, 10, 11, 12, 13, 14, 15)) {
                try {
                    if (authKey(pn, tg, s * 4, Keys.DEFAULT_KEY, uid, false)) {
                        readSector(s, Keys.DEFAULT_KEY, Keys.DEFAULT_KEY,
                            byteArrayOf(0xFF.toByte(), 0x07, 0x80.toByte(), 0x69))
                    }
                } catch (_: Exception) {
                }
            }

            val result = JSONObject()
            result.put("source", "usb")
            result.put("driver", deviceName)
            result.put("firmware", firmware)
            result.put("uid", Keys.toHex(uid))
            result.put("blocks", blocks)
            result.put("errors", errors)
            result.put("readCount", blockCount)
            result.toString()
        } catch (e: Exception) {
            errorJson(e.message ?: e.toString())
        }
    }

    // ==================== 写卡 ====================

    fun write(payloadJson: String): String {
        val pn = serial ?: return errorJson("USB 读卡器未连接，请先在读卡页连接 USB 设备")
        val logs = JSONArray()
        fun log(text: String, cls: String = "") {
            logs.put(JSONObject().put("t", text).put("c", cls))
        }
        return try {
            val payload = JSONObject(payloadJson)
            val dumpHex = payload.optString("dump", "")
            if (dumpHex.length != 2048) throw IOException("dump 长度不正确")
            val dump = hexToBytesAny(dumpHex) ?: throw IOException("dump 数据格式错误")
            fixWalletCheck(dump, 2)
            fixWalletCheck(dump, 3)
            val uid = dump.copyOfRange(0, 4)
            val uidTxt = hexSpaced(uid)
            log("写入开始 · dump UID $uidTxt")

            // 提前读一次卡，检查卡 UID 是否与 dump 一致
            try {
                val probe = pollCard(pn)
                if (probe != null) {
                    val cardUidTxt = hexSpaced(probe.uid)
                    if (cardUidTxt != uidTxt) {
                        log("提示 · 卡 UID $cardUidTxt 与 dump 不一致；先按 dump UID 推导密钥，失败后再读卡UID推导（8 9扇区就不推），再试空白卡 FF", "warn")
                    }
                } else {
                    log("提示 · 未读到卡片，请把卡放到读卡器上", "warn")
                }
            } catch (_: Exception) {
                log("提示 · 未读到卡片，请把卡放到读卡器上", "warn")
            }

            val hasW1 = dumpHasWater1(dump)
            var k8 = parseKey(payload.optString("k8", ""))
            var k9 = parseKey(payload.optString("k9", ""))
            var k8src = if (k8 != null) "读卡页" else ""
            var k9src = if (k9 != null) "读卡页" else ""
            if (k8 == null) {
                val t = keyFromTrailer(8, dump)
                if (t != null) { k8 = t; k8src = "dump 尾块" }
            }
            if (k9 == null) {
                val t = keyFromTrailer(9, dump)
                if (t != null) { k9 = t; k9src = "dump 尾块" }
            }
            if (k8 == null && k9 != null) { k8 = Keys.xor6(k9, Keys.T1); k8src = "由 S9 推导" }
            if (k9 == null && k8 != null) { k9 = Keys.xor6(k8, Keys.T1); k9src = "由 S8 推导" }
            if (k8 != null) log("密钥 · S8 " + hexSpaced(k8) + "（来源 $k8src）")
            if (k9 != null) log("密钥 · S9 " + hexSpaced(k9) + "（来源 $k9src）")
            if (k8 == null && k9 == null && hasW1) {
                log("提示 · dump 有水控1数据但缺少 S8/S9 密钥（可在读卡页填入 KeyA）", "warn")
            }

            val selected = parseSectorList(payload.optString("sectors", ""))
            val wanted = selected.filter { it != 0 }
            if (selected.contains(0)) log("提示 · Sector 0 由复选框控制，列表中的 0 已忽略", "warn")
            if (wanted.isEmpty()) throw IOException("没有可写入的扇区（0 扇区请用复选框）")

            val kFF = ByteArray(6) { 0xFF.toByte() }
            val jobs = mutableListOf<Job>()
            val missingKeys = mutableListOf<String>()
            for (s in wanted) {
                when {
                    s in 1..3 -> {
                        val k = Keys.deriveS123(uid)
                        jobs.add(Job(s, k, k, "UID 推导"))
                    }
                    s == 4 -> jobs.add(Job(4, Keys.deriveS4A(uid), Keys.S4B, "UID 推导"))
                    s == 8 -> {
                        if (k8 == null) missingKeys.add("S8")
                        else jobs.add(Job(8, k8, Keys.xor6(k8, Keys.T2), k8src.ifEmpty { "S8 密钥" }))
                    }
                    s == 9 -> {
                        if (k9 == null) missingKeys.add("S9")
                        else jobs.add(Job(9, k9, Keys.xor6(k9, Keys.T2), k9src.ifEmpty { "S9 密钥" }))
                    }
                    else -> jobs.add(Job(s, kFF, kFF, "KeyA=FF"))
                }
            }
            if (missingKeys.isNotEmpty()) {
                throw IOException("要写 " + missingKeys.joinToString("/") + "，但没有密钥（读卡页填写，或使用带尾块密钥的 dump）")
            }

            val noTrailer = jobs.filter { j ->
                dump.copyOfRange(j.s * 64 + 48, j.s * 64 + 64).all { it.toInt() == 0 }
            }
            if (noTrailer.isNotEmpty()) {
                val list = noTrailer.joinToString("、") { "S" + it.s }
                log("拒绝 · 缺少尾块数据：$list", "err")
                log("提示 · 请重新读卡补全尾块，或使用带尾块密钥的 dump", "warn")
                return writeError(logs, "缺少尾块数据（$list）")
            }

            log("计划 · 扇区 " + jobs.joinToString("、") { "S" + it.s })
            val writeTrailer = payload.optBoolean("writeTrailer", false)
            val writeS0 = payload.optBoolean("writeS0", false)
            if (!writeTrailer) log("选项 · 尾块 不写（只写数据块）", "warn")

            var ok = 0
            var fail = 0
            for (job in jobs) {
                val base = job.s * 4
                var keyA = job.keyA
                var keyB = job.keyB
                log("S${job.s} · 寻卡成功，认证中（${job.from}）")
                var card = ensureCard(pn)
                var tg = card.tg
                var mode = "KeyB"
                var usedBlankFF = false
                var usedCardUid = false
                var triedCardUid = false
                var authed = authKey(pn, tg, base, keyB, card.uid, true)
                if (!authed) {
                    mode = "KeyA"
                    authed = authKey(pn, tg, base, keyA, card.uid, false)
                }
                if (!authed && job.s in 1..4) {
                    // 卡 UID 与 dump 不一致时：dump UID 推导失败后，再按当前卡 UID 推导 S1–4 密钥；
                    // S8/S9 的密钥与 UID 无关，不按 UID 推导
                    try {
                        card = ensureCard(pn)
                        tg = card.tg
                        if (card.uid.size >= 4 && !sameUid4(card.uid, uid)) {
                            val fk = cardUidKeys(job.s, card.uid)
                            if (fk != null) {
                                triedCardUid = true
                                val cuTxt = hexSpaced(card.uid.copyOfRange(0, 4))
                                log("S${job.s} · 按 dump UID 推导的密钥认证失败，改用卡 UID $cuTxt 推导密钥重试", "warn")
                                keyA = fk.first
                                keyB = fk.second
                                mode = "KeyB"
                                authed = authKey(pn, tg, base, keyB, card.uid, true)
                                if (!authed) {
                                    mode = "KeyA"
                                    authed = authKey(pn, tg, base, keyA, card.uid, false)
                                }
                                usedCardUid = authed
                            }
                        }
                    } catch (_: Exception) {
                    }
                }
                if (!authed) {
                    // 空白 CUID：S1–4 出厂密钥是 FF；先按空白密钥写入，尾块再改成 dump 里的密钥
                    authed = authKey(pn, tg, base, kFF, card.uid, false)
                    mode = "KeyA"
                    usedBlankFF = authed
                    if (usedBlankFF) log("S${job.s} · 主密钥认证失败，改用空白卡默认 FF", "warn")
                }
                if (!authed) {
                    val tries = mutableListOf("KeyB", "KeyA")
                    if (triedCardUid) tries.add("卡 UID 推导")
                    tries.add("FF")
                    log("S${job.s} · 跳过：" + tries.joinToString(" / ") + " 认证失败", "err")
                    fail++
                    continue
                }
                val srcTxt = if (usedBlankFF) "（空白卡 FF）" else if (usedCardUid) "（卡 UID 推导）" else ""
                log("S${job.s} · 认证 $mode 通过$srcTxt", "ok")

                var results = writeDataBlocks(pn, tg, base, dump)
                if (results.any { !it.ok } && mode == "KeyB") {
                    log("S${job.s} · 提示：KeyB 写入被拒，改用 KeyA 重试", "warn")
                    card = ensureCard(pn)
                    tg = card.tg
                    if (authKey(pn, tg, base, keyA, card.uid, false)) {
                        mode = "KeyA"
                        log("S${job.s} · 认证 KeyA 通过", "ok")
                        results = writeDataBlocks(pn, tg, base, dump)
                    }
                }

                var sectorOk = true
                for (r in results) {
                    val b = base + r.index
                    if (r.ok) log("S${job.s} · B$b 写入成功", "ok")
                    else {
                        log("S${job.s} · B$b 写入失败 status=" + statusText(r.status), "err")
                        sectorOk = false
                    }
                }

                if (writeTrailer) {
                    // 认证成功 ≠ 有写权限：
                    // S4/S8/S9 尾块是 011（key-b），KeyA 能认证但写被拒，要换 KeyB；
                    // 空白 CUID 尾块密钥仍是 FF，再回退 FF KeyA。
                    val trailerData = dump.copyOfRange((base + 3) * 16, (base + 3) * 16 + 16)
                    val candidates = listOf(
                        Triple(keyA, false, "KeyA"),
                        Triple(keyB, true, "KeyB"),
                        Triple(kFF, false, "空白卡 FF")
                    )
                    var trailerDone = false
                    var lastAuth = false
                    var lastStatus = -1
                    try {
                        for ((key, keyB, label) in candidates) {
                            val c = ensureCard(pn)       // 每次尝试前重新寻卡：被拒后卡会回到空闲态
                            val t = c.tg
                            if (!authKey(pn, t, base + 3, key, c.uid, keyB)) continue
                            lastAuth = true
                            val r = writeBlock(pn, t, base + 3, trailerData)
                            if (r.ok) {
                                trailerDone = true
                                log("S${job.s} · 尾块 B${base + 3} 写入成功（$label）", "ok")
                                break
                            }
                            lastStatus = r.status
                            if (label == "KeyA") log("S${job.s} · 尾块 KeyA 写入被拒，改用 KeyB 重试", "warn")
                            else if (label == "KeyB") log("S${job.s} · 尾块 KeyB 写入被拒，尝试空白卡默认 FF", "warn")
                        }
                        if (!trailerDone) {
                            if (lastAuth) log("S${job.s} · 尾块 B${base + 3} 写入失败 status=" + statusText(lastStatus) + "（KeyA/KeyB/FF 均被拒，可能访问位锁定）", "warn")
                            else log("S${job.s} · 尾块 B${base + 3} 认证失败（KeyA/KeyB/FF），跳过", "warn")
                        }
                    } catch (e: Exception) {
                        log("S${job.s} · 尾块 B${base + 3} 写入异常：" + (e.message ?: ""), "warn")
                    }
                }

                if (sectorOk) ok++ else fail++
            }

            if (writeS0) {
                log("Sector 0 · 认证中（KeyA=FF）")
                val card = ensureCard(pn)
                val tg = card.tg
                val authOk = authKey(pn, tg, 0, kFF, card.uid, false) ||
                    authKey(pn, tg, 0, kFF, card.uid, true)
                if (!authOk) {
                    log("Sector 0 · 跳过：认证失败（非 CUID 卡？）", "err")
                } else {
                    val r = writeBlock(pn, tg, 0, dump.copyOfRange(0, 16))
                    if (r.ok) log("Sector 0 · B0（UID）写入成功", "ok")
                    else log("Sector 0 · B0（UID）写入失败 status=" + statusText(r.status), "err")
                }
            }

            val message = "结果 · 成功 $ok 个扇区，失败 $fail"
            writeResult(logs, ok, fail, message)
        } catch (e: Exception) {
            writeError(logs, e.message ?: e.toString())
        }
    }

    // ==================== PN532 / MIFARE 辅助 ====================

    private fun pollCard(pn: Pn532Serial): FoundCard? {
        for (i in 0 until 10) {
            try {
                val d = pn.cmd(byteArrayOf(0x4A, 0x01, 0x00), 700)
                if (d.isNotEmpty() && (d[0].toInt() and 0xFF) > 0 && d.size >= 6) {
                    val uidLen = d[5].toInt() and 0xFF
                    if (uidLen in 1..10 && d.size >= 6 + uidLen) {
                        return FoundCard(d.copyOfRange(6, 6 + uidLen), d[1].toInt() and 0xFF)
                    }
                }
            } catch (_: Exception) {
            }
            try {
                Thread.sleep(250)
            } catch (_: InterruptedException) {
                break
            }
        }
        return null
    }

    private fun ensureCard(pn: Pn532Serial): FoundCard =
        pollCard(pn) ?: throw IOException("未找到卡片：请把卡放到外接读卡器上")

    private fun sameUid4(a: ByteArray, b: ByteArray): Boolean {
        if (a.size < 4 || b.size < 4) return false
        for (i in 0 until 4) if (a[i] != b[i]) return false
        return true
    }

    /** UID 不一致时的二级密钥：仅 S1–4 可按当前卡 UID 推导；S8/S9 密钥与 UID 无关，不推 */
    private fun cardUidKeys(sector: Int, cardUid: ByteArray): Pair<ByteArray, ByteArray>? {
        if (cardUid.size < 4) return null
        val u = cardUid.copyOfRange(0, 4)
        return when (sector) {
            in 1..3 -> {
                val k = Keys.deriveS123(u)
                Pair(k, k)
            }
            4 -> Pair(Keys.deriveS4A(u), Keys.S4B)
            else -> null
        }
    }

    private fun authKey(
        pn: Pn532Serial, tg: Int, block: Int, key: ByteArray, uid: ByteArray, keyB: Boolean
    ): Boolean {
        return try {
            val cmd = byteArrayOf(0x40, tg.toByte(), (if (keyB) 0x61 else 0x60).toByte(), block.toByte()) +
                key + uid
            val r = pn.cmd(cmd, 2500)
            r.isNotEmpty() && (r[0].toInt() and 0xFF) == 0
        } catch (_: Exception) {
            false
        }
    }

    private fun readBlock(pn: Pn532Serial, tg: Int, block: Int): ByteArray {
        val r = pn.cmd(byteArrayOf(0x40, tg.toByte(), 0x30, block.toByte()), 2500)
        if (r.isEmpty() || (r[0].toInt() and 0xFF) != 0 || r.size < 17) {
            throw IOException("读块 $block 失败")
        }
        return r.copyOfRange(1, 17)
    }

    private fun writeBlock(pn: Pn532Serial, tg: Int, block: Int, data: ByteArray): WriteRes {
        val r = try {
            pn.cmd(byteArrayOf(0x40, tg.toByte(), 0xA0.toByte(), block.toByte()) + data, 2500)
        } catch (_: Exception) {
            ByteArray(0)
        }
        val status = if (r.isNotEmpty()) r[0].toInt() and 0xFF else -1
        return WriteRes(block, status == 0, status)
    }

    private fun writeDataBlocks(pn: Pn532Serial, tg: Int, base: Int, dump: ByteArray): List<WriteRes> {
        val out = ArrayList<WriteRes>(3)
        for (b in 0..2) {
            val data = dump.copyOfRange((base + b) * 16, (base + b) * 16 + 16)
            val r = writeBlock(pn, tg, base + b, data)
            out.add(WriteRes(b, r.ok, r.status))
        }
        return out
    }

    private fun makeTrailer(keyA: ByteArray, keyB: ByteArray, tr: ByteArray?, defAcc: ByteArray): ByteArray {
        val acc = if (tr != null && tr.size == 16 &&
            !(tr[6].toInt() == 0 && tr[7].toInt() == 0 && tr[8].toInt() == 0)
        ) {
            tr.copyOfRange(6, 10)
        } else {
            defAcc
        }
        return keyA + acc + keyB
    }

    private fun statusText(status: Int): String =
        if (status >= 0) "0x" + status.toString(16).toUpperCase() else "异常"

    private fun fixWalletCheck(d: ByteArray, sector: Int) {
        val o = sector * 64
        var x = 0
        for (i in 0 until 16) x = x xor (d[o + i].toInt() and 0xFF)
        for (i in 0 until 16) x = x xor (d[o + 16 + i].toInt() and 0xFF)
        for (i in 0 until 9) x = x xor (d[o + 32 + i].toInt() and 0xFF)
        d[o + 32 + 9] = x.toByte()
    }

    private fun dumpHasWater1(dump: ByteArray): Boolean {
        val o = 9 * 64 + 16
        return (dump[o].toInt() and 0xFF) == 0x10 &&
            (dump[o + 1].toInt() and 0xFF) == 0xAC &&
            (dump[o + 2].toInt() and 0xFF) == 0x0C &&
            (dump[o + 3].toInt() and 0xFF) == 0xAF
    }

    private fun keyFromTrailer(sector: Int, dump: ByteArray): ByteArray? {
        val off = sector * 64 + 48
        val k = dump.copyOfRange(off, off + 6)
        if (k.all { it.toInt() == 0 } || k.all { (it.toInt() and 0xFF) == 0xFF }) return null
        return k
    }

    private fun parseSectorList(text: String): List<Int> {
        val parts = text.split(Regex("[,，\\s]+")).filter { it.isNotEmpty() }
        if (parts.isEmpty()) throw IOException("请填写要写入的扇区")
        val set = sortedSetOf<Int>()
        val re = Regex("^(\\d+)(?:-(\\d+))?$")
        for (part in parts) {
            val m = re.matchEntire(part) ?: throw IOException("扇区格式应为 1,2,3 或 1-4")
            var a = m.groupValues[1].toInt()
            var b = if (m.groupValues[2].isNotEmpty()) m.groupValues[2].toInt() else a
            if (a > b) { val t = a; a = b; b = t }
            for (s in a..b) {
                if (s !in 0..15) throw IOException("扇区号必须在 0-15")
                set.add(s)
            }
        }
        return set.toList()
    }

    private fun parseKey(hex: String): ByteArray? {
        if (hex.length != 12) return null
        return try {
            ByteArray(6) { i -> hex.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        } catch (_: NumberFormatException) {
            null
        }
    }

    private fun hexToBytesAny(hex: String): ByteArray? {
        if (hex.length % 2 != 0) return null
        return try {
            ByteArray(hex.length / 2) { i -> hex.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        } catch (_: NumberFormatException) {
            null
        }
    }

    private fun hexSpaced(data: ByteArray): String =
        data.joinToString(" ") { "%02X".format(it.toInt() and 0xFF) }

    private fun writeResult(logs: JSONArray, ok: Int, fail: Int, message: String): String {
        val o = JSONObject()
        o.put("logs", logs)
        o.put("ok", ok)
        o.put("fail", fail)
        o.put("message", message)
        return o.toString()
    }

    private fun writeError(logs: JSONArray, message: String): String {
        val o = JSONObject()
        o.put("logs", logs)
        o.put("error", message)
        return o.toString()
    }

    private fun errorJson(message: String): String {
        val o = JSONObject()
        o.put("error", message)
        return o.toString()
    }
}
