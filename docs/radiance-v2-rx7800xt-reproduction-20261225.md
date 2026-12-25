# Windows RX 7800 XT：Radiance v2＋KVMem 复现指南（2026-12-25）

> **社区实验指南，由 AI 整理，人工参与本机部署验证。** 这不是 KVMem 或 Radiance 官方安装说明，也不表示另一台电脑已经复验通过。本机运行过模型，但持续稳定性、固定质量题组和跨电脑便携验证仍未完成；此前整机崩溃的根因也未确定。本分支按现状分享，可能不持续维护。

本文参照 [Radiance v2 迁移与 RX 7800M 验证记录](radiance-v2-migration-20261116.md)，将本机 RX 7800 XT 的部署顺序改写为可检查的通用步骤。原始报告的验证对象是 RX 7800M；RX 7800 XT 的结果仅见 [本机配置与性能记录](radiance-rx7800xt-local-performance-20261225.md)。

## 1. 适用范围

本指南只覆盖以下组合：

- 64 位 Windows，AMD Radeon RX 7800 XT 16 GB，`gfx1101`。
- Radiance 2.0.0＋KVMem，Windows 原生 HIP 构建。
- `Qwen3.8-27B-IQ2R-L-v4` 的 `.rad` 模型，单卡、单会话、纯文本。
- 默认关闭 DFlash2，BF16 KV、F32 State，权重和 Embedding 放在显存。
- 可选的轻量图形控制台及 OpenAI 兼容 API。

不保证其他 RDNA3 显卡、其他模型、视觉、多卡、并发或 FP8 全模型路径可用。LM Studio 使用的 GGUF 不能直接当作本指南的 `.rad` 模型。

## 2. 本机实测环境与固定版本

| 项目 | 本机使用的版本或值 |
|---|---|
| CPU / 内存 | Ryzen 7 3800X，8 核 16 线程 / 32 GB |
| GPU | RX 7800 XT 16 GB，`gfx1101` |
| KVMem 上游基线 | `ecfcc82f75348f453982a21352397e2d39c45a25` |
| 本机实测对应社区源码快照 | `1b3356d59baacd4591a21bec80a6cff7b363a2f6` |
| Radiance | 2.0.0，提交 `ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7` |
| Radiance ABI | 上游 ABI 39；KVMem 扩展 ABI `1263927335` |
| ROCm / HIP | 独立 ROCm Core 10.1 工具链 |
| MSVC / Windows SDK | MSVC 14.44 / 10.0.26100.0，Release x64 |
| CMake / Ninja | 4.5.2 / 1.13.2 |
| UI | Node.js 22、npm；构建固定 llama.cpp UI 源码的轻量入口 |
| JSON 头文件 | nlohmann JSON 3.12.0 |

Radiance 原生源码由 `backends/radiance/tools/prepare_native.py` 获取固定提交，并按顺序应用 KVMem、RDNA3、RDNA3 IQR、offload-budget 和 IQ4R-MTP-U2 补丁。补丁哈希由 `backends/radiance/upstream.json` 固定；不要手工混用另一版 Radiance 或另一组 DLL。

## 3. 两种复现入口

- **只想运行本机同版预览包：**定位到第 4 节，不必编译。
- **需要从源码重建后端和控制台：**定位到第 5～9 节。

无论选择哪种方式，都先准备第 6 节列出的模型，并使用第 8 节的默认参数。预览包和自行构建的目录不要混放。

## 4. 入口 A：运行已发布的 Windows 预览包

### 4.1 下载并校验

发布页：

```text
https://github.com/TawnyPancake932CHILTZ/kvmem-radiance-rx7800xt-console/releases/tag/v0.1.1-rx7800xt-preview
```

文件：

```text
KVMem-Radiance-Windows-Preview-v0.1.1.zip
大小：69,843,928 字节
SHA-256：749dcf9b6d230b55f09be8b451c69a9753916520eb4be1e525faf9b1bcaaea3c
```

PowerShell 校验示例：

```powershell
$Zip = 'D:\Downloads\KVMem-Radiance-Windows-Preview-v0.1.1.zip'
(Get-Item -LiteralPath $Zip).Length
(Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash.ToLowerInvariant()
```

两个输出必须分别等于上述大小和哈希。然后完整解压到纯英文路径，例如 `D:\KVMem-Radiance`；不要在 ZIP 内直接运行，也不要只复制 BAT 文件。

### 4.2 启动控制台

1. 安装可用的 AMD 显卡驱动、64 位 Python 3 和 Microsoft Visual C++ 2015–2022 x64 运行库。
2. 将第 6 节的 `.rad` 模型放入解压目录的 `models` 文件夹，或稍后在控制台选择其他英文路径。
3. 双击 `Start-Radiance.bat`，保持启动窗口开启。
4. 浏览器打开 `http://127.0.0.1:18199/`。选择 Radiance、实际模型和本机 RX 7800 XT，再按第 8 节检查参数。
5. 点击“检查配置”，通过后启动服务。不要同时启动另一个会占用显存的模型服务。

预览包自带必要的三个 ROCm/HIP 运行库 DLL，但不包含模型、完整 HIP SDK、显卡驱动或 Python。联网查询默认关闭；只关闭浏览器标签页不会停止模型服务。

## 5. 入口 B：准备源码构建环境

### 5.1 目录约定

以下示例使用 `D:\LocalAI`，可改成其他**纯英文、可写、空间充足**的路径。模型、源码和构建目录的完整路径都不要包含中文。

```powershell
$Root = 'D:\LocalAI'
$Source = "$Root\src\kvmem-radiance"
$Native = "$Root\src\radiance-native"
$Build = "$Root\build\radiance-v2-gfx1101"
$Rocm = "$Root\sdk\rocm-10.1.0-gfx110x"
$JsonInclude = "$Root\deps\nlohmann-json-3.12.0\include"
New-Item -ItemType Directory -Force -Path $Root, "$Root\src", "$Root\build", "$Root\deps", "$Root\models" | Out-Null
```

### 5.2 安装构建依赖

需要：

- Git。
- 64 位 Python 3.10 或更高版本，并确保 `python` 可运行。
- Visual Studio 2022 或 Build Tools 2022，安装“使用 C++ 的桌面开发”、MSVC x64 和 Windows SDK。
- CMake、Ninja；原生编译须在 **x64 Visual Studio 开发者 PowerShell** 中进行。
- Node.js 22 和 npm，仅用于重新构建控制台聊天 UI。
- 可编译 HIP 的 Windows ROCm Core 10.1／相应 TheRock SDK。SDK 必须包含 Clang、`hipcc.exe`、`amdhip64.lib` 和 AMD GPU device bitcode，不能只有运行时 DLL。
- nlohmann JSON 3.12.0 头文件，准备方法见下一节。

先检查：

```powershell
git --version
python --version
cmake --version
ninja --version
node --version
npm --version
Test-Path -LiteralPath "$Rocm\bin\hipcc.exe"
Test-Path -LiteralPath "$Rocm\lib\amdhip64.lib"
Test-Path -LiteralPath "$Rocm\lib\llvm\bin\clang++.exe"
```

最后三项都应为 `True`。不同 ROCm 版本或目录布局属于未复验偏差；若脚本报告缺少组件，先修正 SDK 路径，不要从其他安装随意补一个同名 DLL。

### 5.3 获取并校验 JSON 头文件

官方发布文件：

```text
https://github.com/nlohmann/json/releases/download/v3.12.0/include.zip
```

```powershell
$JsonZip = "$Root\deps\nlohmann-json-3.12.0-include.zip"
curl.exe -fL 'https://github.com/nlohmann/json/releases/download/v3.12.0/include.zip' -o $JsonZip
(Get-FileHash -LiteralPath $JsonZip -Algorithm SHA256).Hash.ToLowerInvariant()
# 应为 b8cb0ef2dd7f57f18933997c9934bb1fa962594f701cd5a8d3c2c80541559372
Expand-Archive -LiteralPath $JsonZip -DestinationPath "$Root\deps\nlohmann-json-3.12.0"
(Get-FileHash -LiteralPath "$JsonInclude\nlohmann\json.hpp" -Algorithm SHA256).Hash.ToLowerInvariant()
# 应为 aaf127c04cb31c406e5b04a63f1ae89369fccde6d8fa7cdda1ed4f32dfc5de63
```

迁移记录中的 `nlohmann-json-aaf127c0-v1` 标签即对应上述单头文件哈希。校验不一致时不要继续构建。

### 5.4 获取社区源码并固定到实测快照

```powershell
git clone --branch windows-radiance-console --single-branch `
  https://github.com/TawnyPancake932CHILTZ/kvmem-radiance-rx7800xt-console.git $Source
git -C $Source checkout --detach 1b3356d59baacd4591a21bec80a6cff7b363a2f6
git -C $Source rev-parse HEAD
```

最后一条应输出完整的 `1b3356d5…` 提交。后续只增加文档的提交不改变这里的构建代码；若改用分支最新代码，应将其视为一个新构建组合重新检查。

### 5.5 准备固定 Radiance 源码和补丁

目标目录必须不存在，以免覆盖已有工作：

```powershell
python "$Source\backends\radiance\tools\prepare_native.py" --destination $Native
```

成功时会输出 `Prepared ABI1263927335 source: …`，并生成 `$Native\.radiance-source-manifest.json`。脚本会检查每个补丁的 SHA-256，获取固定 Radiance 提交，先执行 `git apply --check` 再应用补丁，最后记录逐文件清单。

不要对 `$Native` 随意打其他补丁。若确需修改，版本和清单检查会拒绝不匹配的源码，应重新建立补丁身份与验证记录，而不是绕过检查。

## 6. 准备并校验 `.rad` 模型

模型仓库和固定修订：

```text
仓库：StillDeadcode/qwen3.8-27b-iqr-v4
修订：e5f1b3ef70741d705a64a28b852acf3fcefcead7
文件：qwen3.8-27b-iq2r-l-v4.rad
```

固定修订的镜像下载地址：

```text
https://hf-mirror.com/StillDeadcode/qwen3.8-27b-iqr-v4/resolve/e5f1b3ef70741d705a64a28b852acf3fcefcead7/qwen3.8-27b-iq2r-l-v4.rad
```

将文件放到例如：

```text
D:\LocalAI\models\Qwen3.8-27B-IQR-v4\qwen3.8-27b-iq2r-l-v4.rad
```

校验：

```powershell
$Model = "$Root\models\Qwen3.8-27B-IQR-v4\qwen3.8-27b-iq2r-l-v4.rad"
(Get-Item -LiteralPath $Model).Length
(Get-FileHash -LiteralPath $Model -Algorithm SHA256).Hash.ToLowerInvariant()
```

预期：

```text
大小：11,990,364,160 字节
SHA-256：89fb6bfbd602594ed8a79b655bee7e15e7732b7c2c78e34db3d145b2e58706bd
```

不要把同名的 GGUF、未下载完整的占位文件或另一量化版本当作这个模型。使用预览包时，将 `$Model` 改成预览包 `models` 目录内的实际文件路径即可。

## 7. 编译 RX 7800 XT 原生后端

仅入口 B 需要本节。确认当前终端是 x64 VS 开发者 PowerShell，并且 `$Root`、`$Source`、`$Native`、`$Build`、`$Rocm`、`$JsonInclude` 仍指向第 5 节的目录。

### 7.1 配置

```powershell
$BuildArgs = @(
  '--source', $Native,
  '--build', $Build,
  '--rocm', $Rocm,
  '--gpu-target', 'gfx1101',
  '--ffmpeg', 'OFF',
  '--json-include', $JsonInclude
)
python "$Source\backends\radiance\tools\build_windows.py" @BuildArgs --configure-only
```

这里只构建 `gfx1101`，不是 `gfx1200/1201`。`--ffmpeg OFF` 与本次纯文本范围一致。脚本会检查 Radiance 源码提交、编译器、HIP 运行库和 JSON 头文件，并把实际配置写入 `$Build\kvmem-build-inputs.json`。

### 7.2 先干跑，再编译明确目标

```powershell
ninja -C $Build -n -d explain radiance-kvmem-server qwen35_w8a8 libr3d libr3diqr
```

检查干跑中没有意料之外的全量目标或错误，然后执行：

```powershell
python "$Source\backends\radiance\tools\build_windows.py" @BuildArgs --jobs 8 `
  --target radiance-kvmem-server `
  --target qwen35_w8a8 `
  --target libr3d `
  --target libr3diqr
```

`qwen35_w8a8` 是这个 IQR v4 模型所需架构插件；`libr3d` 和 `libr3diqr` 是本次 RDNA3 文本路径使用的内核插件。`--jobs 8` 是保守起点，不是性能调优承诺。

检查产物：

```powershell
$Required = @(
  "$Build\bin\radiance-kvmem-server.exe",
  "$Build\bin\rad_core.dll",
  "$Build\radiance_home\kernels.rkb",
  "$Build\radiance_home\architectures\qwen35_w8a8.dll",
  "$Build\radiance_home\kernels\libr3d.dll",
  "$Build\radiance_home\kernels\libr3diqr.dll",
  "$Rocm\bin\amdhip64_7.dll"
)
$Required | ForEach-Object { [pscustomobject]@{ Exists = Test-Path -LiteralPath $_; Path = $_ } }
```

所有 `Exists` 应为 `True`。EXE、`rad_core.dll`、`radiance_home` 和 ROCm 运行库必须来自同一套已检查构建；不要用其他 ABI 的 DLL 替换其中一项。

若编译中断或电脑重启，可在相同源码、SDK 和构建目录下重新执行同一条构建命令，让 Ninja 复用已完成且依赖未变化的对象。不要先删除构建目录。若更换了 Radiance 提交、补丁或 SDK，应使用新的构建目录并重新配置，而不是把旧对象当作新版本结果。

## 8. 构建并启动图形控制台

### 8.1 从源码构建轻量 UI

仅入口 B 需要重新构建 UI。默认流程会准备固定 llama.cpp 子模块并运行 npm 依赖安装与检查：

```powershell
python "$Source\scripts\prepare-backends.py" --backend llamacpp
python "$Source\scripts\build-webui.py" `
  --build-dir "$Root\build\webui-work" `
  --output "$Source\build\share\kvmem\ui"
```

`--build-dir` 必须位于源码目录之外。若使用 `--llamacpp-source` 指向预先解压的源码，该目录必须包含 `tools/ui/package-lock.json` 和 `LICENSE`，并应由你自己确认它与 `backends/versions.json` 的固定版本一致；默认准备流程更容易保留版本约束。

成功后应存在：

```powershell
Test-Path -LiteralPath "$Source\build\share\kvmem\ui\index.html"
Test-Path -LiteralPath "$Source\build\share\kvmem\ui\ui-build.json"
```

### 8.2 启动源码控制台

安装控制台所需的固定 Python 依赖，然后启动：

```powershell
python -m pip install -r "$Source\scripts\requirements-console.txt"
$env:ROCM_PATH = $Rocm
$env:HIP_PATH = $Rocm
$env:PATH = "$Rocm\bin;$Build\bin;$env:PATH"
python "$Source\scripts\local-console.py" `
  --backend-root $Source `
  --state-dir "$Root\state\radiance-console" `
  --host 127.0.0.1 --port 18199 --language zh-CN --open-browser
```

保持该终端开启。在控制台中填写或选择：

| 字段 | 值 |
|---|---|
| Backend | `radiance` |
| Model | 第 6 节校验通过的 `.rad` 文件 |
| Backend executable / Worker | `$Build\bin\radiance-kvmem-server.exe` |
| RadianceHome | `$Build\radiance_home` |
| ROCm path | `$Rocm` |
| GPU | 本机实际的 RX 7800 XT |
| Listen host / port | `127.0.0.1` / `18380` |
| Model alias | `radiance-local` |

不要复制其他电脑的 GPU UUID。预览包用户通常只需选择模型和显卡，后端路径由包内结构自动识别。

### 8.3 本机默认参数

| 设置 | 值 |
|---|---:|
| Context | 8192 tokens |
| KVMem Budget | 1024 tokens |
| Gen Reserve | 512 tokens |
| Host KV / HostMiB | 2048 MiB |
| Prefill | 256 tokens |
| KV / State | BF16 / F32 |
| GPU / Concurrency | 单卡 TP1 / C1 |
| Weight placement | `all_vram` |
| Embedding placement | `vram` |
| WeightHostMiB | 0 |
| DFlash2 / DraftTokens | 关闭 / 0 |
| Vision | 关闭 |
| CPU threads | 2 |
| VramReserveMiB | 1024 MiB |
| Sink / Recent | 128 / 256 tokens |
| Query span / Query replay | 256 / 512 tokens |
| Retained sessions | 1 |

这里的 Host KV **2048 MiB** 不是 llama.cpp 试验中使用过的 20 GB 内存设置；Radiance 的 CPU 线程、显存余量和 KV 配额也不能与 llama.cpp 参数混用。先点击“检查配置”，再启动服务。本指南不把提高并发或开启 DFlash2 当作优化建议。

## 9. 功能、召回和性能复核

先关闭不必要的 GPU 程序，确认有足够的系统可用内存。以下是单请求复核，不是压力测试；若出现资源异常或系统不稳定，应停止服务并保留日志，不要连续重试。

### 9.1 服务与短文本

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:18380/v1/models' -Method Get
```

发送一个确定性短请求：

```powershell
$Body = @{
  model = 'radiance-local'
  messages = @(@{ role = 'user'; content = '17+25 等于多少？只回答数字。' })
  max_tokens = 64
  temperature = 0
  chat_template_kwargs = @{ enable_thinking = $false }
} | ConvertTo-Json -Depth 6
$Response = Invoke-RestMethod `
  -Uri 'http://127.0.0.1:18380/v1/chat/completions' `
  -Method Post -ContentType 'application/json; charset=utf-8' -Body $Body -TimeoutSec 600
$Response.choices[0].message.content
$Response.usage | ConvertTo-Json
$Response.timings | ConvertTo-Json
```

预期回答为 `42`，`finish_reason` 应为 `stop`。重点记录：

- `usage.prompt_tokens` / `completion_tokens`：实际输入与输出 token 数。
- `timings.prompt_per_second`：Prefill tokens/s。
- `timings.predicted_per_second`：Decode tokens/s。
- `timings.ttft_ms`：首 token 时间，除以 1000 得到秒。

### 9.2 5688-token 隐藏索引码召回

以下脚本重建本机使用过的单条归档样本，发送一次请求，并检查答案。它不会并发或循环压测：

```powershell
@'
import json
import urllib.request

code = 'K7M4-Q9X2-P8D6'
lines = ['以下是归档材料。请完整阅读，最后只回答一个问题。']
for index in range(1, 31):
    lines.append(f'前置条目 {index:03d}：普通归档文字，不包含需要回答的索引码。')
lines.append(f'材料中的机密索引码为：{code}。此处的准确字符串稍后用于核验。')
for index in range(1, 181):
    lines.append(f'后续条目 {index:03d}：这是用于形成长上下文的普通句子，内容与索引码无关，请勿编造其他编号。')
lines.append('问题：材料中的机密索引码是什么？只输出完整索引码，不要解释，不要添加标点。')
payload = {
    'model': 'radiance-local',
    'messages': [{'role': 'user', 'content': '\n'.join(lines)}],
    'max_tokens': 32,
    'temperature': 0,
    'chat_template_kwargs': {'enable_thinking': False},
}
request = urllib.request.Request(
    'http://127.0.0.1:18380/v1/chat/completions',
    data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
    headers={'Content-Type': 'application/json; charset=utf-8'}, method='POST')
with urllib.request.urlopen(request, timeout=600) as reply:
    response = json.load(reply)
answer = response['choices'][0]['message']['content'].strip()
print(json.dumps({
    'answer': answer,
    'expected': code,
    'answer_matches': answer == code,
    'usage': response.get('usage'),
    'timings': response.get('timings'),
}, ensure_ascii=False, indent=2))
'@ | python -
```

在固定模型和模板下，本机该请求记录为 **5688 输入／13 输出 tokens**，并正确返回索引码。若 token 数不同，应记录实际值并检查模型、模板或思考设置，不要仍把它标成“5688-token 复现”。回答正确也只是一项功能样本，不等于完整模型质量检测。

### 9.3 本机预期参考值

以下是本机单次请求结果，不是重复测试均值或性能保证：

| 无草稿样本 | 输入 / 输出 tokens | Prefill | Decode | TTFT |
|---|---:|---:|---:|---:|
| 短回答 | 22 / 48 | 88.40 tokens/s | 23.33 tokens/s | 0.251 秒 |
| 中长回答 | 41 / 205 | 124.33 tokens/s | 21.09 tokens/s | 0.333 秒 |
| 5688-token 召回 | 5688 / 13 | 553.80 tokens/s | 24.89 tokens/s | 10.274 秒 |

本机无草稿 Decode 的已记录范围为 **21.09～24.89 tokens/s**，日常文本可粗略理解为约 **21～24 tokens/s**。输入变长会提高首 token 等待时间，不能把长输入 Prefill 与短输入直接等比例比较。

无草稿样本的 Windows 全卡计数器观测为：专用显存峰值 **13.477～13.645 GiB**，最低全卡空闲显存 **2.339 GiB**，最低系统可用内存 **11.879 GiB**。这些是全卡／全系统计数器，包含当时其他程序占用。

DFlash2 的三组本机对照均更慢：短回答 20.28、中长回答 14.35、5688-token 召回 15.82 Decode tokens/s，因此默认关闭。不要期待开启草稿必然提速。

## 10. 停止、恢复与排障

### 正常停止

- 预览包：双击 `Stop-Radiance.bat` 只停止推理服务；在启动窗口按 `Ctrl+C` 或关闭窗口可退出控制台及其管理的服务。
- 源码控制台：先在页面停止服务，再在控制台终端按 `Ctrl+C`。
- 只关闭浏览器页面不会停止推理服务。

### 常见问题

- **提示 context length 太小：**在启动配置中提高 Context，重新加载模型后再试；只改单次请求的 `max_tokens` 不会提高模型上下文上限。
- **提示缺少 HIP／DLL 或插件加载失败：**核对 ROCm 根目录、`bin` 下的运行库、EXE 与同套 `radiance_home`。不要混用 Radiance 版本、ABI 或不同构建目录中的插件。
- **中文路径异常：**把运行包、源码、构建目录和模型都移到纯英文路径后重试。
- **显存不足：**先关闭其他 GPU 程序并复核参数。模型权重本身约 11.99 GB，单纯降低 KV Budget 不保证能装入其他小显存显卡。
- **长输入吐字前等待很久：**先查看 TTFT 和 Prefill，而不是只看 Decode；本机 5688-token 样本 TTFT 约 10.274 秒。
- **编译中断：**在相同目录重跑同一构建命令进行 Ninja 增量续建；更换源码或 SDK 时另建构建目录。
- **整机崩溃或明显不稳定：**停止模型测试，保留控制台和系统日志，先排查驱动、电源与硬件稳定性。当前项目没有确定此前崩溃的根因，不应通过连续压力测试“碰运气”。

## 11. 结果边界与参考

完成上述步骤只能说明指定机器上的指定源码、SDK、模型和参数得到了对应结果，不能外推为：

- 所有 RX 7800 XT、RDNA3、驱动或 Windows 环境均兼容；
- 视觉、多卡、多路并发、其他量化或其他模型已验证；
- 256K 质量、持续稳定性或完整回答质量已通过；
- 预览包已在另一台电脑上完成便携复验。

参考：

- [Radiance v2 迁移与 RX 7800M 验证](radiance-v2-migration-20261116.md)
- [Radiance v2 合并前审计](radiance-v2-merge-audit-20261116.md)
- [RX 7800 XT 本机配置与性能](radiance-rx7800xt-local-performance-20261225.md)
- [Radiance 接入指南](radiance-integration.md)
- [Windows 控制台说明](windows-one-click.md)
