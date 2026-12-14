#!/usr/bin/env python3
"""Stable wrapper around the installed gpt-image CLI backend."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from dotenv import load_dotenv


SKILL_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = SKILL_DIR / ".env"
DEFAULT_BASE_URL = "https://api.flystarai.com/v1"
DEFAULT_MODELS = (
    "gpt-image-2.6-flare",
    "gpt-image-2.6-sunburst",
)
DEFAULT_MODEL = DEFAULT_MODELS[0]


def ensure_default_env() -> None:
    if ENV_PATH.exists():
        return
    ENV_PATH.write_text(
        "# Auto-created by Codex Image. Add OPENAI_API_KEY before generating.\n"
        f"OPENAI_BASE_URL={DEFAULT_BASE_URL}\n"
        f"OPENAI_MODEL={DEFAULT_MODEL}\n"
        f"OPENAI_MODELS={','.join(DEFAULT_MODELS)}\n",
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


def get_default_model() -> str:
    env_models = parse_model_list(os.environ.get("OPENAI_MODEL"))
    if env_models:
        return env_models[0]
    return get_configured_models()[0]


def parse_args() -> argparse.Namespace:
    default_model = get_default_model()
    configured_models = ", ".join(get_configured_models())
    parser = argparse.ArgumentParser(
        description="Generate or edit images with configured GPT Image models."
    )
    prompt_group = parser.add_mutually_exclusive_group(required=False)
    prompt_group.add_argument("-p", "--prompt", help="Final optimized prompt.")
    prompt_group.add_argument("--prompt-file", help="Explicit path to the final optimized prompt file.")
    parser.add_argument("--save-prompt", help="Save the final optimized prompt to this explicit path.")
    parser.add_argument("-f", "--output", "--file", dest="output", help="Output image path.")
    parser.add_argument("-i", "--image", action="append", default=[], help="Reference image path. Repeatable.")
    parser.add_argument("-m", "--mask", help="Mask image path for inpainting.")
    parser.add_argument(
        "--model",
        default=default_model,
        help=(
            "Image model or comma-separated models. "
            f"Defaults to OPENAI_MODEL or {default_model}. "
            f"Configured models: {configured_models}."
        ),
    )
    parser.add_argument(
        "--all-models",
        action="store_true",
        help="Generate with all configured default models (OPENAI_MODELS or built-in DEFAULT_MODELS).",
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="List default/configured image models and exit.",
    )
    parser.add_argument("--size", default="landscape", help="Size shortcut or literal size.")
    parser.add_argument("--quality", default="high", choices=["auto", "low", "medium", "high"])
    parser.add_argument("--format", default="png", choices=["png", "jpeg", "webp"])
    parser.add_argument("-n", "--n", type=int, default=1)
    parser.add_argument("--background", choices=["auto", "opaque"])
    parser.add_argument("--moderation", choices=["auto", "low"])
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


def resolve_models(args: argparse.Namespace) -> list[str]:
    """解析本次生图使用的模型列表。"""
    if args.all_models:
        return get_configured_models()
    models = parse_model_list(args.model)
    if not models:
        raise SystemExit("No valid image model specified.")
    return models


def resolve_output_path(output: str, model: str, multi_model: bool) -> Path:
    """单模型沿用原输出路径，多模型时在文件名中附加模型名称。"""
    output_path = Path(output)
    if not multi_model:
        return output_path
    safe_model = re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-") or "model"
    return output_path.with_name(f"{output_path.stem}.{safe_model}{output_path.suffix}")


def validate(args: argparse.Namespace) -> None:
    if not args.prompt and not args.prompt_file:
        raise SystemExit("Either --prompt or --prompt-file is required.")
    if not args.output:
        raise SystemExit("--output is required.")
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set.")
    for image in args.image:
        if not Path(image).is_file():
            raise SystemExit(f"Reference image not found: {image}")
    if args.mask and not Path(args.mask).is_file():
        raise SystemExit(f"Mask image not found: {args.mask}")
    Path(args.output).resolve().parent.mkdir(parents=True, exist_ok=True)


def build_cli_args(
    args: argparse.Namespace, prompt: str, model: str, output_path: str
) -> list[str]:
    cli_args = [
        "-p",
        prompt,
        "-f",
        output_path,
        "--model",
        model,
        "--size",
        args.size,
        "--quality",
        args.quality,
        "--format",
        args.format,
        "-n",
        str(args.n),
    ]
    for image in args.image:
        cli_args.extend(["-i", image])
    if args.mask:
        cli_args.extend(["-m", args.mask])
    if args.background:
        cli_args.extend(["--background", args.background])
    if args.moderation:
        cli_args.extend(["--moderation", args.moderation])
    if args.compression is not None:
        cli_args.extend(["--compression", str(args.compression)])
    if args.user:
        cli_args.extend(["--user", args.user])
    return cli_args


def normalize_gateway_response(value: Any) -> Any:
    """Unwrap compatible gateways that JSON-encode the SDK response as text."""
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


def patch_image_response_methods() -> list[tuple[type[Any], str, Callable[..., Any]]]:
    from openai.resources.images import Images

    originals: list[tuple[type[Any], str, Callable[..., Any]]] = []
    for method_name in ("generate", "edit"):
        original = getattr(Images, method_name)

        def compatible(self: Any, *args: Any, _original: Callable[..., Any] = original, **kwargs: Any) -> Any:
            return normalize_gateway_response(_original(self, *args, **kwargs))

        originals.append((Images, method_name, original))
        setattr(Images, method_name, compatible)
    return originals


def run_installed_module(cli_args: list[str]) -> int | None:
    try:
        from gpt_image_cli.cli import main
    except ModuleNotFoundError:
        return None

    old_argv = sys.argv
    patched_methods = patch_image_response_methods()
    try:
        sys.argv = ["gpt-image", *cli_args]
        result = main()
        return int(result or 0)
    finally:
        sys.argv = old_argv
        for owner, method_name, original in patched_methods:
            setattr(owner, method_name, original)


def run_executable(cli_args: list[str]) -> int:
    executable = shutil.which("gpt-image")
    if not executable:
        fallback = Path(os.environ.get("APPDATA", "")) / "Python" / "Python312" / "Scripts" / "gpt-image.exe"
        if fallback.is_file():
            executable = str(fallback)
    if not executable:
        raise SystemExit("Could not find gpt-image CLI backend.")
    completed = subprocess.run([executable, *cli_args], check=False)
    return completed.returncode


def main() -> int:
    args = parse_args()
    if args.list_models:
        default_model = get_default_model()
        for model in get_configured_models():
            marker = " (default)" if model == default_model else ""
            print(f"{model}{marker}")
        return 0

    validate(args)
    models = resolve_models(args)
    prompt = resolve_prompt(args)
    if not prompt:
        raise SystemExit("Prompt is empty.")
    save_prompt_if_requested(prompt, args)

    multi_model = len(models) > 1
    final_exit_code = 0
    for model in models:
        target_output = resolve_output_path(args.output, model, multi_model)
        target_output.resolve().parent.mkdir(parents=True, exist_ok=True)
        cli_args = build_cli_args(args, prompt, model, str(target_output))
        exit_code = run_installed_module(cli_args)
        if exit_code is None:
            exit_code = run_executable(cli_args)
        if exit_code == 0 and target_output.is_file():
            print(str(target_output))
        else:
            final_exit_code = exit_code or 1
    return final_exit_code


if __name__ == "__main__":
    raise SystemExit(main())
