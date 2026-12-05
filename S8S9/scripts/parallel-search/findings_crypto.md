# S8 KeyA 分组密码分散假设 — 验证报告

**结论（先看这里）**：在下列**候选主密钥集合**内，**排除了** S8 KeyA 由
`DES / 3DES(2-key/3-key) / AES-128/192/256 / SM4` 从卡面字段"分散"出来的任何
`Sel6(Enc/Dec_K(plaintext)) ⊕ Const` 形式（Const 对 6 张卡共享，可为任意 6 字节）。

- 共测试 **448,596 个"6 卡向量"**（每个向量 = 同一密钥/算法/模式/明文模板下 6 张卡的密文块），
  即 **2,691,576 次分组加密/解密**；
- 每个向量按 28 种（8B 分组，任取 6/8 字节）或 8 种（16B 分组，含前 6/后 6/偶位/奇位等）抽取，
  并对 6 张卡拟合同一 XOR 常数 → 约 **7.5×10⁶ 次 6 字节级判定**；
- **命中数 0**；SM4 另测 84,816 向量（508,896 次 SM4 块运算）也 **0 命中**。

判定强度：6 张卡 = 5 张卡的 48 bit 约束 = **240 bit** 必须同时吻合。随机假阳性概率 ≈ 2⁻²⁴⁰，
因此任一命中都会是确定性的公式；0 命中 ⇒ 该密钥/明文空间内无此关系。

> 注：本报告**只排除"候选主密钥集合内"的分散**。若母密钥是未知的 6/8/16 字节随机常量
> （例如发卡系统私有母密钥），本测试无法覆盖；6 字节 KeyA 直接得到 ⇒ 母密钥 48 bit
> （若为 Crypto1 类）或 56/128 bit（若为 DES/AES 类），无泄露线索时暴力不可行。

---

## 1. 测试的函数形式

```
S8A_6B  =  Select6( E_K( pt(card) ) )  XOR  C         (方向 E)
S8A_6B  =  Select6( D_K( pt(card) ) )  XOR  C         (方向 D)
```

- `Select6`：8 字节分组 → `C(8,6)=28` 种位置组合全测；
  16 字节分组 → `[0:6] [10:16] [偶位 0,2,4,6,8,10] [奇位 1,3,5,7,9,11] [2:8] [4:10] [6:12] [5:11]`。
- `C`：由卡 0 反推 = `Select6(out_0) ⊕ S8A_0`，然后要求其余 5 张卡全部吻合。
  **等价于"再 XOR 一个常数是否 6 卡恒定（允许一次性算常数）"**，且 C 允许任意值（含 0）。
- 模式：ECB、CBC（IV=0）、CFB（IV=0）；DES/3DES 全部三种，AES 为 ECB/CBC（CFB 省略，
  因 16B 分组下已测 8 种抽取且 CFB 首块 == ECB 首块，只差后续块，对单块明文等价）。
- 3DES：2-key（16B → K1K2K1）与 3-key（24B）都测。

## 2. 候选主密钥（63 个基础字节串 → 106/119/120/35 个按算法去重后的密钥）

| 来源 | 内容 |
|---|---|
| 卡内已知常量 | `A2020BC0718D`(S4 KeyB)、`A0A1A2A3A4A5`(MAD)、`B0B1B2B3B4B5`，均做 重复/补 00/补 FF/补尾 扩展 |
| 通用测试密钥 | 全 00/FF ×8/16/24、`0123456789ABCDEF`、`FEDCBA9876543210`、`0001020304050607`、`0011223344556677`、`1122334455667788`、`D3F7D3F7D3F7D3F7`、`5A5A…`、`484558414354` |
| PCR532 二进制提取 | `nfc.dll / nfd.dll / libnfc.dll / fctag.exe / PN532CardReader.exe / ChameleonMiniGUI.exe` 中 ASCII+UTF-16LE hex 串（57 条）：<br>6B 默认 MIFARE 密钥 `1A982C7E459A 4D01B5EE2359 4D3A99C351DD 533CB6C723F6 587EE5F9350F 714C5C886E97 8FD0A4F256E9 A0478CC39091 A0A1A2A3A4A5 B0B1B2B3B4B5 AABBCCDDEEFF D3F7D3F7D3F7 FFFFFFFFFFFF` 等；<br>16B：`A272558EA5010902602A28F4E21D4F3C`、`C0A21205796A43C35F56222693D87357` 等；<br>20B（7 条，按 16B 前缀/后缀 + 24B 补零/补 FF 测）：`01C387E2…A93F`、`28ABD57C…13DB`、`5D47A087…5ACE`、`85D0390C…7282`、`AB0286D1…47A3`、`C0A21205…5E20`、`DE0DD0A6…3ABB` |
| 文本形式 | 上述 hex 串的 ASCII 字节形式（有些系统把密钥存成文本） |
| **每卡自派生密钥**（"分散式派生"方向，7 组 × 6 卡） | `S1_key`、`S4A`、`S4B`、`UID4`、`factory8`、`S1‖S4A[0:2]`、`S4A‖S1[0:2]`，各自再展开成 8B（补零/补FF/自重复）、16B、24B |

> 结论：PCR532 软件目录里**没有**该水控系统的私有母密钥，只有 mfoc/libnfc 的通用默认密钥表；
> 这些通用密钥全部测过（含填充变体），不命中。
> 这与 `findings_rev.md` 的独立结论一致：二进制中 DES S-box / AES S-box / SM4 S-box 均为 0 命中，
> 该软件只是"读卡+字典爆破"工具，本来就不含分散算法。我的密码侧测试进一步证明：
> 即使拿这份字典里的密钥当母密钥也推不出 S8A。

## 3. 明文候选（34 个模板 × 每卡字段）

`UID4`、`UID4‖0000`、`UID4‖BCC‖000`、`cardno3`、`cardno3‖00000`、`cardno3‖UID4‖00`、
`cardno4(4B BE)‖0000`、`date3`、`date3‖00000`、`date3‖cardno3‖00`、`date3‖UID4‖00`、
`factory8`、`S1 6B`、`S1‖0000`、`S1‖S1[:2]`、`S4A‖0000`、`S4A‖S4A[:2]`、
`S4B‖0000`、`S4B‖S4B[:2]`、`UID4‖UID4`、`UID4 反转‖0000`、`S1 反转‖0000`、`role‖status‖000000`、
`UID4‖cardno3‖role`、`UID4‖date3‖role`、`05‖UID4‖000`、`UID4‖S4A[:3]`、`date3‖S1[:5]`、
`factory[:4]‖UID4`、全零、以及 4 个"扇区号占位"变体（`UID4‖08‖000`、`UID4‖000‖08`、`08‖UID4‖000`、`UID4‖cardno3‖08`）。
8B 明文做 3 种 16B 扩展（`q‖q`、补零 16B、`0000 0000‖q`）以覆盖 AES/SM4。

## 4. 运行记录（可复现）

| 脚本 | 内容 | 结果 |
|---|---|---|
| `crypto_extract.py` | 从 PCR532 二进制提取候选常量 → `extracted_consts.json` | 57 条 hex 串 |
| `crypto_search.py` | DES/3DES/AES，固定候选密钥 208,080 向量 + 每卡自派生密钥 240,516 向量 = **448,596 向量 / 2,691,576 次块运算** | **0 命中** |
| `crypto_sm4.py` + `crypto_sm4.js` | SM4（Node/OpenSSL `sm4-ecb/cbc/cfb`），固定+每卡密钥 **84,816 向量 / 508,896 块运算** | **0 命中** |
| `crypto_stats.py` | 重算密钥空间统计 | — |

复现（约 40 秒）：
```powershell
cd C:\工作面\s89
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -W ignore crypto_extract.py
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -W ignore crypto_search.py
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -W ignore crypto_sm4.py
```

结果文件：`crypto_result.json`、`crypto_sm4_result.json`（均 `hits: []`）。

## 5. 精确排除的范围 / 未覆盖范围

**已排除**（在此密钥+明文空间内不成立）：
- `DES / 3DES-2key / 3DES-3key / AES-128 / AES-192 / AES-256 / SM4`
- ECB / CBC(IV=0) / CFB(IV=0)，加密与解密两个方向
- 6-of-8 全 28 种、6-of-16 的 8 种抽取
- 任意共享 XOR 常数（含 0）
- 密钥 = 卡内已知常量 / 通用测试密钥 / PCR532 通用默认密钥 / 本卡 S1·S4A·S4B·UID·出厂数据 的填充组合
- 与 CONTEXT.md 已排除项（散列截断、CRC、线性/XOR 子集、Java Random 等）**不重复**

**未覆盖 / 建议**：
1. 未知私有母密钥的分散（6B Crypto1 / 8B DES / 16B AES 母密钥）——本测试无法证伪；
   若确认为此类设计，需要固件/发卡系统侧母密钥，或对读卡器与卡之间的 Crypto1 通信做抓包/嵌套认证攻击。
2. 计数器模式（CTR/OFB）、密钥 = 母密钥与卡号拼接的"双块"派生、CMAC、以及
   "先 XOR 卡面数据再加密"（本测试明文未做 XOR 变体，但明文模板已覆盖大量拼接形式）。
3. 若后续拿到第 7~10 张卡，可做"同明文不同卡"的差分判定；6 张卡时任何 240-bit 吻合都已是确定结论。
