import Foundation
import Combine
import WebKit
import UIKit

/// 负责把「用 Lemont 打开」或原生文件选择得到的 dump 交给 WebView（等页面加载完成后再发）。
final class IOSBridgeModel: NSObject, ObservableObject, UIDocumentPickerDelegate {
    weak var webView: WKWebView?
    private var pageReady = false
    private var pendingFile: (name: String, hex: String)?
    private var pendingError: String?
    private var exportFileURL: URL?
    private var exportName = "dump.dump"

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

    /// 把 WebView 传来的 hex 写入临时文件，再弹系统「存储到文件」导出对话框。
    func saveDump(name: String, hex: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            if self.exportFileURL != nil {
                self.notifySaveError("正在保存上一个文件，请稍候")
                return
            }
            guard let data = IOSBridgeModel.dataFromHex(hex), !data.isEmpty else {
                self.notifySaveError("没有可保存的数据")
                return
            }
            let safeName = IOSBridgeModel.safeFileName(name)
            let url = FileManager.default.temporaryDirectory.appendingPathComponent(safeName)
            do {
                try data.write(to: url, options: .atomic)
            } catch {
                self.notifySaveError("无法写入临时文件：" + error.localizedDescription)
                return
            }
            self.exportFileURL = url
            self.exportName = safeName
            let picker = UIDocumentPickerViewController(forExporting: [url], asCopy: true)
            picker.delegate = self
            picker.allowsMultipleSelection = false
            guard let top = self.topViewController() else {
                self.cleanupExport()
                self.notifySaveError("无法打开保存对话框")
                return
            }
            top.present(picker, animated: true)
        }
    }

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        let name = exportName
        cleanupExport()
        notifySaved(name)
    }

    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        cleanupExport()
        notifySaveCancelled()
    }

    private func cleanupExport() {
        if let url = exportFileURL {
            try? FileManager.default.removeItem(at: url)
        }
        exportFileURL = nil
    }

    private func notifySaved(_ name: String) {
        runJS("window.onPhoneFileSaved && window.onPhoneFileSaved(\(jsString(name)))")
    }

    private func notifySaveError(_ message: String) {
        runJS("window.onPhoneFileSaveError && window.onPhoneFileSaveError(\(jsString(message)))")
    }

    private func notifySaveCancelled() {
        runJS("window.onPhoneFileSaveCancelled && window.onPhoneFileSaveCancelled()")
    }

    private func runJS(_ script: String) {
        DispatchQueue.main.async { [weak self] in
            self?.webView?.evaluateJavaScript(script, completionHandler: nil)
        }
    }

    private static func dataFromHex(_ hex: String) -> Data? {
        let s = hex.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !s.isEmpty, s.count % 2 == 0 else { return nil }
        var data = Data(capacity: s.count / 2)
        var i = s.startIndex
        while i < s.endIndex {
            let j = s.index(i, offsetBy: 2)
            guard let b = UInt8(s[i..<j], radix: 16) else { return nil }
            data.append(b)
            i = j
        }
        return data
    }

    private static func safeFileName(_ name: String) -> String {
        var s = name.trimmingCharacters(in: .whitespacesAndNewlines)
        let bad = CharacterSet(charactersIn: "/\\:*?\"<>|")
        s = s.components(separatedBy: bad).joined(separator: "_")
        if s.isEmpty { s = "dump.dump" }
        let lower = s.lowercased()
        if !lower.hasSuffix(".dump") && !lower.hasSuffix(".bin") { s += ".dump" }
        return s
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
