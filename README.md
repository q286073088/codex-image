# Codex Image

Codex Image 是一个用于图片生成和编辑的 Codex skill。它会先把自然语言需求整理成生产提示词，再通过本地 API 调用 GPT Image 2.6 系列模型（默认支持 `gpt-image-2.6-flare`、`gpt-image-2.6-sunburst`），支持文生图、参考图编辑、局部重绘、UI/原型图、海报，以及 HTML 或大型原型画布切图后的编辑。

项目仓库：[q286073088/codex-image](https://github.com/q286073088/codex-image.git)

## 安装

### 1. 获取 skill

```bash
git clone https://github.com/q286073088/codex-image.git \
  ~/.codex/skills/codex-image
```

如果本地已经有同名目录，直接更新：

```bash
cd ~/.codex/skills/codex-image
git pull origin main
```

重启 Codex 后，skill 会以 `$codex-image` 的名称被发现。

### 2. 安装 Python 依赖

```bash
python3 -m pip install python-dotenv openai pillow numpy playwright
python3 -m playwright install chromium
```

生图还需要可用的 `gpt-image` CLI 后端。`scripts/run_gpt_image.py` 支持以下任一方式：

- Python 中可导入 `gpt_image_cli` 模块；
- 系统 PATH 中存在 `gpt-image` 可执行文件。

请按你使用的后端发行方式安装该 CLI，并确保它能在当前 Python 或 shell 环境中运行。

### 3. 配置 API

在 skill 根目录创建 `.env`：

```dotenv
OPENAI_API_KEY=你的生图 API Key
OPENAI_BASE_URL=https://api.flystarai.com/v1
OPENAI_MODEL=gpt-image-2.6-flare
OPENAI_MODELS=gpt-image-2.6-flare,gpt-image-2.6-sunburst
```

- `OPENAI_BASE_URL`：默认生图网关地址为 `https://api.flystarai.com/v1`。
- `OPENAI_MODEL`：默认主模型，未设置时取 `OPENAI_MODELS` 的第一个模型（默认为 `gpt-image-2.6-flare`）。
- `OPENAI_MODELS`：默认支持的图片模型列表（英文逗号分隔），内置支持 `gpt-image-2.6-flare` 和 `gpt-image-2.6-sunburst`，也可按需增删。

首次运行 `scripts/run_gpt_image.py` 时，如果 `.env` 不存在，脚本会自动创建它，并写入默认网关和模型；已有 `.env` 不会被覆盖。`OPENAI_API_KEY` 仍需手动填写。

脚本会自动加载 skill 根目录的 `.env`，但进程环境变量优先级更高。`.gitignore` 已忽略 `.env`，请勿将包含真实 `OPENAI_API_KEY` 的 `.env` 提交到公开仓库。

## 使用

### 查看默认/已配置的模型

```bash
python scripts/run_gpt_image.py --list-models
```

### 文生图

```bash
python scripts/run_gpt_image.py \
  --prompt "一张高保真的中文电商首页原型图，桌面端横向布局，清晰导航和商品卡片" \
  --save-prompt outputs/gpt-image/prompts/home.prompt.md \
  --output outputs/gpt-image/home.png \
  --size landscape --quality high
```

### 指定模型或多模型生成

指定单个模型：

```bash
python scripts/run_gpt_image.py \
  --model gpt-image-2.6-sunburst \
  --prompt "一张高保真的中文电商首页原型图，桌面端横向布局，清晰导航和商品卡片" \
  --output outputs/gpt-image/home.png \
  --size landscape --quality high
```

同时使用多个模型生成对比（传逗号分隔的 `--model` 或 `--all-models`），脚本会在输出文件名中自动附加模型名（如 `home.gpt-image-2.6-flare.png`、`home.gpt-image-2.6-sunburst.png`）：

```bash
python scripts/run_gpt_image.py \
  --all-models \
  --prompt "一张高保真的中文电商首页原型图，桌面端横向布局，清晰导航和商品卡片" \
  --output outputs/gpt-image/home.png \
  --size landscape --quality high
```

### 参考图编辑

```bash
python scripts/run_gpt_image.py \
  --prompt-file outputs/gpt-image/prompts/edit.prompt.md \
  --output outputs/gpt-image/edit.png \
  --image input.png \
  --size landscape --quality high
```

修改请求默认保留未指定区域。提示词中应明确写出需要修改和必须保留的内容。

### 局部重绘

先创建 mask，再执行编辑：

```bash
python scripts/make_mask.py \
  --image input.png \
  --output mask.png \
  --rect x,y,width,height

python scripts/run_gpt_image.py \
  --prompt-file outputs/gpt-image/prompts/inpaint.prompt.md \
  --output outputs/gpt-image/inpaint.png \
  --image input.png \
  --mask mask.png \
  --size landscape --quality high
```

mask 中不透明白色区域保留，透明区域会被重绘。

### HTML 或大型画布切图

HTML 原型：

```bash
python scripts/slice_html_prototype.py \
  --html prototype/index.html \
  --output-dir outputs/gpt-image/html-slices/demo \
  --mode auto \
  --viewport 1440x1200
```

大型原型画布：

```bash
python scripts/slice_image_prototype.py \
  --image prototype-board.png \
  --output-dir outputs/gpt-image/image-slices/demo \
  --mode phone \
  --prefix screen
```

切图脚本会生成 PNG、overview 和 `slices.json`。先查看 overview，再根据 manifest 选择目标 PNG，进入参考图编辑流程。

## 默认约定

- 默认网关：`https://api.flystarai.com/v1`
- 默认支持模型：`gpt-image-2.6-flare`（默认主模型）、`gpt-image-2.6-sunburst`
- 默认格式：`png`
- 最终图片质量：`high`
- 横向网页、桌面原型、横版海报使用 `landscape`
- 手机界面、竖版海报使用 `portrait`
- 简单测试或社交图片使用 `square`

每次生成都应保存明确的 prompt 文件和输出图片，并在结果中报告图片路径、prompt 路径、模型、尺寸、质量及生成模式。

## 校验

校验 skill 结构：

```bash
python ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py \
  ~/.codex/skills/codex-image
```

检查脚本语法和 CLI 参数：

```bash
python3 -m py_compile scripts/*.py
python3 scripts/run_gpt_image.py --help
```

更完整的工作流规则和提示词模板分别见 [SKILL.md](SKILL.md) 与 [references/prompt-patterns.md](references/prompt-patterns.md)。
