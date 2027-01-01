# 分析脚本说明

这个目录存放**算法搜索/分析**用的脚本，配合上一级 `S8S9/README.md` 阅读。

> 注意：这些脚本 **不负责解卡**——真正解 S8/S9 的脚本是仓库根目录的 `scripts/crack_s89.py`。
> 这里的脚本用来验证或排除「UID → S8 KeyA」的各种候选算法。

---

## 目录结构

```
S8S9/
├─ findings_*.md         # 第二轮四路搜索报告
├─ round3.md             # 第三轮详细报告
├─ round4.md             # 第四轮详细报告
├─ data/
│  └─ dataset33.json     # 33 张卡当前数据集
└─ scripts/
   ├─ README.md           # 本文件
   ├─ sparse_candidates.py# 第三轮：从 dataset33 取原 15 张卡分析
   ├─ round4_linear33.py  # 第四轮线性结构分析
   └─ parallel-search/    # 第二轮脚本和日志
```

---

## 环境

- Windows + **Python 3.12**
- 分组密码相关脚本需要 `cryptography`（部分 SM4 脚本用 Node.js）
- 无第三方数据库依赖

---

## 快速开始

```powershell
# 第三轮：15 张卡结构分析（脚本从 dataset33 取原 15 张）
python S8S9/scripts/sparse_candidates.py

# 第四轮：33 张卡线性结构分析
python S8S9/scripts/round4_linear33.py
```

脚本会打印 UID 矩阵秩、仿射一致性、最小权重分布和 ≤3 稀疏覆盖；结果见主文档 §5.3 / §5.4

---

## 脚本分组

### 1. 第三轮：15 张卡结构分析（2026-12-05）

| 脚本 | 作用 | 结论 |
|---|---|---|
| `sparse_candidates.py` | 枚举每个 S8A bit 的 ≤3 稀疏 XOR 表示；做函数依赖测试 | 34/48 bit 可稀疏表示；11 bit 只依赖 UID byte3 |

### 2. 第四轮：33 张卡线性结构分析（2027-01-01）

| 脚本 | 作用 | 结论 |
|---|---|---|
| `round4_linear33.py` | 48 bit 仿射一致性、最小权重解、≤3 稀疏覆盖、随机对照 | 48/48 bit 与 UID+常数仿射一致；秩 24（9 个自由维数），模型不唯一；32/48 bit 权重 1 |

### 3. 第二轮：四路并行搜索（2026-11-08）


以下脚本都在 `parallel-search/` 目录里，表里省略了目录前缀。

| 分组 | 脚本 | 作用 | 结论 |
|---|---|---|---|
| 代数 | `alg_affine.py`, `alg_expr.py`, `alg_mod.py`, `alg_des.py` | 仿射、表达式树合成、模运算、补测 DES | 0 命中 |
| 密码 | `crypto_search.py`, `crypto_sm4.py`, `crypto_extract.py`, `crypto_stats.py` | DES/3DES/AES/SM4 分散假设 | 0 命中 |
| PRNG | `prng_search.py`, `prng_lcg.py`, `prng_arith.py`, `prng_xorsubset.py`, `prng_diff.py`, `prng_seedbytes.py`, `prng_lib.py` | PRNG、LCG 递推、TEA、哈希、XOR 子集 | 0 命中 |
| 逆向 | `rev_bin_scan.py`, `rev_strings.py`, `rev_dict_check.py` | 扫 PCR532 二进制的密码学常量、查字典 | 软件无算法/母密钥；密钥不在字典 |

每个方向的详细报告：`../findings_alg.md`、`../findings_crypto.md`、`../findings_prng.md`、`../findings_rev.md`

> 当时只有 6 张卡的样本量  

---

## 拿到更多卡之后

1. 把新卡加进 `S8S9/data/dataset33.json`（格式：`{"cards":[{"uid":"...","s8a":"..."}]}`）；
2. 重跑 `round4_linear33.py`，检查 UID+常数矩阵秩是否上升；
3. 求解门槛看矩阵秩，不是卡数；详见主文档 §5.3 / §5.4

