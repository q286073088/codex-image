---
name: codex-image
description: "用于图片生成、参考图编辑、局部重绘、UI/原型图、海报，以及 HTML 或大型原型画布切图后的图片编辑。先把需求整理成生产提示词，再通过配置的 OpenAI 兼容 API 网关使用 GPT Image 2.6 系列模型（如 gpt-image-2.6-flare、gpt-image-2.6-sunburst）完成并交付可验证的图片结果。"
---

# Codex Image

## 核心目标

把用户的意图和素材转换为一个明确的图片交付物：

`需求 + 素材 -> 模式 -> 提示词 -> 必要的切图/mask -> 生成或编辑 -> 验证与报告`

所有规则都服务于这条链路。不要为了不存在的场景增加抽象，也不要新写一次性生图脚本。

## 项目与配置

源码仓库：[q286073088/codex-image](https://github.com/q286073088/codex-image.git)。本技能的脚本和模板以该仓库为准。

在本技能目录的 `.env` 中配置 API：

```dotenv
OPENAI_API_KEY=你的生图 API Key
OPENAI_BASE_URL=https://api.flystarai.com/v1
OPENAI_MODELS=gpt-image-2.6-flare,gpt-image-2.6-sunburst
# 可选：强制固定所有任务使用的模型
# OPENAI_MODEL=gpt-image-2.6-flare
```

- `OPENAI_API_KEY` 必填；默认 API 网关为 `https://api.flystarai.com/v1`。
- 默认支持多个图片模型：`gpt-image-2.6-flare` 与 `gpt-image-2.6-sunburst`，调用时按场景选择其中一个：
  - **文生图（生成新图）**：推荐使用 `gpt-image-2.6-flare`。
  - **参考图编辑 / 局部重绘（编辑）**：推荐使用 `gpt-image-2.6-sunburst`。
- 可通过 `--model` 显式指定模型；未传 `--model` 且未设置 `OPENAI_MODEL` 时，脚本会根据是否传入 `--image` / `--mask` 自动选用 `gpt-image-2.6-sunburst`（编辑）或 `gpt-image-2.6-flare`（生成）。可用 `--list-models` 查看支持列表。
- 如果 `.env` 不存在，`scripts/run_gpt_image.py` 会自动创建它，并写入默认网关和模型；已有 `.env` 不覆盖。
- 脚本自动加载 `<skill-dir>/.env`，进程环境变量优先。
- 仓库地址是源码地址，不是 `OPENAI_BASE_URL`。
- 不要在日志、提示词或命令输出中打印 API Key。将 `.env` 提交到公开仓库会暴露密钥。

## 主流程

### 1. 判断输入和意图

先回答两个问题：

| 输入 | 用户意图 | 执行模式 |
| --- | --- | --- |
| 无图片 | 生成新图 | 文生图 |
| 有图片 | 添加、删除、替换或微调局部内容 | 参考图编辑；目标明确时使用 mask |
| 有图片 | 重做页面、换风格或自由探索 | 参考图重设计；不使用紧 mask |
| HTML/网页原型 | 编辑渲染结果 | 先切 HTML，再编辑选中的 PNG |
| 大型原型画布 | 编辑其中一个屏幕或模块 | 先切画布，再编辑选中的 PNG |

修改请求若没有明确说“重设计”，默认使用保守编辑：保留未请求的内容。

### 2. 写生产提示词

提示词只写模型需要执行的内容，至少包含：

- 主题、目的和视觉媒介：UI、海报、产品图、照片、插画等。
- 构图、层级、组件、设备或画布比例。
- 必须出现的文字，尤其是中文 UI 文案。
- 风格、颜色、光线、材质、镜头和氛围。
- 输出限制：保留什么、修改什么、禁止什么。

UI/原型图必须有真实中文文案、清晰层级、合理间距和可读字体；不要使用乱码、占位符或无意义装饰。不要在提示词中解释提示词。

### 3. 准备素材

- 参考图：确认文件存在，识别要保留和要修改的区域。
- 局部修改：用 `scripts/make_mask.py` 创建 mask。白色不变，透明区域重绘；文字修改应覆盖整个文字容器。
- 多区域修改：为每个区域传一个 `--rect`；区域相互影响时分步编辑并保存中间结果。
- HTML：用 `scripts/slice_html_prototype.py` 渲染并切图，读取 manifest，选择目标 slice。
- 大型画布：用 `scripts/slice_image_prototype.py`，先查看 overview，再按 manifest 选择目标 slice。移动端画布优先 `phone`，普通模块使用 `module`。

如果目标区域有多个合理解释，先澄清一次或生成低成本标注预览，不要直接消耗生图额度。

### 4. 执行与交付

统一使用 `scripts/run_gpt_image.py`。生成前必须把最终提示词保存到明确的 prompt 文件；prompt 与图片使用相同 basename。

默认输出：

- 网关：`https://api.flystarai.com/v1`
- 模型：生成推荐 `gpt-image-2.6-flare`，编辑推荐 `gpt-image-2.6-sunburst`（每次按任务选择其中一个）
- 格式：`png`
- 最终图质量：`high`
- 横向网页、桌面原型、海报：`landscape`
- 手机界面、竖版海报：`portrait`
- 简单测试或社交图：`square`

完成后报告：图片路径、prompt 路径、模型、尺寸、质量，以及文生图或编辑模式。HTML/画布任务默认交付 PNG，不自动修改原 HTML。

只使用本技能内置的 `scripts/run_gpt_image.py`（纯 Python 标准库直接发起 HTTP 请求调用兼容 API）；本项目源码以 `q286073088/codex-image` 仓库为准，不依赖任何第三方 skill、外部 `openai` SDK 或 `gpt-image-cli` 后端。不要调用宿主环境自带的生图工具，也不要为单次任务另写生图脚本。

## 场景差异

### 新图或新原型

先从需求提取目标用户、场景、平台、核心任务、数据对象和页面状态，再决定信息架构，最后选择视觉方向。没有参考图时可选择：生产级产品 UI、编辑型设计、沉浸式空间、动效概念或领域原生风格。

### 参考图修改

先观察布局、导航、组件层级、色彩、字体、间距和现有文案。提示词必须写清楚“只修改目标区域，保留其余区域”。用户没有提出新风格时，沿用原图的视觉语言。

### HTML 或大型画布

先渲染或查看切图结果，再决定编辑目标；不要只凭源代码猜测视觉结果。使用 `references/prompt-patterns.md` 中的对应模板组织提示词。

### 创意方向

只有用户要求更大胆、更高级、电影感、沉浸式或多方向探索时才提高创意强度。创意应服务于产品意图，避免默认紫色渐变、随机霓虹、无意义数据卡片、过度圆角和乱码。

## 命令

查看默认/已配置模型：

```bash
python "<skill-dir>/scripts/run_gpt_image.py" --list-models
```

直接生成并保存提示词（文生图推荐 `gpt-image-2.6-flare`）：

```bash
python "<skill-dir>/scripts/run_gpt_image.py" \
  --model gpt-image-2.6-flare \
  --prompt "最终生产提示词" \
  --save-prompt "outputs/gpt-image/prompts/result.prompt.md" \
  --output "outputs/gpt-image/result.png" \
  --size landscape --quality high
```

长提示词先写入文件，再使用精确路径：

```bash
python "<skill-dir>/scripts/run_gpt_image.py" \
  --model gpt-image-2.6-flare \
  --prompt-file "outputs/gpt-image/prompts/result.prompt.md" \
  --output "outputs/gpt-image/result.png" \
  --size landscape --quality high
```

参考图编辑（编辑推荐 `gpt-image-2.6-sunburst`）：

```bash
python "<skill-dir>/scripts/run_gpt_image.py" \
  --model gpt-image-2.6-sunburst \
  --prompt-file "outputs/gpt-image/prompts/edit.prompt.md" \
  --output "outputs/gpt-image/edit.png" \
  --image "input.png" --size landscape --quality high
```

局部重绘（编辑推荐 `gpt-image-2.6-sunburst`）：

```bash
python "<skill-dir>/scripts/make_mask.py" \
  --image "input.png" --output "mask.png" --rect x,y,w,h

python "<skill-dir>/scripts/run_gpt_image.py" \
  --model gpt-image-2.6-sunburst \
  --prompt-file "outputs/gpt-image/prompts/inpaint.prompt.md" \
  --output "outputs/gpt-image/inpaint.png" \
  --image "input.png" --mask "mask.png" --size landscape --quality high
```

HTML 切图：

```bash
python "<skill-dir>/scripts/slice_html_prototype.py" \
  --html "prototype/index.html" \
  --output-dir "outputs/gpt-image/html-slices/<name>" \
  --mode auto --viewport 1440x1200
```

大型画布切图：

```bash
python "<skill-dir>/scripts/slice_image_prototype.py" \
  --image "prototype-board.png" \
  --output-dir "outputs/gpt-image/image-slices/<name>" \
  --mode phone --prefix "screen"
```

切图后，使用 manifest 中的 PNG 进入参考图编辑流程。

## 生成前检查

- 确认 `OPENAI_API_KEY` 已设置且不是占位符（如 `xxxxx`），但不要打印值。
- 使用网关时确认 `OPENAI_BASE_URL` 正确。
- 使用 `--prompt-file` 时确认该文件存在且内容非空。
- 编辑时确认所有 `--image` 和 `--mask` 路径存在。
- HTML 切图前确认输入可访问且 Playwright/Chromium 可用。
- 画布切图后确认 overview，再选择 slice。
- 高成本或目标不清晰时最多询问一个关键问题。

认证失败时检查 API Key 或网关，不要重复重试。参数解析失败时改用 wrapper，并避免直接在 shell 中拼接长中文提示词。若高质量生成超时，先检查目标文件是否已经生成，再决定是否重试。

## 参考模板

需要写 HTML、原型或创意探索提示词时，读取 `references/prompt-patterns.md`。它只存放可复用的提示词骨架；核心执行规则以本文件为准。
