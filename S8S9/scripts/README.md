# 分析脚本说明

这个目录存放**算法搜索/分析**用的脚本，配合上一级 `S8S9/README.md` 阅读。

> 注意：这些脚本 **不负责解卡**——真正解 S8/S9 的脚本是仓库根目录的 `scripts/crack_s89.py`。
> 这里的脚本用来验证或排除「UID → S8 KeyA」的各种候选算法。

---

## 目录结构

```
S8S9/
├─ data/
│  └─ dataset15.json      # 15 张卡的 UID → S8A 数据集
└─ scripts/
   ├─ README.md           # 本文件
   ├─ sparse_candidates.py# 15 张卡稀疏结构分析（可复现）
   └─ parallel-search/                # 四路并行搜索的脚本、报告、日志（旧目录名 s89，与 S8S9 重复，已改名）
```

---

## 环境

- Windows + **Python 3.12**
- 分组密码相关脚本需要 `cryptography`（部分 SM4 脚本用 Node.js）
- 无第三方数据库依赖

---

## 快速开始

```powershell
# 复现 15 张卡上的核心结论：
# UID 矩阵秩、每个 S8A bit 的 ≤3 稀疏候选、哪些 bit 只依赖 UID 某字节
python S8S9/scripts/sparse_candidates.py
```

预期输出（节选）：

```
样本数: 15
UID 矩阵秩: 15
有 <=3 表示的 bit: 34/48
UID 字节3: 11 个 bit 只依赖它
（byte1/byte2 全不同 → 空成立；byte0 证据弱；只有 byte3 是真实信号）
```

---

## 脚本分组

### 1. 最新一轮：15 张卡结构分析

| 脚本 | 作用 | 结论 |
|---|---|---|
| `sparse_candidates.py` | 枚举每个 S8A bit 的 ≤3 稀疏 XOR 表示；做函数依赖测试 | 34/48 bit 可稀疏表示；11 bit 只依赖 UID byte3 |

### 2. 多智能体轮（`parallel-search/`，2026-11-08）

以下脚本都在 `parallel-search/` 目录里，表里省略了目录前缀。

| 分组 | 脚本 | 作用 | 结论 |
|---|---|---|---|
| 代数 | `alg_affine.py`, `alg_expr.py`, `alg_mod.py`, `alg_des.py` | 仿射、表达式树合成、模运算、补测 DES | 0 命中 |
| 密码 | `crypto_search.py`, `crypto_sm4.py`, `crypto_extract.py`, `crypto_stats.py` | DES/3DES/AES/SM4 分散假设 | 0 命中 |
| PRNG | `prng_search.py`, `prng_lcg.py`, `prng_arith.py`, `prng_xorsubset.py`, `prng_diff.py`, `prng_seedbytes.py`, `prng_lib.py` | PRNG、LCG 递推、TEA、哈希、XOR 子集 | 0 命中 |
| 逆向 | `rev_bin_scan.py`, `rev_strings.py`, `rev_dict_check.py` | 扫 PCR532 二进制的密码学常量、查字典 | 软件无算法/母密钥；密钥不在字典 |

每个方向的详细报告：`parallel-search/findings_alg.md`、`parallel-search/findings_crypto.md`、`parallel-search/findings_prng.md`、`parallel-search/findings_rev.md`。

---



## 解卡脚本（不在本目录）

真正解 S8/S9 的是仓库根目录的 `scripts/crack_s89.py`：

```
nfc-list 读 UID → 算出同卡已知扇区密钥
→ 调用 PCR532 的 mfoc（默认 64 位）
→ 先做已知密钥认证/nested；三代卡 nested 失败
→ 退回 already broken keys，扫候选库（本次 102,384 把）
→ 命中任一 S8/S9 KeyA 即停 → T1/T2 异或出四把 → 追加 h.dic
```

- **密钥本身按发卡系统按 UID 计算理解**；但脚本不实现算法，实际 KeyA 来自 mfoc 候选库扫描；
- 库命中不代表算法不存在；
- nested / HardNested 只是备用方式，三代卡用不上。

---

## 拿到更多卡之后

1. 把新卡加进 `S8S9/data/dataset15.json`（格式：`{"cards":[{"uid":"...","s8a":"..."}]}`）；
2. 重跑 `sparse_candidates.py`，看稀有候选是否收敛；
3. 卡数到 20 / 22 / 25 / 33 时分别对应 ≤3 / ≤4 / ≤5 / 全线性模型的求解门槛，详见主文档 §5.3。

