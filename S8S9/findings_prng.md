# 四路搜索 3/4：PRNG 与数论（findings_prng.md）

> 数据：2026-11-08 的 6 张卡（`dataset.json`）。
> 本报告保留当时的四路搜索记录；结论只对 6 张卡负责。后续 15/33 张卡结果见 `README.md` §5.3 / §5.4。
> 标注 `[待确认]` 的内容需要用新数据或更多样本复核，不是最终结论。
> 本地路径已脱敏为 `<工作目录>`、`<PCR532目录>`、`<仓库目录>`。


日期：2026-11-08　样本：6 张卡（dataset.json）　目标：S8A 6 字节
结论速览：**未命中**。[待确认：6 张卡范围] 所有标准 PRNG 家族（含多种种子编码/字节序/位序）、LCG 状态递推求解、
数论式表达式、TEA/XTEA/XXTEA、非密码学哈希、以及 XOR 子集 k≤8 全部为负。
仅剩下：依赖未知母密钥的密码学分散（DES/3DES/AES/SM4，crypto 组方向）与"发卡时随机生成后写入卡内"
（与 6 个样本全部表现为独立随机值完全一致）。**注意：6 个样本无法在统计上证明任何一般性 PRNG 假设，
以下只是"排除了什么"的清单。**

---

## 0. 数据事实（先确认，供他人复用）

同一卡内固定调度（6/6 成立，与第二轮前提一致）：

```
S8B = S8A ^ 60 84 2D 00 00 0C
S9A = S8A ^ 00 01 20 00 00 04
S9B = S9A ^ 60 84 2D 00 00 0C
```

所以只有 S8A 是自由度；以下所有攻击均针对 S8A。

```
11.dump   B4F230555FB9   cardno=(略) uid=3779F969 date=24-08-21
实验1     C289EDBF780E   cardno=(略) uid=D086ADF4 date=24-08-21
实验2     DDF888D15F3D   cardno=(略) uid=BD6BFBC1 date=25-08-21
实验3     2E0CA56BAC6D   cardno=(略) uid=4CE705D2 date=26-08-21
实验4     31131815A8F6   cardno=(略) uid=3714136A date=25-08-21
新1       9EC9AA1BEA2B   cardno=(略) uid=3CC7E5D1 date=24-08-21
```

## 1. 随机性统计（样本不足，仅趋势）

- 36 字节中 35 个不同值，最多重复 2 次；bit 平衡 150/288 个 1（期望 144±8.5）。
- zlib 压缩 36→47 字节（不可压缩），无内部冗余。
- 48 个 bit 位置中"6 张卡恒为 0/1"的只有 2 个：S8A[3] 的 bit0（6 张卡该字节全为奇数：
  55,BF,D1,6B,15,1B）与 S8A[4] 的 bit3。按 n=6 期望有 1.5 个恒定位，**不显著**，不作为线索。
- Spearman（n=6，仅趋势）：S8A[3]~UID = +0.886，S8A[5]~UID = −0.829，
  S8A[2]~UID = +0.771；但 48 个"字节位 × 源字节"组合做多重比较，此量级不构成证据。
- 卡内两两 XOR 差、mod 2^48 差与 UID XOR / 卡号差 / 日期差均无固定或线性关系（见 `prng_diff.py` 输出表）。
- 卡内检查：末字节不是前 5 字节的 XOR/和/反码校验；无 2/3/4 字节位置的 XOR 恒等式；
  无"S8A[p] ^ S8A[q] 恒为常数"或恒差常数。

## 2. PRNG 家族扫描（脚本 `prng_search.py`、`prng_seedbytes.py`）

每个生成器 × 每张卡的 33 种整数种子编码 + 4 种字符串种子，产生 640~768 字节流，
在流中搜索 S8A 的精确 6 字节（任意偏移），并对流做 3 种排列变体（原样 / 每字节位反序 / 高低半字节交换）。
4400 次 per-card 检验，随机误报期望 ~3×10^-11。

覆盖：
- **MT19937**：Python `random`（init_by_array、`randbytes`/`getrandbits(48)`/`getrandbits(32)` 的 BE+LE
  取字节）、numpy legacy `RandomState`（init_genrand 路径）、**字节数组种子**（uid/uid_rev/factory/s1/s4/
  cn3/date/各种拼接 + hex 字符串，18 种缓冲区 × 正反序）。
- **LCG 标准常量**（`x_{n+1}=a*x+c`）：glibc TYPE_0 (1103515245/12345, 全 32 位与 hi15 两种取位)、
  MSVC (214013/2531011, >>16&0x7fff)、Borland (22695477/1)、Numerical Recipes (1664525/1013904223)、
  Knuth MMIX 64 位、Java 48 位 (25214903917/11, 取全 48 位/高 32 位)。
- **xorshift32 / xorshift64 / splitmix64 / PCG32**（标准 inc）。
- **种子编码 33 种**：uid BE/LE、cardno、date 4 种打包、factory BE/LE、s1 BE/LE、s4a BE/LE、bcc、
  role、status、uid^cn、uid+cn、uid*cn、uid||cn、cn||uid、cn||date、factory^uid、s1^uid、s4a^uid、
  s1^s4、cn<<16、hash(uid str)、各字段字节和/异或（sum_uid、xor_uid、sum_factory、xor_factory、
  sum_s1、xor_s1、sum_cn_bytes、cn+date、cn*date、uid+s1、uid^s1、sum_all）。
- 结果：**全部 NONE**。

## 3. LCG 状态递推求解（脚本 `prng_lcg.py`）

不假设常量，直接从 6 个样本解 `a,c`，在 **720 种全排列 + 3 种自然顺序（文件序/卡号序/UID 序）** 下：

| 模型 | 范围 | 结果 |
|---|---|---|
| `x_{n+1}=(a*x_n+c) mod 2^48` | 723 种顺序 | 无一致 (a,c) |
| 同上 mod 2^32/2^24/2^16，4 种字节窗口（BE 低 4 / BE 高 4 / LE 低 4 / LE 高 4） | 723 顺序 × 3 模 × 4 窗口 | 无 |
| `x_{n+1}=a*x_n mod 2^48`（c=0） | 723 顺序 | 无 |
| `x_n = a*n + c mod 2^48`（按发卡序线性） | 723 顺序 | 无 |
| `x_{n+1} = rotl(x_n, r) ^ c`，r=0..47 | 723 顺序 | 无 |
| `x_{n+1} = rotl(x_n, r) + c`，r=0..47 | 723 顺序 | 无 |
| 相邻卡 `delta` 正比于卡号间隔（单一 a） | 卡号序 5 个 delta / 5 个 gap | 无 |

即"密钥 = 上一次密钥的固定函数"的**线性/仿射/旋转仿射**形式全部排除（不动点、周期轨道等非线性形式未穷举）。

## 4. 数论式 / 非密码学函数（脚本 `prng_arith.py`）

- **`y = a*b_i + c mod 2^48 / 2^32 / 2^24` 的隐常量求解**：b 取 239 个派生操作数
  （11 个字段 + 6 个整数字节反序 + 55 个字段对的 `^ + * -` 组合），从样本解 a,c 并 6/6 验证 → **NONE**。
  覆盖"卡号×秘密常量"、"卡号与 UID 乘积线性"等常见一卡通式样。
- **双字段无常量运算**：11 字段所有对 × {+,−,×,^,×^} × 6 字节 BE/LE 两种字节序 → **NONE**。
- **TEA / XTEA / XXTEA**（32 轮 TEA/XTEA、6 轮 XXTEA；中国 MCU 系统常用）：128 位密钥取 7 种
  （uid+cn+date+role、factory+uid+cn、s1+s4+s4b、uid+factory、s1+s4、factory+s1、uid+s1），
  明文块取 6 种（uid+cn、cn+date、factory8、date+cn、s1+s4、uid+date），
  输出取 8 字节的 4 种 6 字节窗口（前 6/后 6/BE/LE），共 ~6000 检验 → **NONE**。
- **非密码学哈希取字节**：FNV1a-32/64、djb2、sdbm、Jenkins OAAT、MurmurHash3-32、MurmurHash64A、
  xxHash32 × 16 种输入编码（uid 原始/hex/小写 hex、cn3、cn 十进制、date、factory、s1、s4、
  uid+cn、uid+factory、cn+date、s1+s4、uid+cn+date、factory+uid+cn+date）→ **NONE**
  （注：CRC 与 MD5/SHA 系列已由其他组排除，未重复）。

## 5. XOR 子集补洞（脚本 `prng_xorsubset.py`）

第二轮只排除了"每字节 = ≤3 元输入字节子集 XOR"。本组把 **k=4,5,6,7,8 元** 补全：
对每个输出字节位置，要求存在同一组下标 S 使 `XOR_{j∈S} pool_i[j] ^ C = S8A_i[k]`（C 为未知每字节常量，
由 card0 消去后在其余 5 张卡上验证）。pool = 30 字节（uid4+卡号3+日期3+出厂8+S1_6+S4A_6），
6 个输出位置，k=4..8 共 **~2600 万** 组检验 → **全部 NONE**（误报期望 <10^-6）。
k≥9 未跑（组合数 1.4×10^7 起，收益递减），但 k≤8 已覆盖"多字节线性混合"这一族。

## 6. 已知中文一卡通/水控"常见公式"抽样测试

在无从获得具体厂商私有公式的前提下，测了公开资料里最常见的 5 类非密码学式样：
1. 卡号×秘密常量（mod 2^48/2^32/2^24）→ §4 隐常量求解覆盖，NONE；
2. 卡号/UID/日期/出厂 双字段 +−×^ 组合 → NONE；
3. 卡号 CRC 混合 → 已由他组排除（CRC16/32 多多项式）；
4. 卡号十进制/ASCII 串哈希（djb2/sdbm/FNV 等）→ NONE；
5. TEA/XXTEA 类轻量混淆（中国固件高频）→ NONE。
6. "3DES 分散"属密码学方向（母密钥未知，crypto 组负责），本组未重复。

## 7. 明确未覆盖 / 建议下一步

- **秘密常量 PRNG**：如 `x_{n+1}=(a*x_n+c) mod 2^32` 但 a,c 未知且样本不是连续状态
  （样本数 6 太少，无法同时解 a,c 与种子/顺序；§3 已解出"样本本身连续"的全部情形为负）。
- **AES/3DES/SM4 分散、带母密钥的 HMAC/KDF**：需要爆破母密钥或已知明文结构，crypto 组方向。
- **非线性递推**（`x_{n+1}=x_n^2+c`、乘法逆元、模素数幂等）未穷举，但样本仅 6 个，
  任意 6 点都能被高阶多项式拟合，单纯拟合无意义。
- **发卡系统侧证据**：若拿到同批次卡（同一天发卡、连号），观察 S8A 是否出现周期/递推/重复子串，
  比继续在 6 样本上扫函数族更有价值；若有 dump 目录 `<PCR532目录>\dumpfiles\` 中更多卡，
  建议扩展到 ≥30 张后重跑 `prng_lcg.py`（那时真正的 PRNG 结构会显现）。

## 8. 复现

```
py <工作目录>\prng_diff.py      # 跨卡差分/统计/内部冗余
py <工作目录>\prng_search.py    # PRNG 家族 + 批生成 + 时间戳种子
py <工作目录>\prng_seedbytes.py # MT 字节数组种子（init_by_array）
py <工作目录>\prng_lcg.py       # LCG/仿射/旋转递推求解（720 全排列）
py <工作目录>\prng_arith.py     # 隐常量仿射、双字段运算、TEA 系、非密码学哈希
py <工作目录>\prng_xorsubset.py # XOR 子集 k=4..8 补洞 + 内部结构
```

所有脚本输出均为精确 6/6 匹配判定，未使用近似阈值（统计部分单独标注"样本不足，仅趋势"）。