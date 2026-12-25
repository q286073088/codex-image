#!/usr/bin/env python3
"""Self-contained image generation and editing client using the official OpenAI SDK."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dotenv import load_dotenv
from openai import APIError, OpenAI


SKILL_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = SKILL_DIR / ".env"
DEFAULT_BASE_URL = "https://api.flystarai.com/v1"
DEFAULT_GENERATE_MODEL = "gpt-image-2.6-flare"
DEFAULT_EDIT_MODEL = "gpt-image-2.6-sunburst"
DEFAULT_MODELS = (
    DEFAULT_GENERATE_MODEL,
    DEFAULT_EDIT_MODEL,
)

SIZE_SHORTCUTS: dict[str, str] = {
    "1k": "1024x1024",
    "2k": "2048x2048",
    "4k": "3840x2160",
    "portrait": "1024x1536",
    "landscape": "1536x1024",
    "square": "1024x1024",
    "wide": "2048x1152",
    "tall": "2160x3840",
}


def ensure_default_env() -> None:
    if ENV_PATH.exists():
        return
    ENV_PATH.write_text(
        "# Auto-created by Codex Image. Add OPENAI_API_KEY before generating.\n"
        f"OPENAI_BASE_URL={DEFAULT_BASE_URL}\n"
        f"OPENAI_MODELS={','.join(DEFAULT_MODELS)}\n"
        f"# Optional override for all tasks:\n"
        f"# OPENAI_MODEL={DEFAULT_GENERATE_MODEL}\n",
        encoding="utf-8",
    )
    ENV_PATH.chmod(0o600)


ensure_default_env()
load_dotenv(ENV_PATH, override=False)


def parse_model_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    models: list[str] = []
    for item in raw.split(","):
        name = item.strip()
        if name and name not in models:
            models.append(name)
    return models


def get_configured_models() -> list[str]:
    configured = parse_model_list(os.environ.get("OPENAI_MODELS"))
    return configured or list(DEFAULT_MODELS)


def resolve_size(value: str) -> str:
    return SIZE_SHORTCUTS.get(value.strip().lower(), value.strip())


def model_rejects_input_fidelity(model: str) -> bool:
    """GPT Image 2 / 2.6 系列接口不支持 input_fidelity 参数。"""
    return model.strip().lower().startswith("gpt-image-2")


def filter_none(payload: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in payload.items() if v is not None}


def parse_args() -> argparse.Namespace:
    configured_models = ", ".join(get_configured_models())
    parser = argparse.ArgumentParser(
        description="Generate or edit images directly via OpenAI-compatible image API."
    )
    prompt_group = parser.add_mutually_exclusive_group(required=False)
    prompt_group.add_argument("-p", "--prompt", help="Final optimized prompt.")
    prompt_group.add_argument("--prompt-file", help="Explicit path to the final optimized prompt file.")
    parser.add_argument("--save-prompt", help="Save the final optimized prompt to this explicit path.")
    parser.add_argument("-f", "--output", "--file", dest="output", help="Output image path.")
    parser.add_argument("-i", "--image", action="append", default=[], help="Reference image path. Repeatable.")
    parser.add_argument("-m", "--mask", help="Mask image path for inpainting (requires --image).")
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "Image model to use. Defaults to OPENAI_MODEL if set; otherwise "
            f"{DEFAULT_GENERATE_MODEL} for generation or {DEFAULT_EDIT_MODEL} for editing. "
            f"Available: {configured_models}."
        ),
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="List supported image models and recommendations, then exit.",
    )
    parser.add_argument("--size", default="landscape", help="Size shortcut or literal size.")
    parser.add_argument("--quality", default="high", choices=["auto", "low", "medium", "high"])
    parser.add_argument("--format", default="png", choices=["png", "jpeg", "webp"])
    parser.add_argument("-n", "--n", type=int, default=1)
    parser.add_argument("--background", choices=["auto", "opaque"])
    parser.add_argument("--moderation", choices=["auto", "low"])
    parser.add_argument("--input-fidelity", choices=["low", "high"])
    parser.add_argument("--compression", type=int)
    parser.add_argument("--user")
    return parser.parse_args()


def resolve_prompt(args: argparse.Namespace) -> str:
    if args.prompt_file:
        prompt_path = Path(args.prompt_file)
        if not prompt_path.is_file():
            raise SystemExit(f"Prompt file not found: {prompt_path}")
        return prompt_path.read_text(encoding="utf-8").strip()
    return str(args.prompt).strip()


def save_prompt_if_requested(prompt: str, args: argparse.Namespace) -> None:
    if not args.save_prompt:
        return
    prompt_path = Path(args.save_prompt).resolve()
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(prompt.rstrip() + "\n", encoding="utf-8")


def resolve_model(args: argparse.Namespace) -> str:
    """解析本次生图使用的模型：优先命令行参数，其次环境变量，否则按生成/编辑场景自动选择。"""
    if args.model:
        return args.model.strip()
    env_model = os.environ.get("OPENAI_MODEL", "").strip()
    if env_model:
        return env_model
    is_edit = bool(args.image or args.mask)
    return DEFAULT_EDIT_MODEL if is_edit else DEFAULT_GENERATE_MODEL


PLACEHOLDER_KEYS = {"", "xxxxx", "your-api-key", "your_api_key", "你的生图 api key"}


def validate(args: argparse.Namespace) -> None:
    if not args.prompt and not args.prompt_file:
        raise SystemExit("Either --prompt or --prompt-file is required.")
    if not args.output:
        raise SystemExit("--output is required.")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key or api_key.lower() in PLACEHOLDER_KEYS:
        raise SystemExit(
            "OPENAI_API_KEY is missing or still set to a placeholder. "
            "Please configure a real API key in .env or environment variables."
        )
    if args.mask and not args.image:
        raise SystemExit("--mask requires at least one --image.")
    for image in args.image:
        if not Path(image).is_file():
            raise SystemExit(f"Reference image not found: {image}")
    if args.mask and not Path(args.mask).is_file():
        raise SystemExit(f"Mask image not found: {args.mask}")
    Path(args.output).resolve().parent.mkdir(parents=True, exist_ok=True)


def normalize_gateway_response(value: Any) -> Any:
    """兼容中转网关返回 JSON 字符串、Data URI、URL 文本或纯 Base64 的响应格式。"""
    for _ in range(2):
        if not isinstance(value, str):
            break
        text = value.strip()
        try:
            value = json.loads(text)
            continue
        except json.JSONDecodeError:
            pass

        if text.startswith("data:image/") and ";base64," in text:
            return SimpleNamespace(data=[SimpleNamespace(b64_json=text.split(";base64,", 1)[1])])
        url_match = re.search(r"https?://[^\s)\]>'\"]+", text)
        if url_match:
            return SimpleNamespace(data=[SimpleNamespace(url=url_match.group(0))])
        if len(text) > 100 and re.fullmatch(r"[A-Za-z0-9+/=\r\n]+", text):
            return SimpleNamespace(data=[SimpleNamespace(b64_json=text.replace("\r", "").replace("\n", ""))])
        raise ValueError(f"Unsupported text image response ({len(text)} chars): {text[:120]!r}")
    if not isinstance(value, dict):
        return value

    data = value.get("data") or []
    normalized_data = [SimpleNamespace(**item) if isinstance(item, dict) else item for item in data]
    return SimpleNamespace(data=normalized_data)


def create_client() -> OpenAI:
    """初始化 OpenAI 客户端；未显式清空时使用默认生图网关。"""
    api_key = os.environ["OPENAI_API_KEY"]
    if "OPENAI_BASE_URL" in os.environ:
        base_url = os.environ["OPENAI_BASE_URL"].strip() or None
    else:
        base_url = DEFAULT_BASE_URL
    return OpenAI(api_key=api_key, base_url=base_url, timeout=300.0)


def call_image_api(client: OpenAI, args: argparse.Namespace, prompt: str, model: str) -> Any:
    """根据是否提供参考图直接调用 generate 或 edit 接口。"""
    size = resolve_size(args.size)
    if not args.image:
        payload = filter_none({
            "model": model,
            "prompt": prompt,
            "size": size,
            "quality": args.quality,
            "n": args.n,
            "background": args.background,
            "moderation": args.moderation,
            "output_format": args.format,
            "output_compression": args.compression,
            "user": args.user,
        })
        return normalize_gateway_response(client.images.generate(**payload))

    input_fidelity = args.input_fidelity
    if input_fidelity and model_rejects_input_fidelity(model):
        input_fidelity = None

    image_handles = [Path(p).open("rb") for p in args.image]
    mask_handle = Path(args.mask).open("rb") if args.mask else None
    try:
        payload = filter_none({
            "model": model,
            "image": image_handles,
            "mask": mask_handle,
            "prompt": prompt,
            "size": size,
            "quality": args.quality,
            "n": args.n,
            "background": args.background,
            "input_fidelity": input_fidelity,
            "output_format": args.format,
            "output_compression": args.compression,
            "user": args.user,
        })
        return normalize_gateway_response(client.images.edit(**payload))
    finally:
        for handle in image_handles:
            handle.close()
        if mask_handle is not None:
            mask_handle.close()


def write_outputs(response: Any, output: str) -> list[Path]:
    """将返回的图片数据写入本地磁盘并返回实际输出路径列表。"""
    data = getattr(response, "data", None) or []
    if not data:
        raise RuntimeError("Image API returned no image data.")

    out_path = Path(output)
    out_path.resolve().parent.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    total = len(data)

    for index, item in enumerate(data, start=1):
        b64 = getattr(item, "b64_json", None)
        url = getattr(item, "url", None)
        if b64:
            raw = base64.b64decode(b64)
        elif url:
            req = urllib.request.Request(url, headers={"User-Agent": "codex-image/1.0"})
            with urllib.request.urlopen(req, timeout=300) as resp:
                raw = resp.read()
        else:
            raise RuntimeError(f"Response item {index} contains neither b64_json nor url.")

        if total == 1:
            target = out_path
        else:
            target = out_path.with_name(f"{out_path.stem}-{index}{out_path.suffix}")
        target.write_bytes(raw)
        written.append(target)

    return written


def main() -> int:
    args = parse_args()
    if args.list_models:
        for model in get_configured_models():
            notes: list[str] = []
            if model == DEFAULT_GENERATE_MODEL:
                notes.append("recommended for generation")
            if model == DEFAULT_EDIT_MODEL:
                notes.append("recommended for editing")
            suffix = f" ({', '.join(notes)})" if notes else ""
            print(f"{model}{suffix}")
        return 0

    validate(args)
    model = resolve_model(args)
    prompt = resolve_prompt(args)
    if not prompt:
        raise SystemExit("Prompt is empty.")
    save_prompt_if_requested(prompt, args)

    client = create_client()
    try:
        response = call_image_api(client, args, prompt, model)
        written_paths = write_outputs(response, args.output)
    except APIError as exc:
        print(f"Image API error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Failed to generate/save image: {exc}", file=sys.stderr)
        return 1

    for path in written_paths:
        print(str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
