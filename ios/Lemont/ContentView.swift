import SwiftUI
import WebKit

struct ContentView: View {
    @EnvironmentObject private var ble: BleManager

    var body: some View {
        ZStack {
            Color(red: 0.04, green: 0.047, blue: 0.055)
                .ignoresSafeArea()
            WebView(ble: ble)
                .ignoresSafeArea(.keyboard)
        }
        .sheet(isPresented: $ble.showPicker) {
            DevicePickerView()
                .environmentObject(ble)
        }
    }
}

struct DevicePickerView: View {
    @EnvironmentObject private var ble: BleManager

    var body: some View {
        NavigationView {
            ZStack {
                Color(red: 0.04, green: 0.047, blue: 0.055)
                    .ignoresSafeArea()
                if ble.devices.isEmpty {
                    VStack(spacing: 12) {
                        ProgressView()
                        Text("正在扫描蓝牙读卡器…")
                            .foregroundColor(.secondary)
                        Text("请确认 PN532 蓝牙读卡器已上电，并靠近手机")
                            .font(.footnote)
                            .foregroundColor(.secondary)
                            .multilineTextAlignment(.center)
                            .padding(.horizontal, 24)
                    }
                } else {
                    List {
                        ForEach(ble.devices) { device in
                            Button(action: { ble.connect(device) }) {
                                HStack(spacing: 12) {
                                    Image(systemName: "dot.radiowaves.left.and.right")
                                        .foregroundColor(Color(red: 0.95, green: 0.82, blue: 0.52))
                                    VStack(alignment: .leading, spacing: 3) {
                                        Text(device.name)
                                            .foregroundColor(.primary)
                                        Text("信号 \(device.rssi) dBm")
                                            .font(.caption)
                                            .foregroundColor(.secondary)
                                    }
                                    Spacer()
                                    Image(systemName: "chevron.right")
                                        .font(.caption)
                                        .foregroundColor(.secondary)
                                }
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .listRowBackground(Color(red: 0.075, green: 0.09, blue: 0.102))
                        }
                    }
                    .listStyle(.plain)
                }
            }
            .navigationTitle("选择蓝牙读卡器")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("取消") { ble.cancelPicker() }
                }
            }
        }
        .navigationViewStyle(.stack)
        .preferredColorScheme(.dark)
        .interactiveDismissDisabled(true)
    }
}

private struct WebView: UIViewRepresentable {
    @ObservedObject var ble: BleManager

    func makeCoordinator() -> Coordinator {
        Coordinator(ble: ble)
    }

    func makeUIView(context: Context) -> WKWebView {
        let controller = WKUserContentController()
        controller.add(context.coordinator, name: "iosBle")
        let bridge = """
        window.IosBle = {
          connect: function(){ window.webkit.messageHandlers.iosBle.postMessage({op:"connect"}); },
          disconnect: function(){ window.webkit.messageHandlers.iosBle.postMessage({op:"disconnect"}); },
          sendCommand: function(id, hex, timeout){
            window.webkit.messageHandlers.iosBle.postMessage({op:"cmd", id:String(id), hex:String(hex), timeout:Number(timeout)||4000});
          }
        };
        """
        controller.addUserScript(WKUserScript(source: bridge, injectionTime: .atDocumentStart, forMainFrameOnly: true))

        let config = WKWebViewConfiguration()
        config.userContentController = controller
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        config.allowsInlineMediaPlayback = true

        let webView = WKWebView(frame: .zero, configuration: config)
        webView.backgroundColor = UIColor(red: 0.04, green: 0.047, blue: 0.055, alpha: 1)
        webView.isOpaque = false
        webView.scrollView.backgroundColor = UIColor(red: 0.04, green: 0.047, blue: 0.055, alpha: 1)
        webView.navigationDelegate = context.coordinator
        context.coordinator.webView = webView
        ble.onState = { [weak coordinator = context.coordinator] json in
            coordinator?.emitState(json)
        }

        if let url = Bundle.main.url(forResource: "index", withExtension: "html", subdirectory: "web") {
            webView.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        } else if let url = Bundle.main.url(forResource: "index", withExtension: "html") {
            webView.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        }
        return webView
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}

    final class Coordinator: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
        weak var webView: WKWebView?
        let ble: BleManager

        init(ble: BleManager) {
            self.ble = ble
        }

        func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
            guard message.name == "iosBle", let body = message.body as? [String: Any], let op = body["op"] as? String else { return }
            switch op {
            case "connect":
                ble.startScan()
            case "disconnect":
                ble.disconnect()
            case "cmd":
                let id = String(describing: body["id"] ?? "")
                let hex = String(describing: body["hex"] ?? "")
                let timeoutMs = (body["timeout"] as? NSNumber)?.doubleValue ?? 4000
                let timeout = max(1.0, min(6.0, timeoutMs / 1000.0))
                Task { @MainActor in
                    do {
                        let data = try await self.ble.send(hex: hex, timeout: timeout)
                        self.emitCmd(id: id, ok: true, payload: data)
                    } catch {
                        self.emitCmd(id: id, ok: false, payload: error.localizedDescription)
                    }
                }
            default:
                break
            }
        }

        func emitState(_ json: String) {
            runJS("window.onIosBleState && window.onIosBleState(\(jsString(json)))")
        }

        func emitCmd(id: String, ok: Bool, payload: String) {
            runJS("window.__iosBleCmdResult && window.__iosBleCmdResult(\(jsString(id)), \(ok ? "true" : "false"), \(jsString(payload)))")
        }

        private func runJS(_ script: String) {
            DispatchQueue.main.async { [weak self] in
                self?.webView?.evaluateJavaScript(script, completionHandler: nil)
            }
        }

        private func jsString(_ value: String) -> String {
            guard let data = try? JSONEncoder().encode(value), let s = String(data: data, encoding: .utf8) else {
                return "\"\""
            }
            return s
        }
    }
}
