# RX 7800 XT 本机配置与 Radiance 实测性能（2026-12-25）

> 本页由 AI 根据本机原始测试结果整理，属于社区实验记录，不是官方性能认证。每个表格行是单次请求结果，不是多次重复后的统计均值，也不代表回答质量评分。

## 硬件与软件

| 项目 | 本次实测环境 |
|---|---|
| CPU | AMD Ryzen 7 3800X，8 核 16 线程 |
| 系统内存 | 32 GB |
| GPU | AMD Radeon RX 7800 XT，16 GB，`gfx1101` |
| 模型 | `Qwen3.8-27B-IQ2R-L-v4`，Radiance `.rad`，11,990,364,160 字节 |
| 后端 | Radiance 2.0.0 + KVMem，Windows 原生 `gfx1101` 构建 |
| 运行库 | 独立 ROCm 10.1 |
| 测试方式 | 本机 OpenAI 兼容 API，`temperature=0`，关闭思考输出，无视觉输入 |

## 默认无草稿设置

| 设置 | 值 |
|---|---:|
| Context | 8192 tokens |
| KVMem Budget | 1024 tokens |
| Gen Reserve | 512 tokens |
| Host KV 配额（HostMiB） | 2048 MiB |
| Prefill | 256 tokens |
| KV / State | BF16 / F32 |
| GPU / 并发 | 单卡 TP1 / 单请求 C1 |
| 权重 / Embedding | `all_vram` / `vram` |
| DFlash2 / DraftTokens | 关闭 / 0 |
| CPU threads | 2 |
| 显存余量设置 | 1024 MiB |

这里的 2048 MiB 是本次 Radiance 实测的 Host KV 配额，不是其他 llama.cpp 配置中的 20 GB 内存设置；两套后端参数不能混用。

## 实测吞吐与首 token 时间

| 模式与样本 | 输入 / 输出 tokens | 输入处理 Prefill | 解码／吐字 Decode | 首 token 时间 |
|---|---:|---:|---:|---:|
| 无草稿，短回答 | 22 / 48 | 88.40 tokens/s | **23.33 tokens/s** | 0.251 s |
| 无草稿，中长回答 | 41 / 205 | 124.33 tokens/s | **21.09 tokens/s** | 0.333 s |
| 无草稿，5688-token 精确召回 | 5688 / 13 | 553.80 tokens/s | **24.89 tokens/s** | 10.274 s |
| DFlash2，短回答 | 22 / 48 | 65.05 tokens/s | 20.28 tokens/s | 0.340 s |
| DFlash2，中长回答 | 41 / 247 | 110.81 tokens/s | 14.35 tokens/s | 0.372 s |
| DFlash2，5688-token 精确召回 | 5688 / 13 | 445.67 tokens/s | 15.82 tokens/s | 12.765 s |

在这台机器和这组设置下，无草稿解码实测范围为 **21.09～24.89 tokens/s**。日常文本生成可粗略理解为约 **21～24 tokens/s**，但输入长度、回答长度、思考模式、后台程序和后续版本都会改变结果。5688-token 召回样本中的隐藏索引码回答正确；这只是功能样本，不构成完整质量检测。

DFlash2 的三组对照均慢于无草稿，因此本机默认保持关闭。长输入的 Prefill 数字不能与短输入直接作等比例比较；首 token 时间同时受输入处理和调度影响。

## 资源观测

测试期间使用 Windows 全卡计数器采样，因此包含当时其他程序的占用，不是仅统计后端进程。

| 模式 | 全卡专用显存峰值 | 最低全卡空闲显存 | 最低系统可用内存 |
|---|---:|---:|---:|
| 无草稿三组样本 | 13.477～13.645 GiB | 2.339 GiB 或更高 | 11.879 GiB 或更高 |
| DFlash2 三组样本 | 14.805～14.999 GiB | 0.986 GiB 或更高 | 11.267 GiB 或更高 |

这些数值只描述上述样本。更长上下文、更多并发、视觉输入或提高 Host KV 配额会改变资源需求。持续稳定性、固定质量题组和跨电脑便携验证仍未完成。
