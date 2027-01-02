# S8/S9 密钥分析记录

> 项目：分析 TYYZ 校园卡 **水控1** 扇区（Sector 8/9）的密钥  
> 当前状态：**尚未结束**。密钥拿到时依赖 mfoc 候选库，密钥与 UID 的关系仍在分析  
> 当前数据：33 张卡（`dataset33.json`）
---

## 1. 背景


“水控1”是一台**完全离线**的读卡机：
插卡出水、按 0.01 元/秒扣费。它只依赖两样东西：

| 依赖 | 说明 |
|---|---|
| 卡片 UID | 4 字节，出厂写死、不可改 |
| Sector 8 / 9 | 水控1 自己的数据区，各有 KeyA / KeyB 两把密钥 |

**每张卡的 S8/S9 密钥都不同**。4 把密钥之间有一个固定关系：

```
S9 KeyA = S8 KeyA ^ 00 01 20 00 00 04   （记作 T1）
S8 KeyB = S8 KeyA ^ 60 84 2D 00 00 0C   （记作 T2）
S9 KeyB = S9 KeyA ^ T2
```

所以**只要知道 S8 KeyA，另外三把都能算出来**。整个项目要解决的是：**UID → S8 KeyA**

---

## 2. 当前结论

1. 33 张卡上，**48/48 个 S8A bit** 都能由 UID + 常数的仿射线性关系解释；
2. 但 UID+常数矩阵秩只有 **24**，每个 bit 仍有 **9 个自由维数**，模型不唯一；
3. 48 bit 中 **32 bit** 的最小权重解为 1（直接等于某个 UID bit 或常数）；其余 16 bit 最小权重为 7–14；≤3 稀疏覆盖 **32/48**，没有唯一候选；
4. 15 张卡的第三轮已经看到线性/稀疏痕迹；6 张卡的第二轮排除了大量简单算法、PRNG 和分组密码分散；
5. 实际解卡仍靠 `mfocx64` 的候选库扫描；三代卡 nested 失败。

详细数据见 [第四轮报告](round4.md)

---

## 3. 已确认的事实

### 3.1 密钥与数据

- 4 把密钥的固定调度关系在 **33 张卡**上全部成立；
- 33 张卡中 31 个有数据的 dump 的 **Sector 8 数据块内容完全相同**；另外 2 个占位 dump 该区为空；
- 说明密钥不是从这些数据字段来；具体生成方式未确定；
- 水控机：Sector 9 数据块读用 KeyA 或 KeyB、写只用 KeyB；水控机实际需要 A+B 是固件读/写认证方式，Sector 8 是必需的。

### 3.2 实际解卡流程

`crack_s89.py` 拿到 S8/S9 KeyA 的流程：

1. 读 UID，按固定公式推导 S1-3、S4；
2. `mfocx64` 用默认密钥和已知密钥做全卡认证；
3. 用已知扇区做 nested；
4. 三代卡 nested 失败后，进入候选库（keystore / already broken keys）逐个验证 S8/S9；
5. 命中一把 KeyA 即停止；脚本用 T1/T2 推出另外三把。

候选库相关：

- 候选库来自 `mfocx64` 的 keystore，不是 `h.dic` / `libnfc.db`；候选数随 UID、版本、模式变化，筛选规则厂商未公开；
- 原生 mfoc 的 `First, try already broken keys` 是本次运行已破出的 key，和厂商 keystore 不是一层；

---

### 3.3 硬件

- 水控机主板 = **STM32F103**（Cortex-M3）；
- 读卡板 = 复旦微 **FM1702** 系列（13.56MHz，SPI 接口）；
- 两块小板叠放在透明防水盒内，机器不能带走；
- 读卡板 SPI 上会传明文密钥，主控有 SWD 调试口——这是两条硬件路线。

---

## 4. 数据、脚本与报告

#### 分析报告索引

| 轮次 | 详细报告 |
|---|---|
| 第一轮 | *主文档 §5.1* |
| 第二轮 | [`findings_alg.md`](findings_alg.md)、[`findings_crypto.md`](findings_crypto.md)、[`findings_prng.md`](findings_prng.md)、[`findings_rev.md`](findings_rev.md) |
| 第三轮 | [`round3.md`](round3.md) |
| 第四轮 | [`round4.md`](round4.md) |


#### 数据与脚本：

| 路径 | 内容 |
|---|---|
| `S8S9/scripts/README.md` | 脚本说明 |
| `S8S9/scripts/round4_linear33.py` | 第四轮分析脚本 |
| `S8S9/scripts/sparse_candidates.py` | 第三轮分析脚本 |
| `S8S9/scripts/parallel-search/` | 第二轮脚本和日志 |
| `S8S9/data/dataset33.json` | 33 张卡当前数据集 （只保留 UID 和 S8 KeyA） |
| `S8S9/data/oracle记录表.xlsx` | 机器 oracle 实验记录 |
| `scripts/crack_s89.py` | 实际解卡脚本（调用本地 `PCR-mini` 的 mfocx64） |

> 第三轮原本的 15 张卡已从 `dataset15.json` 删除；`sparse_candidates.py` 现在从 `dataset33.json` 中按 UID 选出这 15 张，不再单独保存重复数据

> 原始 dump 不随仓库发布；`dump/oracle/` 只保留 E03–E19 的脱敏测试卡，见 §5.5。


---

## 5. 四轮尝试概述

### 5.1 第一轮：6 张卡上的简单代数（2026-11-07）

检查过：

- 每个密钥字节 = 输入字节子集的 XOR（≤3 元）
- 单源全子集 XOR（UID / 卡号 / 日期 / 出厂数据 / 同卡其他扇区密钥）
- 双源线性 `y = (A*x + B*z + C) mod 256`
- 48 位整数线性、CRC16/CRC32、MD5/SHA1/SHA256 截断
- Java Random（卡号/UID 为种子）
- 与同卡其他扇区密钥的整体固定 XOR


### 5.2 第二轮：四路并行搜索（2026-11-08）

> 当时样本受限，只有6个数据点

| 方向 | 搜索规模 | 结果 |
|---|---|---|
| 代数 / 表达式合成 | 单字节仿射 5.9 万、GF(2^8) 仿射 1.8 万、表达式树 ≤4 运算 **8.6×10⁸** 组、48-bit 旋转/置换 7.3 万 | 0 命中 |
| 分组密码分散 | DES / 3DES(2/3-key) / AES-128/192/256 / SM4 × ECB/CBC/CFB × 加解密 × 106–120 组候选密钥 × 34 种明文，约 **750 万次**判定 | 0 命中 |
| PRNG / 数论 | MT19937 多路径、LCG 全家族、Java48、xorshift、splitmix、PCG、TEA/XTEA/XXTEA、FNV/Murmur/xxh、**XOR 子集 k=4..8（2600 万组）**、LCG 递推求解 | 0 命中 |
| 软件逆向 / 情报 | 12 个二进制找 DES/AES/SM4 表、crypto API、母密钥；字典查重；全网搜精确密钥串 | 软件里没有加密实现；密钥不在字典 |

详细报告：

- [`findings_alg.md`](findings_alg.md)
- [`findings_crypto.md`](findings_crypto.md)
- [`findings_prng.md`](findings_prng.md)
- [`findings_rev.md`](findings_rev.md)


---

### 5.3 第三轮：15 张卡结构分析（2026-12-05）

- 15 张卡，UID 矩阵秩只有 15；
- 48 个 S8A bit 中 **34 个**有「常数 ⊕ ≤3 个 UID bit」表示；
- **11 个 bit** 只依赖 UID 第 3 字节；
- 单字节/连续 bit 窗口仿射都不能解释全部 48 bit；
- 完整仿射假设下仍有大量候选（约 2^864 种），无法定死。

详细内容：[`round3.md`](round3.md)

---

### 5.4 第四轮：33 张卡线性结构分析（2027-01-01）

- 33 个 UID，48/48 个 S8A bit 与 UID+常数仿射一致；
- 但 UID+常数矩阵秩只有 **24**，9 个自由维数，模型不唯一；
- 32/48 bit 的最小权重解为 1；其余 16 bit 为 7–14；
- ≤3 稀疏覆盖 32/48；随机任意标签单 bit 通过率 0/200；
- 当前结论是“**线性结构成立，但还没有唯一算法**”；
- 量化标准：全局唯一需要矩阵秩 33；当前秩 24，9 个自由方向；随机同批 UID 若受同样 9 条约束，不会增加秩，详见第四轮报告 §5。

详细内容：[`round4.md`](round4.md)。

---

### 5.5 补充：机器 oracle 实验

用可写 UID 的 CUID 白卡，批量写「只改 UID、密钥不变」的卡去刷水控机：

- 原 UID → 认；只改厂商数据 → 认；
- 改 UID 的任意字节/位 → 全不认；
- 当时结论：改 UID 密钥就变；后续 33 张卡显示 48/48 bit 可用仿射线性解释

测试记录：[oracle记录表](./data/oracle记录表.xlsx)

脱敏测试卡位于 `dump/oracle/`，对应表里**已测试的 E03–E19（17 个）**：


**脱敏处理**：

- 只改 Block0 的 UID（0–3）和 BCC（4）；
- **密钥不变**：各扇区 Trailer 的 KeyA/KeyB/访问位全部保留；
- S1/S2/S3/S4/S8/S9 以及 S5–S7、S10–S15 的数据块清 0，姓名、卡号、余额、流水等不在文件中；
- Block0 的厂商字节（8–15）保留作为 E03/E04 对照；E04 的厂商字节按「全 0」重建（原始具体值未留档）；
- 业务数据已清空，这些 dump **只能用于比对 UID/BCC/密钥，不能直接刷水控机复现机器反应**。

---
## 6. 当前实验：4 张 CUID 验证卡（进行中）

已按第四轮的线性模型生成 4 张 CUID 测试卡，放在 `<工作目录>/cuid24/`，还没有水控机实测结果。目的：验证“24 个独立 UID 方向”的模型在子空间内是否成立，并尝试观察子空间外 UID 是否仍只需这 24 位。

| 卡 | 类型 | UID | 预测 S8 KeyA | 生成依据 |
|---|---|---|---|---|
| `IN1_子空间内.dump` | 子空间内 | `CA D9 B0 D2` | `EEBB37A8C941` | `dataset33.json` 第 0、1、2 条做奇数 XOR |
| `IN2_子空间内.dump` | 子空间内 | `BD 3D F9 C1` | `B8FB02917E3D` | `dataset33.json` 第 3、4、5 条做奇数 XOR |
| `OUT1_子空间外.dump` | 子空间外 | `3B 5F 6C 80` | `F4229C127129` | 随机 UID；用选定的 24-bit 线性扩展模型预测 |
| `OUT2_子空间外.dump` | 子空间外 | `E0 2E 13 F8` | `3BB897A5A596` | 随机 UID；用选定的 24-bit 线性扩展模型预测 |

卡片内容：

- 4 张都以脱敏的 `dumps/w1-Limit/before/control_s9_15.dump` 为模板；
- S8/S9 数据正常，S9 余额 **15.00 元**，CRC 通过；S1/S4 业务数据为空；
- S1/S2/S3 密钥由 UID 推导，S4 密钥按固定公式，S8/S9 密钥按模型预测，Access Bits 保持正常配置

判定：

- **IN1/IN2**：如果水控1接受并正常读卡，说明当前 24 维 UID 子空间内的线性模型成立；如果拒绝，先检查数据、密钥和写卡。
- **OUT1/OUT2**：它们不在当前 24 维子空间；**密钥由选定的 24-bit 线性扩展模型预测，当前数据不能唯一确定这个扩展**。如果接受，说明这个扩展模型有效；如果拒绝，不能单独否定“只依赖 24 位”，还需要真实子空间外卡的 S8A

---

## 7. 下一步

1. **先验证 UID 约束**：新卡只读 UID（不需要密钥），检查是否仍在当前 24 维子空间；不在的话再解该卡密钥补秩，目标是全局 rank 33；
2. **CUID/水控机验证**：已生成 §6 的 4 张测试卡；先刷 IN1/IN2，再刷 OUT1/OUT2，通过/失败按 §6 的判定记录；
3. **SPI 抓包**：逻辑分析仪夹 FM1702 的 SCK/MOSI/NSS/GND，刷真卡先验证能抓到已知密钥，再用 CUID 写任意 UID 抓对应密钥；
4. **读固件**：ST-Link 读 STM32F103（先看读保护），在固件里搜 `A2 02 0B C0 71 8D`、`10 AC 0C AF`、T1/T2、其他扇区的密钥推导常量；
5. **发卡软件**：下载候选管理软件，静态搜同样的指纹（.NET 程序用 dnSpy 反编译）；
6. **验证**：算出候选算法后，用 CUID 写「新 UID + 预测密钥」刷机器，认了即成功。

---

## 附录：33 张卡密钥表

| UID | S8 KeyA | S8 KeyB | S9 KeyA | S9 KeyB |
|---|---|---|---|---|
| 0C 2A 17 D2 | 6B38A3038D66 | 0BBC8E038D6A | 6B3983038D62 | 0BBDAE038D6E |
| 2D 29 F6 C1 | 997C27424F33 | F9F80A424F3F | 997D07424F37 | F9F92A424F3B |
| 2D 98 F4 C1 | F87E024A4B3E | 98FA2F4A4B32 | F87F224A4B3A | 98FB0F4A4B36 |
| 37 14 13 6A | 31131815A8F6 | 51973515A8FA | 31123815A8F2 | 51961515A8FE |
| 37 67 0A 6A | 350592143DFF | 5581BF143DF3 | 3504B2143DFB | 55809F143DF7 |
| 37 79 F9 69 | B4F230555FB9 | D4761D555FB5 | B4F310555FBD | D4773D555FB1 |
| 3C C7 E5 D1 | 9EC9AA1BEA2B | FE4D871BEA27 | 9EC88A1BEA2F | FE4CA71BEA23 |
| 3D E6 F4 C1 | BCDCA45AEE32 | DC58895AEE3E | BCDD845AEE36 | DC59A95AEE3A |
| 40 4C 47 BD | 27696E272286 | 47ED4327228A | 27684E272282 | 47EC6327228E |
| 4C 20 10 D2 | 0A182D600C6A | 6A9C00600C66 | 0A190D600C6E | 6A9D20600C62 |
| 4C E7 05 D2 | 2E0CA56BAC6D | 4E88886BAC61 | 2E0D856BAC69 | 4E89A86BAC65 |
| 4D EB E7 C1 | CD6CAE2B4E39 | ADE8832B4E35 | CD6D8E2B4E3D | ADE9A32B4E31 |
| 5D 3F F8 C1 | E8FBA730FF39 | 887F8A30FF35 | E8FA8730FF3D | 887EAA30FF31 |
| 60 5B 46 BD | 776FC5660283 | 17EBE866028F | 776EE5660287 | 17EAC866028B |
| 6D 28 F5 C1 | F87905234F30 | 98FD28234F3C | F87825234F34 | 98FC08234F38 |
| 6D B8 FC C1 | D87F2D6A5F34 | B8FB006A5F38 | D87E0D6A5F30 | B8FA206A5F3C |
| 7A E9 B2 D2 | 9F381D384D4D | FFBC30384D41 | 9F393D384D49 | FFBD10384D45 |
| 8A 48 BA D2 | AFB83D80D946 | CF3C1080D94A | AFB91D80D942 | CF3D3080D94E |
| 8D DE F8 C1 | EC7E80887B3C | 8CFAAD887B30 | EC7FA0887B38 | 8CFB8D887B34 |
| 9D 09 E8 C1 | 886C2ED0DB37 | E8E803D0DB3B | 886D0ED0DB33 | E8E923D0DB3F |
| 9D 98 F5 C1 | C87A2B9B4B3E | A8FE069B4B32 | C87B0B9B4B3A | A8FF269B4B36 |
| AD 7B F4 C1 | 9CFFA9824E3F | FC7B84824E33 | 9CFE89824E3B | FC7AA4824E37 |
| BD 6B FB C1 | DDF888D15F3D | BD7CA5D15F31 | DDF9A8D15F39 | BD7D85D15F35 |
| CD A7 E3 C1 | E9C981E9EE3F | 894DACE9EE33 | E9C8A1E9EE3B | 894C8CE9EE37 |
| D0 36 A5 F4 | E20BEDF7ED0A | 828FC0F7ED06 | E20ACDF7ED0E | 828EE0F7ED02 |
| D0 86 AD F4 | C289EDBF780E | A20DC0BF7802 | C288CDBF780A | A20CE0BF7806 |
| D7 5B 11 6A | 4437B7B508F1 | 24B39AB508FD | 443697B508F5 | 24B2BAB508F9 |
| DD 36 F8 C1 | E85A8AF0FF34 | 88DEA7F0FF38 | E85BAAF0FF30 | 88DF87F0FF3C |
| DD 6D F9 C1 | CC7828B17F31 | ACFC05B17F3D | CC7908B17F35 | ACFD25B17F39 |
| EC C1 FC D1 | BEDC2DAADA27 | DE5800AADA2B | BEDD0DAADA23 | DE5920AADA2F |
| EC C9 FC D1 | BEFD22AADB2F | DE790FAADB23 | BEFC02AADB2B | DE782FAADB27 |
| F0 12 4A BD | 534FC3F41284 | 33CBEEF41288 | 534EE3F41280 | 33CACEF4128C |
| FC 11 10 D2 | 5A9A27B00967 | 3A1E0AB0096B | 5A9B07B00963 | 3A1F2AB0096F |

