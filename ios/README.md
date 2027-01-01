# Lemont iOS（BLE PN532）

iPhone 自带 NFC 不支持 MIFARE Classic，所以 iOS 版只走 **BLE 蓝牙 PN532 读卡器**（PCR532 Pro 蓝牙版 / HM-10 / HC-08 等 BLE 串口）。界面复用 `web/`，读卡/写卡/密钥逻辑复用网页；iOS 原生只做 CoreBluetooth 串口桥（`BleManager.swift`）和 WKWebView 壳。

- 最低系统：**iOS 15.0**（二进制 `minOS 15.0`，arm64）
- 当前版本：`1.0.1`（build 2）
- App 名称：**Lemont**；Bundle ID：`top.tyyz2415.lemont`
- 图标：用户提供的 `lemon-cut-favicon.svg` 黑线稿 + 柠檬黄底 `#F4D46F`（iOS 不允许透明底）。已按实际图形边界居中：内容最大边占画布 78%，左右/上下留边约 117/112px（1024 画布），不再偏心。

<img src="../imgs/lemont-ios-icon.png" width="96" alt="iOS 图标">

<img src="../imgs/lemont-ios-app.png" width="260" alt="Lemont iOS 模拟器（iPhone 16 Pro / iOS 18.5）">

## 已验证

- GitHub Actions `macos-15-intel` + Xcode 16.4 + iOS 18.5 SDK；Release 真机包 `arm64-apple-ios15.0`，`LC_BUILD_VERSION minos 15.0`，`MinimumOSVersion 15.0`。
- iPhone 16 Pro 模拟器（iOS 18.5 runtime）启动成功并截图；App 名称、蓝牙读卡器入口、底部导航正常。
- Web 侧用低层 PN532 模拟验证了 iOS 桥完整流程：连接 → 读卡（含 S8/S9）→ 编辑保存 → 写 6 个扇区 → 断开；PN532 命令经 `IosBle` 转发。
- 文件：编辑页「载入 dump」走原生 `UIDocumentPickerViewController`（不再依赖 WKWebView 的 `<input type=file>`）；在「文件」App 里打开/分享 `.dump` 会出现「用 Lemont 打开」（`CFBundleDocumentTypes` + 自定义 UTI `top.tyyz2415.lemont.dump`，`LSSupportsOpeningDocumentsInPlace`）。
- **未做**：真实 iPhone + BLE PN532 读卡器实测（本机没有硬件）；iPhone 自带 NFC 无法读 M1，本版不走它。需要你用手机测连接、读卡和写卡。

## 构建

`.github/workflows/ios.yml` 用 `macos-15-intel` 跑 CI：XcodeGen 生成工程 → 模拟器构建/启动截图 → 未签名真机包 → 打包 IPA。产物在 Actions 的 `lemont-ios-ble-ipa` / `lemont-ios-ble-sim` artifact。

本地 macOS：

```bash
brew install xcodegen
cd ios && xcodegen generate
open Lemont.xcodeproj   # 选择开发团队后 Run
```

## 安装与测试

- CI 产物 `Lemont-unsigned.ipa` 未签名：用 Sideloadly / AltStore 用自己的 Apple ID 或证书签名安装；或 TrollStore 侧载（视 iOS 版本支持）。
- 真机测试：iPhone iOS 15+ 打开蓝牙 → App 点「连接蓝牙设备」→ 在列表选 PN532 蓝牙读卡器 → 连接后点「读取卡片」→ 卡贴读卡器；写卡进「写卡」页，保存后「写入到卡片」。
- 若连接失败，先确认读卡器是 BLE 串口版（HM-10/HC-08）而不是经典 SPP 蓝牙；App 会列出附近所有 BLE 设备。
