# Lemont（iOS 蓝牙IC卡 App）

只支持 **BLE 蓝牙 PN532 读卡器**（PCR532 Pro 蓝牙版 / HM-10 / HC-08 等 BLE 串口）  
iPhone 自带 NFC 不支持 MIFARE Classic，因此未接入；界面复用 `web/`，构建时自动同步


<img src="../imgs/lemont-ios-app.png" alt="Lemont" width="300px">

## 使用

1. 读卡器开机；打开 App →「读卡」→ **连接蓝牙设备**，在列表选 PN532 蓝牙读卡器（BLE 串口版：HM-10 / HC-08 等）。
2. 点 **读取卡片**，把卡放到读卡器上；读到后自动载入「写卡」页。
3. 修改后先 **保存修改**，再 **写入到卡片**。
4. 编辑页「载入 dump」使用系统文件选择器；「文件」App 里打开/分享 `.dump` 可选「用 Lemont 打开」。
5. 读卡页或编辑页点「下载 dump / 下载 .dump」时，用系统「存储到文件」对话框选择保存位置。

> `Lemont-unsigned.ipa` 未签名：用 Sideloadly / AltStore 自备 Apple ID 或证书签名安装，或 TrollStore 侧载（视 iOS 版本支持）。

## 构建

- 最低 iOS 15.0（arm64）；当前版本 `1.4.1`（build 15），App 标签「Lemont」；
- 构建在 GitHub Actions `.github/workflows/ios.yml`（`macos-15-intel`、Xcode 16.4、XcodeGen），产物为未签名 IPA；
- 本地 macOS 需先 `brew install xcodegen`。

```bash
brew install xcodegen
cd ios && xcodegen generate
open Lemont.xcodeproj   # 选择开发团队后 Run
```

## 说明

- App 只保留 BLE 蓝牙读卡器入口；只走 BLE 串口（HM-10 / HC-08 等），不含 USB OTG 和经典 SPP 蓝牙。
- 写卡范围：S0、S1–3、S4、S8/S9、空闲扇区；尾块可选、S0 可选，逐块日志。
- 姓名最多 3 个汉字（S1 块 4 字节 5–10，GBK 6 字节）；超长保存会报错，不截断写入。
- S4 / S8 / S9 尾块用 **KeyB** 写（KeyA 被拒会自动重试 KeyB）；S1–3 / S0 尾块用 KeyA。
- 空白 CUID（全 FF、S8/S9 密钥已知）可整卡写：S0 UID 最后写，写完断电重放。非 FF 密钥的 CUID 需当前密钥；S0 目前只试 FF；普通卡 UID 不可写。
- 卡 UID 与 dump 不一致时：S1–4 先按 dump UID 推导密钥，失败后按当前卡 UID 推导（S8/S9 不推），最后回退空白卡 FF。
- 真实 iPhone + BLE 读卡器读写仍需实机测试；CI 已验证编译、模拟器启动和 Web 模拟桥。
