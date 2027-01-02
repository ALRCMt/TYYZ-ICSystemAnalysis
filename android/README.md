# Lemont（安卓IC卡 App）

两种读卡方式：
**USB OTG 外接 PN532 读卡器（可读可写）** 或 **手机自带 NFC（只读）**  
界面复用 `web/`，构建时自动同步到 assets


<img src="/imgs/lemont-app.png" alt="Lemont"  width="300px">

## 使用

**USB 外接读卡器**
1. 用 OTG 线连接 PN532 读卡器（CH340 / CP2102 / FTDI）。
2. 打开 App →「读卡」→ **连接 USB 设备**，允许 USB 权限。
3. 点 **读取卡片**，把卡放到读卡器上；读到后自动载入「写卡」页。
4. 修改后先 **保存修改**，再 **写入到卡片**。

**手机 NFC**
1. 开启手机 NFC；需要水控1 时在读卡页填 S8 或 S9 的 KeyA。
2. 点 **手机 NFC 读卡**，把卡贴到 NFC 感应区。
3. 结果自动载入「写卡」页；手机 NFC 只读，写卡需 USB 读卡器。

## 构建

- JDK 17 + Gradle 8.x / Android Studio；Android SDK 34、Build-Tools 34.0.0；
- 首次构建需联网（Gradle 依赖 + JitPack 的 `usb-serial-for-android`）；
- 当前版本 `1.4.1`（versionCode 15），App 标签「Lemont」。

```bash
cd android
gradle assembleDebug
# 输出：app/build/outputs/apk/debug/app-debug.apk
```

## 说明

- App 只保留 USB 外接 / 手机 NFC 两个入口；桌面网页的 Web Serial 控件隐藏，不自动载入示例数据。
- 写卡范围：S0、S1–3、S4、S8/S9、空闲扇区；尾块可选、S0 可选，逐块日志。
- 姓名最多 3 个汉字（S1 块 4 字节 5–10，GBK 6 字节）；超长保存会报错，不截断写入。
- S4 / S8 / S9 尾块用 **KeyB** 写（KeyA 被拒会自动重试 KeyB）；S1–3 / S0 尾块用 KeyA。
- 空白 CUID（全 FF、S8/S9 密钥已知）可整卡写：S0 UID 最后写，写完断电重放。非 FF 密钥的 CUID 需当前密钥；S0 目前只试 FF；普通卡 UID 不可写。
- 卡 UID 与 dump 不一致时：S1–4 先按 dump UID 推导密钥，失败后按当前卡 UID 推导（S8/S9 不推），最后回退空白卡 FF。
- 外接读卡器目前只走 USB OTG 串口，不含蓝牙；多个串口设备默认选第一个。
- 编辑页「载入 dump」使用系统文件选择器（WebChromeClient 已实现）；文件管理器里长按 `.dump` 可选「用 Lemont 打开」（ACTION_VIEW，视文件管理器是否暴露扩展名）。
- 「下载 dump / 下载 .dump」走系统「另存为」对话框（ACTION_CREATE_DOCUMENT），可选择保存位置；桌面网页仍由浏览器下载。
- USB 读/写实机仍需测试；网页 App 模式流程已用模拟桥验证。
