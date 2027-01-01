import Foundation
import CoreBluetooth
import Combine

struct BleDevice: Identifiable, Equatable {
    let id: UUID
    let name: String
    let rssi: Int
}

enum BleError: LocalizedError {
    case notConnected
    case notReady
    case commandInProgress
    case invalidCommand
    case timeout
    case disconnected
    case noCharacteristic

    var errorDescription: String? {
        switch self {
        case .notConnected: return "蓝牙读卡器未连接"
        case .notReady: return "蓝牙读卡器尚未就绪"
        case .commandInProgress: return "蓝牙命令进行中"
        case .invalidCommand: return "无效的 PN532 命令"
        case .timeout: return "蓝牙读卡器无响应（PN532 超时）"
        case .disconnected: return "蓝牙连接已断开"
        case .noCharacteristic: return "未找到可用的 BLE 串口特征"
        }
    }
}

private final class PendingCommand {
    let continuation: CheckedContinuation<[UInt8], Error>
    let expected: UInt8
    let frame: [UInt8]
    let peripheral: CBPeripheral
    let characteristic: CBCharacteristic
    var attempt = 0
    var timeoutWork: DispatchWorkItem?

    init(continuation: CheckedContinuation<[UInt8], Error>,
         expected: UInt8,
         frame: [UInt8],
         peripheral: CBPeripheral,
         characteristic: CBCharacteristic) {
        self.continuation = continuation
        self.expected = expected
        self.frame = frame
        self.peripheral = peripheral
        self.characteristic = characteristic
    }
}

/// CoreBluetooth 低层桥：只负责把 PN532 命令帧经 BLE 串口发出去、把响应帧拿回来。
/// 读卡/写卡/密钥推导全部复用 web/ 里的 JS（pn532.js / app.js / writer.js）。
final class BleManager: NSObject, ObservableObject {
    @Published var devices: [BleDevice] = []
    @Published var showPicker = false
    @Published var scanError: String?

    /// 状态回调：JSON 字符串，交给 WKWebView 里的 window.onIosBleState。
    var onState: ((String) -> Void)?

    private var central: CBCentralManager!
    private var peripherals: [UUID: CBPeripheral] = [:]
    private var target: CBPeripheral?
    private var writeChar: CBCharacteristic?
    private var notifyChar: CBCharacteristic?
    private var writeCandidates: [CBCharacteristic] = []
    private var notifyCandidates: [CBCharacteristic] = []
    private var connected = false
    private var ready = false
    private var buffer: [UInt8] = []
    private var pending: PendingCommand?
    private var connectTimeout: DispatchWorkItem?
    private var connectToken = UUID()

    private static let wake: [UInt8] = [0x55, 0x55] + [UInt8](repeating: 0, count: 14)
    private static let nordicService = CBUUID(string: "6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
    private static let nordicWrite = CBUUID(string: "6E400002-B5A3-F393-E0A9-E50E24DCCA9E")
    private static let nordicNotify = CBUUID(string: "6E400003-B5A3-F393-E0A9-E50E24DCCA9E")
    private static let ffe0 = CBUUID(string: "0000FFE0-0000-1000-8000-00805F9B34FB")
    private static let ffe1 = CBUUID(string: "0000FFE1-0000-1000-8000-00805F9B34FB")
    private static let fff0 = CBUUID(string: "0000FFF0-0000-1000-8000-00805F9B34FB")
    private static let fff1 = CBUUID(string: "0000FFF1-0000-1000-8000-00805F9B34FB")
    private static let fff2 = CBUUID(string: "0000FFF2-0000-1000-8000-00805F9B34FB")
    private static let fff3 = CBUUID(string: "0000FFF3-0000-1000-8000-00805F9B34FB")
    private static let spp = CBUUID(string: "00001101-0000-1000-8000-00805F9B34FB")

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: .main,
                                   options: [CBCentralManagerOptionShowPowerAlertKey: true])
    }

    // MARK: - 对外状态

    private func emitState(_ obj: [String: Any]) {
        guard let onState = onState else { return }
        guard let data = try? JSONSerialization.data(withJSONObject: obj),
              let json = String(data: data, encoding: .utf8) else { return }
        if Thread.isMainThread {
            onState(json)
        } else {
            DispatchQueue.main.async { onState(json) }
        }
    }

    private func emitError(_ message: String) {
        emitState(["connected": false, "error": message])
    }

    // MARK: - 扫描 / 选择设备

    func startScan() {
        guard central.state == .poweredOn else {
            emitError("蓝牙未开启或不可用，请在系统设置中允许 Lemont 使用蓝牙")
            return
        }
        devices.removeAll()
        peripherals.removeAll()
        scanError = nil
        showPicker = true
        central.scanForPeripherals(withServices: nil,
                                   options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])
    }

    func connect(_ device: BleDevice) {
        guard let p = peripherals[device.id] else { return }
        guard central.state == .poweredOn else {
            failConnect("蓝牙未开启或不可用")
            return
        }
        central.stopScan()
        connectTimeout?.cancel()
        target = p
        p.delegate = self
        connected = false
        ready = false
        writeChar = nil
        notifyChar = nil
        writeCandidates.removeAll()
        notifyCandidates.removeAll()
        buffer.removeAll()
        scanError = nil

        let token = UUID()
        connectToken = token
        let work = DispatchWorkItem { [weak self] in
            guard let self = self, self.connectToken == token, !self.connected else { return }
            self.failConnect("连接超时，请确认读卡器已上电并在附近")
        }
        connectTimeout = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 12.0, execute: work)
        central.connect(p, options: nil)
    }

    func cancelPicker() {
        central.stopScan()
        showPicker = false
        connectTimeout?.cancel()
        if let p = target {
            target = nil
            central.cancelPeripheralConnection(p)
        }
        resetLink()
        emitError("已取消选择蓝牙设备")
    }

    func disconnect() {
        connectTimeout?.cancel()
        showPicker = false
        central.stopScan()
        if let p = target {
            central.cancelPeripheralConnection(p)
        } else {
            failPending(BleError.notConnected)
            resetLink()
            emitState(["connected": false])
        }
    }

    private func failConnect(_ message: String) {
        central.stopScan()
        connectTimeout?.cancel()
        let p = target
        target = nil
        if let p = p {
            p.delegate = nil
            central.cancelPeripheralConnection(p)
        }
        resetLink()
        showPicker = false
        emitError(message)
    }

    private func resetLink() {
        failPending(BleError.disconnected)
        target = nil
        writeChar = nil
        notifyChar = nil
        writeCandidates.removeAll()
        notifyCandidates.removeAll()
        connected = false
        ready = false
        buffer.removeAll()
        connectTimeout?.cancel()
        connectTimeout = nil
    }

    // MARK: - 发送 PN532 命令（低层）

    /// hex: 命令字节（不含帧头，如 "4A0100"）；返回 D5 响应去掉命令字后的数据（hex）。
    func send(hex: String, timeout: TimeInterval) async throws -> String {
        guard connected, ready, let p = target, let wc = writeChar else {
            throw BleError.notConnected
        }
        if pending != nil { throw BleError.commandInProgress }
        guard let cmd = bytesFromHex(hex), let first = cmd.first else { throw BleError.invalidCommand }

        let frame = buildFrame(cmd)
        buffer.removeAll()
        _ = timeout

        let result: [UInt8] = try await withCheckedThrowingContinuation { (cont: CheckedContinuation<[UInt8], Error>) in
            let pcmd = PendingCommand(continuation: cont,
                                      expected: UInt8((Int(first) + 1) & 0xFF),
                                      frame: frame,
                                      peripheral: p,
                                      characteristic: wc)
            self.pending = pcmd
            self.startAttempt(pcmd, wake: true)
        }
        return hexString(result)
    }

    private func startAttempt(_ p: PendingCommand, wake: Bool) {
        guard pending === p else { return }
        p.attempt += 1
        p.timeoutWork?.cancel()
        let stream = wake ? (BleManager.wake + p.frame) : p.frame
        writeChunks(stream, peripheral: p.peripheral, characteristic: p.characteristic)

        let attempt = p.attempt
        let work = DispatchWorkItem { [weak self, weak p] in
            guard let self = self, let p = p, self.pending === p, p.attempt == attempt else { return }
            if attempt == 1 {
                // 有些 BLE 桥已经让 PN532 保持唤醒，第二次去掉唤醒前导再试
                self.buffer.removeAll()
                self.startAttempt(p, wake: false)
            } else {
                self.failPending(BleError.timeout)
            }
        }
        p.timeoutWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + (attempt == 1 ? 1.8 : 2.2), execute: work)
    }

    private func failPending(_ error: Error) {
        guard let p = pending else { return }
        pending = nil
        p.timeoutWork?.cancel()
        p.continuation.resume(throwing: error)
    }

    private func resolvePending(_ data: [UInt8]) {
        guard let p = pending else { return }
        pending = nil
        p.timeoutWork?.cancel()
        p.continuation.resume(returning: data)
    }

    private func writeChunks(_ data: [UInt8], peripheral: CBPeripheral, characteristic: CBCharacteristic) {
        let canWOR = characteristic.properties.contains(.writeWithoutResponse)
        let canW = characteristic.properties.contains(.write)
        let type: CBCharacteristicWriteType = canWOR ? .withoutResponse : (canW ? .withResponse : .withoutResponse)
        guard canWOR || canW else {
            failPending(BleError.noCharacteristic)
            return
        }
        let maxOnce = peripheral.maximumWriteValueLength(for: type)
        let chunk = max(20, min(maxOnce > 0 ? maxOnce : 20, 180))
        let payload = Data(data)
        var offset = 0

        func next() {
            guard offset < payload.count else { return }
            let end = min(offset + chunk, payload.count)
            let part = payload.subdata(in: offset..<end)
            peripheral.writeValue(part, for: characteristic, type: type)
            offset = end
            if offset < payload.count {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) { next() }
            }
        }
        next()
    }

    // MARK: - PN532 帧

    private func buildFrame(_ cmd: [UInt8]) -> [UInt8] {
        let len = cmd.count + 1
        let lcs = UInt8((0x100 - (len & 0xFF)) & 0xFF)
        var body: [UInt8] = [0xD5] + cmd
        var sum = 0
        for b in body { sum = (sum + Int(b)) & 0xFF }
        let dcs = UInt8((0x100 - sum) & 0xFF)
        body.append(dcs)
        return [0x00, 0x00, 0xFF, UInt8(len), lcs] + body + [0x00]
    }

    private func parseBuffer() {
        while true {
            // ACK: 00 00 FF 00 FF 00
            if buffer.count >= 6 &&
                buffer[0] == 0x00 && buffer[1] == 0x00 && buffer[2] == 0xFF &&
                buffer[3] == 0x00 && buffer[4] == 0xFF && buffer[5] == 0x00 {
                buffer.removeFirst(6)
                continue
            }
            // 找帧头 00 00 FF
            var start = -1
            if buffer.count >= 3 {
                for i in 0..<(buffer.count - 2) {
                    if buffer[i] == 0x00 && buffer[i + 1] == 0x00 && buffer[i + 2] == 0xFF {
                        start = i
                        break
                    }
                }
            }
            if start < 0 {
                if buffer.count > 2 { buffer.removeFirst(buffer.count - 2) }
                return
            }
            if start > 0 {
                buffer.removeFirst(start)
                continue
            }
            guard buffer.count >= 6 else { return }
            let len = Int(buffer[3])
            if len == 0xFF {
                // 扩展帧不支持；丢一个字节重新同步
                buffer.removeFirst(1)
                continue
            }
            let total = 7 + len
            guard buffer.count >= total else { return }
            let frame = Array(buffer.prefix(total))
            buffer.removeFirst(total)
            guard ((Int(frame[3]) + Int(frame[4])) & 0xFF) == 0 else { continue }
            let body = Array(frame[5..<(5 + len)])
            guard body.count >= 2, body[0] == 0xD5 else { continue }
            let cmd = body[1]
            let data = Array(body.dropFirst(2))
            if let p = pending, p.expected == cmd {
                resolvePending(data)
            }
        }
    }

    // MARK: - 特征选择

    private func scoreWrite(_ c: CBCharacteristic) -> Int {
        var s = 0
        let u = c.uuid
        if u == BleManager.nordicWrite { s += 100 }
        if u == BleManager.ffe1 { s += 95 }
        if u == BleManager.fff1 { s += 90 }
        if u == BleManager.fff2 { s += 80 }
        if c.properties.contains(.writeWithoutResponse) { s += 15 }
        if c.properties.contains(.write) { s += 8 }
        return s
    }

    private func scoreNotify(_ c: CBCharacteristic) -> Int {
        var s = 0
        let u = c.uuid
        if u == BleManager.nordicNotify { s += 100 }
        if u == BleManager.ffe1 { s += 95 }
        if u == BleManager.fff2 { s += 90 }
        if u == BleManager.fff1 { s += 80 }
        if c.properties.contains(.notify) { s += 15 }
        if c.properties.contains(.indicate) { s += 8 }
        return s
    }

    private func finishDiscovery() {
        guard let p = target, !ready else { return }
        guard let wc = writeCandidates.max(by: { scoreWrite($0) < scoreWrite($1) }) else {
            failConnect("该蓝牙设备没有可写的串口特征")
            return
        }
        let notifyPool = notifyCandidates.isEmpty ? writeCandidates.filter {
            $0.properties.contains(.notify) || $0.properties.contains(.indicate)
        } : notifyCandidates
        guard let nc = notifyPool.max(by: { scoreNotify($0) < scoreNotify($1) }) else {
            failConnect("该蓝牙设备没有通知特征（notify），无法读取 PN532 响应")
            return
        }
        writeChar = wc
        notifyChar = nc
        p.setNotifyValue(true, for: nc)
        for c in notifyCandidates { p.setNotifyValue(true, for: c) }
        central.stopScan()
        connectTimeout?.cancel()
        connectTimeout = nil
        connected = true
        ready = true
        showPicker = false
        buffer.removeAll()
        let name = p.name ?? "PN532 BLE"
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.18) { [weak self] in
            guard let self = self, self.connected else { return }
            self.emitState(["connected": true, "name": name])
        }
    }

    // MARK: - 工具

    private func bytesFromHex(_ s: String) -> [UInt8]? {
        let clean = s.filter { $0.isHexDigit }
        guard clean.count == s.count, clean.count % 2 == 0 else { return nil }
        var out: [UInt8] = []
        var idx = clean.startIndex
        while idx < clean.endIndex {
            let next = clean.index(idx, offsetBy: 2)
            guard let b = UInt8(clean[idx..<next], radix: 16) else { return nil }
            out.append(b)
            idx = next
        }
        return out
    }

    private func hexString(_ data: [UInt8]) -> String {
        data.map { String(format: "%02X", $0) }.joined()
    }
}

extension BleManager: CBCentralManagerDelegate {
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        if central.state != .poweredOn {
            if showPicker {
                showPicker = false
                central.stopScan()
                failConnect("蓝牙未开启或不可用，请在系统设置中允许 Lemont 使用蓝牙")
            }
            failPending(BleError.disconnected)
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let advertised = advertisementData[CBAdvertisementDataLocalNameKey] as? String
        let name = (peripheral.name ?? advertised ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if name.isEmpty { return }
        peripherals[peripheral.identifier] = peripheral
        let device = BleDevice(id: peripheral.identifier, name: name, rssi: RSSI.intValue)
        if let i = devices.firstIndex(where: { $0.id == device.id }) {
            devices[i] = device
        } else {
            devices.append(device)
        }
        devices.sort { $0.rssi > $1.rssi }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        connectTimeout?.cancel()
        connected = false
        ready = false
        peripheral.discoverServices(nil)
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        failConnect("连接失败：" + (error?.localizedDescription ?? "未知错误"))
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        guard peripheral === target else { return }
        let wasConnected = connected
        let p = target
        resetLink()
        showPicker = false
        if let p = p { p.delegate = nil }
        if wasConnected {
            emitState(["connected": false])
        } else {
            emitError("蓝牙连接已断开")
        }
    }
}

extension BleManager: CBPeripheralDelegate {
    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        if let error = error {
            failConnect("发现服务失败：" + error.localizedDescription)
            return
        }
        for service in peripheral.services ?? [] {
            peripheral.discoverCharacteristics(nil, for: service)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        if let error = error {
            failConnect("发现特征失败：" + error.localizedDescription)
            return
        }
        for c in service.characteristics ?? [] {
            let canWrite = c.properties.contains(.write) || c.properties.contains(.writeWithoutResponse)
            let canNotify = c.properties.contains(.notify) || c.properties.contains(.indicate)
            if canWrite && !writeCandidates.contains(where: { $0.uuid == c.uuid && $0.service?.uuid == c.service?.uuid }) {
                writeCandidates.append(c)
            }
            if canNotify && !notifyCandidates.contains(where: { $0.uuid == c.uuid && $0.service?.uuid == c.service?.uuid }) {
                notifyCandidates.append(c)
            }
        }
        let pendingServices = (peripheral.services ?? []).contains { $0.characteristics == nil }
        if !pendingServices {
            finishDiscovery()
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        if error != nil { return }
        guard let value = characteristic.value, !value.isEmpty else { return }
        buffer.append(contentsOf: [UInt8](value))
        parseBuffer()
    }

    func peripheral(_ peripheral: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        if let error = error, pending != nil {
            failPending(error)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateNotificationStateFor characteristic: CBCharacteristic, error: Error?) {
        if let error = error, pending != nil {
            failPending(error)
        }
    }
}
