import Foundation
import Combine
import WebKit
import UIKit

/// 负责把「用 Lemont 打开」或原生文件选择得到的 dump 交给 WebView（等页面加载完成后再发）。
final class IOSBridgeModel: ObservableObject {
    weak var webView: WKWebView?
    private var pageReady = false
    private var pendingFile: (name: String, hex: String)?
    private var pendingError: String?

    func attach(_ webView: WKWebView) {
        self.webView = webView
        pageReady = false
    }

    func pageFinished() {
        pageReady = true
        flush()
    }

    /// 来自 UIDocumentPicker（asCopy 副本）或 Files 的「用 Lemont 打开」。
    func openDump(url: URL) {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        do {
            let data = try Data(contentsOf: url)
            deliver(data: data, name: url.lastPathComponent)
        } catch {
            alert("无法读取文件：" + error.localizedDescription)
        }
    }

    func deliver(data: Data, name: String) {
        guard data.count >= 1024 else {
            alert("不是有效的 dump 文件：需要至少 1024 字节，当前 \(data.count) 字节")
            return
        }
        let bytes = [UInt8](data.prefix(1024))
        let hex = bytes.map { String(format: "%02X", $0) }.joined()
        pendingFile = (name.isEmpty ? "dump.dump" : name, hex)
        flush()
    }

    private func flush() {
        guard pageReady, let webView = webView else { return }
        if let message = pendingError {
            pendingError = nil
            let js = "window.onPhoneFileError && window.onPhoneFileError(\(jsString(message)))"
            DispatchQueue.main.async { webView.evaluateJavaScript(js, completionHandler: nil) }
        }
        guard let file = pendingFile else { return }
        pendingFile = nil
        let js = "window.onPhoneDumpOpened && window.onPhoneDumpOpened(\(jsString(file.name)), \(jsString(file.hex)))"
        DispatchQueue.main.async { webView.evaluateJavaScript(js, completionHandler: nil) }
    }

    private func jsString(_ value: String) -> String {
        guard let data = try? JSONEncoder().encode(value), let s = String(data: data, encoding: .utf8) else {
            return "\"\""
        }
        return s
    }

    private func alert(_ message: String) {
        DispatchQueue.main.async {
            let alert = UIAlertController(title: "Lemont", message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "好", style: .default))
            self.topViewController()?.present(alert, animated: true)
        }
    }

    private func topViewController() -> UIViewController? {
        let scenes = UIApplication.shared.connectedScenes
        let windowScene = scenes.first { $0.activationState == .foregroundActive } as? UIWindowScene
        var top = windowScene?.windows.first(where: { $0.isKeyWindow })?.rootViewController
        while let presented = top?.presentedViewController {
            top = presented
        }
        return top
    }
}
