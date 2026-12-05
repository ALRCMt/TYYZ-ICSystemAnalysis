# S8/S9 密钥推导：共享上下文

## 目标

找出 `S8 KeyA`（6 字节）与卡片已知字段之间的关系，或证明其不可由卡面数据推导。
只要得到 S8A 即可推出全部 4 把水控1 密钥：

```
S9 KeyA = S8 KeyA ^ 00 01 20 00 00 04
S8 KeyB = S8 KeyA ^ 60 84 2D 00 00 0C
S9 KeyB = S9 KeyA ^ 60 84 2D 00 00 0C
```
（6 张卡全部验证成立，见 dataset.json）

## 数据集

`C:\工作面\s89\dataset.json`：6 张真实卡的字段：

| 字段 | 说明 |
|---|---|
| uid / uid_bytes | 4 字节卡 UID |
| cardno | 3 字节卡号（大端转整数） |
| open_date | 3 字节 [年-2000, 月, 日] |
| role | 级别字节（09/0A/0B） |
| factory_bytes | Block0[8:16]，8 字节厂商数据 |
| s1_key | Sector 1-3 的 KeyA（= UID 线性推导，已破解） |
| s4a / s4b | Sector 4 密钥（s4a = 04‖~UID‖81，s4b 常量） |
| s8a / s8b / s9a / s9b | **目标** |

## 已排除的假设（不要重复）

- S8A 每字节 = 输入字节子集 XOR 常数（≤3 元，37 个输入字节池）
- 单源全子集 XOR（UID 4 / 卡号 3 / 日期 3 / 出厂 8 / S1 6 / S4A 6）
- 双源线性 `y=(A*x+B*z+C) mod 256`
- 单源子集求和 + 常数
- 48 位整数线性 `S8A=(a*X+b) mod 2^48`
- CRC16/CRC32（多种多项式/初值）派生
- MD5/SHA1/SHA256（UID、UID hex、卡号二进制/十进制、出厂、S1 密钥）取前 6 字节
- Java Random 以卡号/UID 为种子
- S8A 与 S1/S4A/S4B 整体固定 XOR

## 有效但未解的线索

- S8A 与 UID/卡号/日期/出厂数据/S1 密钥 均无简单关系，6 张卡 6 个全不同，接近随机
- 同一张卡内 4 把水控密钥有固定调度（上面 T1/T2）
- 学校水控1 是**完全离线**机器 → 算法/母密钥必在固件或发卡系统；卡面数据理论上应可算出（或依赖母密钥的 3DES 分散）
- 可能方向：DES/3DES/AES/SM4 分散（母密钥未知）、LFSR/PRNG 带秘密常量、表达式合成、密钥由 S1/S4 密钥变换

## 工具

- Python: `C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe`
- `cryptography` 50.0.0 可用（DES/3DES/AES）
- Node.js 24 可用（`des-ede3-ecb`、`aes-128-ecb` 等）
- 其他 dump 在 `C:\工具Tools\PCR532\dumpfiles\`；PCR532 软件在同目录

## 输出要求

- 在 `C:\工作面\s89\` 下写 `findings_<名字>.md`：方法、跑的搜索空间、结论、可复现脚本路径
- 若有命中：给出精确 Python 函数 + 6 样本验证结果
- 没有命中也要写"排除了什么"，避免其他人重复
- 不要修改仓库文件（`C:\Users\Lenovo\Documents\GitHub\TYYZ-ICSystemAnalysis`），只在 `C:\工作面\s89\` 工作
