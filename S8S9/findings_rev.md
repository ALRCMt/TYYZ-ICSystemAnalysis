# 四路搜索 4/4：二进制分析与情报（findings_rev.md）

> 数据：2026-11-08 的 6 张卡（`dataset.json`）。
> 本报告保留当时的四路搜索记录；结论只对 6 张卡负责。后续 15/33 张卡结果见 `README.md` §5.3 / §5.4。
> 标注 `[待确认]` 的内容需要用新数据或更多样本复核，不是最终结论。
> 本地路径已脱敏为 `<工作目录>`、`<PCR532目录>`、`<仓库目录>`。


日期：2026-11-08　预算：~20 min　范围：`<PCR532目录>`（只读，未修改任何文件）

## 一句话结论

**PCR532 软件里既没有 DES/AES/SM4 表，也没有母密钥/分散算法**——它是一个纯"读卡+爆破"工具，
密钥来源是"爆破"和"联网下载的公开密钥字典"，因此 [待确认] **S8/S9 的生成算法不可能从该软件反推出来**。
同时，6 张卡的 S8/S9 密钥 **不在** 11MB 公开字典 `libnfc.db` 中，说明它们是**卡/系统独有的**，
而非来自公开默认字典。

## 方法 & 脚本

| 脚本 | 作用 |
|---|---|
| `rev_bin_scan.py` | 扫 12 个二进制：DES/AES/SM4 特征常量、256 字节置换表、UTF-16 字符串、高熵块 |
| `rev_strings.py` | PN532CardReader.exe 的 crypto-API / 中文关键词字符串专扫 |
| `rev_dict_check.py` | 6 张卡 24 把 S8/S9 密钥在 5 个字典中的隶属检验（raw/bin/hex 各种形式） |
| 附 `rev_dir_search.py`(内联) | 全目录 300+ 文件搜 6 把 S8A 的 raw 与 hex 形式 |

原始输出：`rev_bin_scan.out.txt`、`rev_strings.out.txt`、`rev_dict_check.out.txt`、`rev_dir_search.out.txt`

## 1. 二进制分析结果

扫描对象：`PN532CardReader.exe`(1.99MB) `nfc.dll` `nfd.dll` `libnfc.dll` `mfoc.exe` `mfocx64.exe`
`libnfc_hardnested.exe` `nfc-mfsetuid.exe` `nlist.exe` `Crapto1Sharp.dll` `DynamicExpresso.Core.dll` `Newtonsoft.Json.dll`

### 1.1 密码学常量：全部缺失

| 特征 | 结果 |
|---|---|
| DES S1 表 `14 04 0D 01 02 0F 0B 08...` | **0 命中** |
| DES SP-box 常量 | **0 命中** |
| AES S-box `63 7C 77 7B F2 6B 6F C5` | **0 命中** |
| AES RCON | **0 命中** |
| SM4 S-box `D6 90 E9 FE CC E1 3D B7` | **0 命中** |
| SM4 FK `A3 B1 BA C6` | **0 命中** |
| 任意 256 字节置换表（可发现非标准 S-box） | 仅 3 处：`nfc.dll@0x17FC0`、`nfd.dll@0x41C10`、`libnfc.dll@0x20320`，内容均为 `00 80 40 C0 20 A0 60 E0 ...` = **位反转表**（CRC 用），非密码学 |

> 注意：`SM4_CK` 在初扫中"命中"多处，但那是 4 字节 `00 00 70 00`，任何 x86 代码里都常见，**属误报**，已排除。

### 1.2 字符串：软件只做"破解"，不做"生成"

`PN532CardReader.exe`（.NET，31,026 条 UTF-16 串）中：
- **crypto API 字符串 0 个**：无 `DES`/`TripleDES`/`CryptoServiceProvider`/`Rijndael`/`AES`/`SHA`/`MD5`/`HMAC`/`RNGCryptoServiceProvider`/`Cipher`。
- **"分散/母卡/PSAM/算法/密钥生成" 0 个**。
- 与密钥相关的中文串只有（节选）：

```
0x0def0a 密钥破解
0x0df1ba 更新密钥库
0x0df41c 生成密钥库
0x0df612 编辑历史密钥
0x0ed786 删除历史密钥
0x1684b2 列出全卡密钥
0x1686ba 导出密钥字典
0x1c86fe 密钥是通过穷举+漏洞，可能需要一个晚上的时间…
0x1c8764 密钥库不存在，请先更新密钥库
0x1c904c 密钥库不存在，请保持网络畅通
0x1c6b36 ###此卡为非UID，全加密卡，尝试密钥破解或者全加密破解…
```

`nfc.dll` / `nfd.dll` / `libnfc.dll` / `mfocx64.exe` 的中文+算法关键词命中数均为 **0**。

**判读**：`密钥库` 是**联网下载**的（"请保持网络畅通"）→ `nfc-bin\libnfc.db`(11MB) 是厂商下发的公开密钥字典。
程序自身没有任何密钥推导逻辑，`DynamicExpresso` 只是通用的表达式求值控件（用户自定义脚本），不是内置算法。

### 1.3 高熵常量块：无法定位母密钥

对 16 字节对齐窗口做熵+稀有性筛选，候选量级 0.5k–4w（几乎全是 x86/x64 指令流），
在真实代码段中**无法通过统计区分"母密钥常量"**；结合 1.1/1.2 的负结果（软件根本不实现 DES/AES），
判定"母密钥在 PCR532 中"这一假设**不成立**，此项不再深挖。

## 2. 公开字典检验（重要结论）

`libnfc.db`：11,480,358 字节、41,783 行；首部 `FFFFFFFFFF A0A1A2A3A4A5 D3F7D3F7D3F7 0000000000 B0B1B2B3B4B5 ...`
（= 标准公共 KeyA/KeyB 对 + 大量 6 字节裸密钥，属典型 Mifare 密钥字典格式）。

| 检验 | 结果 |
|---|---|
| 6 张卡 × 4 把 S8/S9 共 **24 把密钥**，`libnfc.db` 中 raw 6 字节 / 大写hex / 小写hex / 空格分隔 / 冒号分隔 | **全部 0 命中** |
| 对照：`FKEY A0A1A2A3A4A5`、`NDEF D3F7D3F7D3F7` | **均命中** → 扫描方法正确，负结果可信 |
| 我们的 S1/S4A/S4B 密钥 | 同样不在字典中 |
| `blank.db` / `blankq.db`（空白卡模板） | 0 命中 |

**⇒ S8/S9 密钥来自公开默认字典这一假设被排除。它们是卡/系统独有的。**

## 3. 密钥在本机的全部出现位置（溯源）

全目录（300+ 文件）搜 6 把 S8A 的 raw 与 hex 形式，命中仅：

1. `dumpfiles\*.dump` / `nfc-data\dumpfiles\*.dump` —— 扇区尾块里的密钥本身（**应当在**）；
2. `auto_keys\h.dic` —— 软件的**"历史密钥"列表**（60 条，按发现顺序追加，见 `candidates_keys.txt`）；
3. `nfc-data\tmp\Mfoc.tmp` —— **mfoc 工作文件**（`新1` 卡的 `9ec9aa1bea2b` 在此）。

`h.dic` 完整内容见 `candidates_keys.txt`：60 条 = 这 6 张卡的 S1/S4/S8/S9 密钥按发现批次排列，
是"**已破解结果的记录**"，不是算法常量。`Mfoc.tmp` 出现同一把密钥，直接证明这些密钥是 **mfoc 爆破得到的**。

## 4. OSINT 结果

| 查询 | 结果 |
|---|---|
| `"B4F230555FB9"` / `"9EC9AA1BEA2B"` / `"C289EDBF780E"` | **无任何相关命中**（搜索引擎返回的全是无关的汽车/主板/芯片 PDF）→ 密钥串未被公开索引 |
| `TYYZ 校园卡 密钥` / `湖南桃源 一卡通` | 无实质结果 |
| `M1 密钥 3DES 卡号 分散 算法` / `校园一卡通 密钥 生成` | 只找到通用专利（如 [CN106533660B](https://patentimages.storage.googleapis.com/a8/c1/f7/f77b8a85e344ad/CN106533660B.pdf) 的"四级分散因子"、[CN110298951B](https://patentimages.storage.googleapis.com/00/48/38/f22df7cf2b9a06/CN110298951B.pdf)），描述的是"用扇区字节/卡号做分散因子再加密"，**无任何具体实现或母密钥** |
| `CUID 水控 密钥生成` | 无相关实现 |

**⇒ 无公开的 TYYZ 专用算法/母密钥可复用。**

## 5. 对整体任务的判断（给 lead）

1. **反向工程 PCR532 → 得到 S8A 算法：此路不通**（软件无密码学实现、无母密钥、无算法）。
2. S8A **不在公开字典**，但 [待确认] **是 mfoc 爆破出来的**（`Mfoc.tmp` 证据）——说明 S8A 是 6 字节"真密钥精度"的
   随机值，与 M1 标准密钥无关，符合"母密钥 + 卡号/UID 分散"的发卡系统设计。
3. 若继续找算法，正确目标应是：**水控机固件**（离线机内置算法/母密钥）或 **学校发卡系统/PSAM 卡**，
   而不是读卡器软件。读卡器侧**零信息**。
4. `0x3714136a_032A.txt`（28KB）经查是**卡死的串口调试日志**——1,687 行里只有 2 种内容，
   全部是 `ed! cf! 65 25` 重复（"!"为奇偶校验错标记），**无信息量**，不值得再分析。

## 6. 复现

```powershell
cd <工作目录>
& python -X utf8 rev_bin_scan.py   > rev_bin_scan.out.txt
& python -X utf8 rev_strings.py    > rev_strings.out.txt
& python -X utf8 rev_dict_check.py > rev_dict_check.out.txt
```