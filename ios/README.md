# Lemont iOS（BLE PN532）

iPhone 自带 NFC 不支持 MIFARE Classic，所以 iOS 版只走 **BLE 蓝牙 PN532 读卡器**（PCR532 Pro 蓝牙版 / HM-10 / HC-08 等 BLE 串口）。界面复用 `web/`，读卡/写卡/密钥逻辑复用网页；iOS 原生只做 CoreBluetooth 串口桥（`BleManager.swift`）和 WKWebView 壳。

- 最低系统：**iOS 15.0**
- App 名称：**Lemont**；Bundle ID：`top.tyyz2415.lemont`
- 图标：用户提供的 `lemon-cut-favicon.svg` 黑线稿；iOS 图标必须不透明，所以只加了白底，没有其它改动。

## 构建

`.github/workflows/ios.yml` 用 `macos-15-intel` 跑 CI：XcodeGen 生成工程 → 模拟器构建/启动截图 → 未签名真机包 → 打包 IPA。

本地 macOS：

```bash
brew install xcodegen
cd ios && xcodegen generate
open Lemont.xcodeproj   # 选择开发团队后 Run
```

## 安装与测试

- CI 产物：`Lemont-unsigned.ipa`（未签名，可自行用 Sideloadly/AltStore 签名安装；或 TrollStore 侧载）。
- 需要 iPhone（iOS 15+）+ BLE PN532 读卡器实机测试读写；本机没有 iPhone/BLE 硬件，CI 只验证编译、模拟器启动和 Web 侧 PN532 模拟读写。
- Web 侧流程已用低层 PN532 模拟验证：连接 → 读卡 → 编辑保存 → 写 6 个扇区 → 断开。
