package top.tyyz2415.cardreader

import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.hardware.usb.UsbManager
import android.net.Uri
import android.nfc.NfcAdapter
import android.nfc.Tag
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import com.hoho.android.usbserial.driver.UsbSerialDriver
import com.hoho.android.usbserial.driver.UsbSerialProber
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException

/**
 * 只读/读写混合版安卓壳：WebView 加载 assets/index.html（来自仓库 web/index.html）。
 *
 * 读卡通道：
 *  - 手机自带 NFC（部分机型支持 MIFARE Classic，只读）
 *  - USB OTG 外接 PN532 读卡器（CH340 / CP2102 / FTDI 等 USB 串口，可读可写）
 *
 * App 页面里只保留这两个入口；桌面网页的 Web Serial 按钮在 App 模式隐藏。
 */
class MainActivity : Activity() {

    companion object {
        private const val ACTION_USB_PERMISSION = "top.tyyz2415.cardreader.USB_PERMISSION"
        private const val FILE_CHOOSER_REQUEST = 1001
        private const val SAVE_DOCUMENT_REQUEST = 1002
    }

    private lateinit var webView: WebView
    private var nfcAdapter: NfcAdapter? = null
    private var lastK8: ByteArray? = null
    private var lastK9: ByteArray? = null
    private var reading = false
    private var fileChooserCallback: ValueCallback<Array<Uri>>? = null
    private var pageReady = false
    private var pendingDump: Pair<String, String>? = null
    private var pendingSaveDoc: Pair<String, ByteArray>? = null

    @Volatile private var usbConnected = false
    @Volatile private var usbBusy = false
    private var usbDevice: UsbPn532Reader? = null
    private var usbReceiverRegistered = false
    private var pendingUsbPermission: ((Boolean) -> Unit)? = null

    private val usbPermissionReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action != ACTION_USB_PERMISSION) return
            val granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false)
            val cb = pendingUsbPermission
            pendingUsbPermission = null
            cb?.invoke(granted)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        nfcAdapter = NfcAdapter.getDefaultAdapter(this)
        registerUsbReceiver()

        try {
            window.statusBarColor = 0xFF07090B.toInt()
            window.navigationBarColor = 0xFF090C0E.toInt()
            window.decorView.systemUiVisibility = 0
        } catch (_: Exception) {
        }

        webView = WebView(this)
        webView.setBackgroundColor(0xFF0A0C0E.toInt())
        webView.overScrollMode = View.OVER_SCROLL_NEVER
        webView.settings.apply {
            javaScriptEnabled = true
            allowFileAccess = true
            domStorageEnabled = true
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
        }
        webView.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                pageReady = true
                flushPendingDump()
            }
        }
        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>,
                fileChooserParams: FileChooserParams?
            ): Boolean {
                fileChooserCallback?.onReceiveValue(null)
                fileChooserCallback = filePathCallback
                val intent = try {
                    fileChooserParams?.createIntent()
                } catch (_: Exception) {
                    null
                } ?: Intent(Intent.ACTION_GET_CONTENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                }
                return try {
                    startActivityForResult(Intent.createChooser(intent, "选择 dump 文件"), FILE_CHOOSER_REQUEST)
                    true
                } catch (_: Exception) {
                    fileChooserCallback?.onReceiveValue(null)
                    fileChooserCallback = null
                    false
                }
            }
        }
        webView.addJavascriptInterface(Bridge(), "AndroidNfc")
        webView.addJavascriptInterface(UsbBridge(), "AndroidUsb")
        webView.addJavascriptInterface(FileBridge(), "AndroidFile")
        webView.loadUrl("file:///android_asset/index.html")
        setContentView(webView)
        handleOpenIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleOpenIntent(intent)
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == SAVE_DOCUMENT_REQUEST) {
            val pending = pendingSaveDoc
            pendingSaveDoc = null
            if (pending == null) return
            val name = pending.first
            val bytes = pending.second
            val uri = data?.data
            if (resultCode != RESULT_OK || uri == null) {
                webView.evaluateJavascript("window.onPhoneFileSaveCancelled && window.onPhoneFileSaveCancelled()", null)
                return
            }
            Thread {
                try {
                    val out = contentResolver.openOutputStream(uri)
                        ?: throw IOException("无法打开输出文件")
                    out.use { it.write(bytes) }
                    runOnUiThread {
                        Toast.makeText(this, "已保存：$name", Toast.LENGTH_SHORT).show()
                        webView.evaluateJavascript(
                            "window.onPhoneFileSaved && window.onPhoneFileSaved(" + JSONObject.quote(name) + ")",
                            null
                        )
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        val msg = e.message ?: e.toString()
                        Toast.makeText(this, "保存失败：$msg", Toast.LENGTH_LONG).show()
                        webView.evaluateJavascript(
                            "window.onPhoneFileSaveError && window.onPhoneFileSaveError(" + JSONObject.quote(msg) + ")",
                            null
                        )
                    }
                }
            }.start()
            return
        }
        if (requestCode == FILE_CHOOSER_REQUEST) {
            val cb = fileChooserCallback
            fileChooserCallback = null
            if (cb == null) return
            if (resultCode == RESULT_OK && data != null) {
                cb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data))
            } else {
                cb.onReceiveValue(null)
            }
        }
    }

    private fun handleOpenIntent(intent: Intent?) {
        if (intent?.action != Intent.ACTION_VIEW) return
        val uri = intent.data ?: return
        Thread {
            try {
                val bytes = contentResolver.openInputStream(uri)?.use { it.readBytes() }
                    ?: throw IOException("无法读取文件")
                if (bytes.size < 1024) {
                    runOnUiThread {
                        Toast.makeText(this, "不是有效的 dump：需要至少 1024 字节", Toast.LENGTH_LONG).show()
                    }
                    return@Thread
                }
                val hex = bytes.copyOfRange(0, 1024).joinToString("") { "%02X".format(it.toInt() and 0xFF) }
                pendingDump = queryFileName(uri) to hex
                runOnUiThread { flushPendingDump() }
            } catch (e: Exception) {
                runOnUiThread {
                    Toast.makeText(this, "打开失败：" + (e.message ?: e.toString()), Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    private fun queryFileName(uri: Uri): String {
        try {
            contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) {
                    val idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    if (idx >= 0) {
                        val n = c.getString(idx)
                        if (!n.isNullOrBlank()) return n
                    }
                }
            }
        } catch (_: Exception) {
        }
        return uri.lastPathSegment?.substringAfterLast('/')?.takeIf { it.isNotBlank() } ?: "dump.dump"
    }

    private fun flushPendingDump() {
        if (!pageReady) return
        val p = pendingDump ?: return
        pendingDump = null
        val js = "window.onPhoneDumpOpened && window.onPhoneDumpOpened(" +
            JSONObject.quote(p.first) + "," + JSONObject.quote(p.second) + ")"
        webView.evaluateJavascript(js, null)
    }

    /** 系统「另存为」：把 WebView 传来的 hex 数据保存为 dump 文件 */
    private fun beginSaveDump(name: String, hex: String) {
        if (pendingSaveDoc != null) {
            Toast.makeText(this, "正在保存上一个文件，请稍候", Toast.LENGTH_SHORT).show()
            return
        }
        val bytes = hexToBytesAny(hex)
        if (bytes == null || bytes.isEmpty()) {
            val msg = "没有可保存的数据"
            Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
            webView.evaluateJavascript(
                "window.onPhoneFileSaveError && window.onPhoneFileSaveError(" + JSONObject.quote(msg) + ")",
                null
            )
            return
        }
        val safeName = sanitizeDumpName(name)
        val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "application/octet-stream"
            putExtra(Intent.EXTRA_TITLE, safeName)
        }
        pendingSaveDoc = safeName to bytes
        try {
            startActivityForResult(intent, SAVE_DOCUMENT_REQUEST)
        } catch (e: Exception) {
            pendingSaveDoc = null
            val msg = "无法打开保存对话框：" + (e.message ?: e.toString())
            Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
            webView.evaluateJavascript(
                "window.onPhoneFileSaveError && window.onPhoneFileSaveError(" + JSONObject.quote(msg) + ")",
                null
            )
        }
    }

    private fun sanitizeDumpName(name: String): String {
        var s = name.trim().replace(Regex("[/\\\\:*?\"<>|]"), "_")
        if (s.isEmpty()) s = "dump.dump"
        if (!s.endsWith(".dump", ignoreCase = true) && !s.endsWith(".bin", ignoreCase = true)) s += ".dump"
        return s
    }

    private fun hexToBytesAny(hex: String): ByteArray? {
        val s = hex.trim()
        if (s.isEmpty() || s.length % 2 != 0) return null
        return try {
            ByteArray(s.length / 2) { i -> s.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        } catch (_: NumberFormatException) {
            null
        }
    }

    override fun onResume() {
        super.onResume()
        try {
            nfcAdapter?.enableReaderMode(
                this,
                { tag -> onTagDiscovered(tag) },
                NfcAdapter.FLAG_READER_NFC_A or
                    NfcAdapter.FLAG_READER_NFC_B or
                    NfcAdapter.FLAG_READER_SKIP_NDEF_CHECK or
                    NfcAdapter.FLAG_READER_NO_PLATFORM_SOUNDS,
                null
            )
        } catch (_: Exception) {
        }
    }

    override fun onPause() {
        super.onPause()
        try {
            nfcAdapter?.disableReaderMode(this)
        } catch (_: Exception) {
        }
    }

    override fun onDestroy() {
        pendingUsbPermission = null
        pendingSaveDoc = null
        try {
            fileChooserCallback?.onReceiveValue(null)
        } catch (_: Exception) {
        }
        fileChooserCallback = null
        closeUsb()
        if (usbReceiverRegistered) {
            try {
                unregisterReceiver(usbPermissionReceiver)
            } catch (_: Exception) {
            }
            usbReceiverRegistered = false
        }
        super.onDestroy()
    }

    private fun registerUsbReceiver() {
        try {
            val filter = IntentFilter(ACTION_USB_PERMISSION)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                registerReceiver(usbPermissionReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                registerReceiver(usbPermissionReceiver, filter)
            }
            usbReceiverRegistered = true
        } catch (_: Exception) {
        }
    }

    private fun onTagDiscovered(tag: Tag) {
        if (reading || usbBusy) return
        reading = true
        val k8 = lastK8
        val k9 = lastK9
        Thread {
            val json = try {
                NfcReader().read(tag, k8, k9)
            } catch (e: Exception) {
                errorJson("读卡失败：" + (e.message ?: e.toString()))
            }
            runOnUiThread {
                reading = false
                val quoted = JSONObject.quote(json)
                webView.evaluateJavascript(
                    "window.onAndroidNfcResult && window.onAndroidNfcResult($quoted)",
                    null
                )
            }
        }.start()
    }

    private fun errorJson(message: String): String {
        val o = JSONObject()
        o.put("error", message)
        return o.toString()
    }

    private fun writeErrorJson(message: String): String {
        val o = JSONObject()
        o.put("error", message)
        o.put("logs", JSONArray())
        return o.toString()
    }

    private fun parseKeys(keysJson: String): Pair<ByteArray?, ByteArray?> {
        var k8: ByteArray? = null
        var k9: ByteArray? = null
        try {
            val obj = JSONObject(keysJson)
            k8 = hexToBytes(obj.optString("k8", ""))
            k9 = hexToBytes(obj.optString("k9", ""))
        } catch (_: Exception) {
        }
        if (k8 == null && k9 != null) k8 = Keys.xor6(k9, Keys.T1)
        if (k9 == null && k8 != null) k9 = Keys.xor6(k8, Keys.T1)
        return Pair(k8, k9)
    }

    private fun permissionPendingIntent(): PendingIntent {
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0)
        return PendingIntent.getBroadcast(
            this,
            0,
            Intent(ACTION_USB_PERMISSION).setPackage(packageName),
            flags
        )
    }

    private fun findUsbDriver(): UsbSerialDriver? {
        val manager = getSystemService(Context.USB_SERVICE) as? UsbManager ?: return null
        return try {
            UsbSerialProber.getDefaultProber().findAllDrivers(manager)
                .firstOrNull { it.ports.isNotEmpty() }
        } catch (_: Exception) {
            null
        }
    }

    private fun sendUsbState(json: String) {
        val quoted = JSONObject.quote(json)
        webView.evaluateJavascript(
            "window.onAndroidUsbState && window.onAndroidUsbState($quoted)",
            null
        )
    }

    private fun sendUsbResult(json: String) {
        val quoted = JSONObject.quote(json)
        webView.evaluateJavascript(
            "window.onAndroidUsbResult && window.onAndroidUsbResult($quoted)",
            null
        )
    }

    private fun sendUsbWriteResult(json: String) {
        val quoted = JSONObject.quote(json)
        webView.evaluateJavascript(
            "window.onAndroidUsbWriteResult && window.onAndroidUsbWriteResult($quoted)",
            null
        )
    }

    /* ---------- USB 连接 ---------- */

    private fun beginUsbConnect() {
        if (usbBusy) {
            val o = JSONObject()
            o.put("connected", usbConnected)
            o.put("error", "USB 正在忙，请稍候")
            sendUsbState(o.toString())
            return
        }
        if (usbConnected && usbDevice != null) {
            val o = JSONObject()
            o.put("connected", true)
            o.put("firmware", usbDevice?.firmware ?: "")
            sendUsbState(o.toString())
            return
        }
        val manager = getSystemService(Context.USB_SERVICE) as? UsbManager
        if (manager == null) {
            sendUsbState(JSONObject().put("connected", false).put("error", "系统不支持 USB Host").toString())
            return
        }
        val driver = findUsbDriver()
        if (driver == null) {
            val o = JSONObject()
            o.put("connected", false)
            o.put("error", "未发现外接串口读卡器：请用 OTG 线连接 PN532 读卡器（CH340 / CP2102 / FTDI）")
            sendUsbState(o.toString())
            return
        }
        usbBusy = true
        if (manager.hasPermission(driver.device)) {
            launchUsbConnect(driver)
            return
        }
        pendingUsbPermission = { granted ->
            if (granted) {
                launchUsbConnect(driver)
            } else {
                usbBusy = false
                val o = JSONObject()
                o.put("connected", false)
                o.put("error", "未授权 USB 设备（请在系统弹窗点确定）")
                sendUsbState(o.toString())
            }
        }
        try {
            manager.requestPermission(driver.device, permissionPendingIntent())
        } catch (e: Exception) {
            pendingUsbPermission = null
            usbBusy = false
            val o = JSONObject()
            o.put("connected", false)
            o.put("error", "请求 USB 权限失败：" + (e.message ?: e.toString()))
            sendUsbState(o.toString())
        }
    }

    private fun launchUsbConnect(driver: UsbSerialDriver) {
        Thread {
            val dev = UsbPn532Reader(this, driver)
            val json = try {
                val fw = dev.connect()
                usbDevice = dev
                usbConnected = true
                val o = JSONObject()
                o.put("connected", true)
                o.put("firmware", fw)
                o.put("driver", dev.deviceName)
                o.toString()
            } catch (e: Exception) {
                try { dev.close() } catch (_: Exception) {}
                usbDevice = null
                usbConnected = false
                val o = JSONObject()
                o.put("connected", false)
                o.put("error", "连接 USB 设备失败：" + (e.message ?: e.toString()))
                o.toString()
            }
            runOnUiThread {
                usbBusy = false
                sendUsbState(json)
            }
        }.start()
    }

    private fun closeUsb() {
        usbConnected = false
        val dev = usbDevice
        usbDevice = null
        try { dev?.close() } catch (_: Exception) {}
    }

    private fun beginUsbDisconnect() {
        if (usbBusy) {
            val o = JSONObject()
            o.put("connected", usbConnected)
            sendUsbState(o.toString())
            return
        }
        closeUsb()
        val o = JSONObject()
        o.put("connected", false)
        sendUsbState(o.toString())
    }

    /* ---------- USB 读 / 写 ---------- */

    private fun beginUsbRead(k8: ByteArray?, k9: ByteArray?) {
        if (usbBusy) {
            sendUsbResult(errorJson("USB 正在忙，请稍候"))
            return
        }
        val dev = usbDevice
        if (!usbConnected || dev == null) {
            sendUsbResult(errorJson("USB 读卡器未连接，请先在读卡页连接 USB 设备"))
            return
        }
        usbBusy = true
        Thread {
            val json = try {
                dev.read(k8, k9)
            } catch (e: Exception) {
                errorJson("外接读卡器读卡失败：" + (e.message ?: e.toString()))
            }
            runOnUiThread {
                usbBusy = false
                sendUsbResult(json)
            }
        }.start()
    }

    private fun beginUsbWrite(payloadJson: String) {
        if (usbBusy) {
            sendUsbWriteResult(writeErrorJson("USB 正在忙，请稍候"))
            return
        }
        val dev = usbDevice
        if (!usbConnected || dev == null) {
            sendUsbWriteResult(writeErrorJson("USB 读卡器未连接，请先在读卡页连接 USB 设备"))
            return
        }
        usbBusy = true
        Thread {
            val json = try {
                dev.write(payloadJson)
            } catch (e: Exception) {
                writeErrorJson("写入失败：" + (e.message ?: e.toString()))
            }
            runOnUiThread {
                usbBusy = false
                sendUsbWriteResult(json)
            }
        }.start()
    }

    private fun hexToBytes(hex: String): ByteArray? {
        if (hex.length != 12) return null
        return try {
            ByteArray(6) { i -> hex.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        } catch (_: NumberFormatException) {
            null
        }
    }

    /** 手机自带 NFC 的 JS 桥：window.AndroidNfc */
    inner class Bridge {

        @JavascriptInterface
        fun isAvailable(): Boolean = nfcAdapter?.isEnabled == true

        @JavascriptInterface
        fun startRead(keysJson: String) {
            val (k8, k9) = parseKeys(keysJson)
            lastK8 = k8
            lastK9 = k9
        }

        @JavascriptInterface
        fun ping(): String = "ok"
    }

    /** USB OTG 外接读卡器的 JS 桥：window.AndroidUsb */
    inner class UsbBridge {

        @JavascriptInterface
        fun isAvailable(): Boolean =
            packageManager.hasSystemFeature(PackageManager.FEATURE_USB_HOST)

        @JavascriptInterface
        fun isConnected(): Boolean = usbConnected && usbDevice != null

        @JavascriptInterface
        fun connect() {
            runOnUiThread { beginUsbConnect() }
        }

        @JavascriptInterface
        fun disconnect() {
            runOnUiThread { beginUsbDisconnect() }
        }

        @JavascriptInterface
        fun startRead(keysJson: String) {
            val (k8, k9) = parseKeys(keysJson)
            runOnUiThread { beginUsbRead(k8, k9) }
        }

        @JavascriptInterface
        fun startWrite(payloadJson: String) {
            runOnUiThread { beginUsbWrite(payloadJson) }
        }

        @JavascriptInterface
        fun ping(): String = "ok"
    }

    /** 文件保存桥：window.AndroidFile（系统「另存为」对话框） */
    inner class FileBridge {

        @JavascriptInterface
        fun saveDump(name: String, hex: String) {
            runOnUiThread { beginSaveDump(name, hex) }
        }

        @JavascriptInterface
        fun ping(): String = "ok"
    }
}
