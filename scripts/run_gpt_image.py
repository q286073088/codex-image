#!/usr/bin/env python3
"""Self-contained image generation and editing client using only Python stdlib."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any


SKILL_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = SKILL_DIR / ".env"
DEFAULT_BASE_URL = "https://api.flystarai.com/v1"
OPENAI_OFFICIAL_BASE_URL = "https://api.openai.com/v1"
DEFAULT_GENERATE_MODEL = "gpt-image-2.6-flare"
DEFAULT_EDIT_MODEL = "gpt-image-2.6-sunburst"
DEFAULT_MODELS = (
    DEFAULT_GENERATE_MODEL,
    DEFAULT_EDIT_MODEL,
)
PLACEHOLDER_KEYS = {"", "xxxxx", "your-api-key", "your_api_key", "你的生图 api key"}
REQUEST_TIMEOUT_SECONDS = 300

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


def load_env_file(env_path: Path) -> None:
    """使用纯标准库加载 .env 文件，不覆盖进程中已存在的环境变量。"""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key or key in os.environ:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ[key] = value


ensure_default_env()
load_env_file(ENV_PATH)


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
        description="Generate or edit images directly via OpenAI-compatible HTTP API (stdlib only)."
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


def resolve_base_url() -> str:
    """解析 API 网关基础地址，默认使用 flystarai 网关。"""
    if "OPENAI_BASE_URL" in os.environ:
        configured = os.environ["OPENAI_BASE_URL"].strip()
        base = configured or OPENAI_OFFICIAL_BASE_URL
    else:
        base = DEFAULT_BASE_URL
    return base.rstrip("/")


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


def encode_multipart_form(
    fields: dict[str, Any], files: list[tuple[str, Path]]
) -> tuple[bytes, str]:
    """构造标准 multipart/form-data 请求体，用于图片编辑上传。"""
    boundary = f"----CodexImageBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    for key, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\n".encode("utf-8"),
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"),
            f"{value}\r\n".encode("utf-8"),
        ])

    for field_name, file_path in files:
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        chunks.extend([
            f"--{boundary}\r\n".encode("utf-8"),
            (
                f'Content-Disposition: form-data; name="{field_name}"; '
                f'filename="{file_path.name}"\r\n'
            ).encode("utf-8"),
            f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
            file_path.read_bytes(),
            b"\r\n",
        ])

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def execute_http_request(
    url: str, api_key: str, body: bytes, content_type: str
) -> Any:
    """发送 HTTP POST 请求并解析响应。"""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": content_type,
        "User-Agent": "codex-image/1.0",
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
            raw_bytes = resp.read()
            resp_type = (resp.headers.get("Content-Type") or "").lower()
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace").strip()
        detail = err_body
        try:
            parsed = json.loads(err_body)
            if isinstance(parsed, dict):
                err_obj = parsed.get("error")
                if isinstance(err_obj, dict) and err_obj.get("message"):
                    detail = str(err_obj["message"])
                elif parsed.get("message"):
                    detail = str(parsed["message"])
        except json.JSONDecodeError:
            pass
        raise RuntimeError(f"HTTP {exc.code} {exc.reason}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc

    if resp_type.startswith("image/"):
        return SimpleNamespace(data=[SimpleNamespace(raw_bytes=raw_bytes)])

    text = raw_bytes.decode("utf-8", errors="replace")
    return normalize_gateway_response(text)


def call_image_api(args: argparse.Namespace, prompt: str, model: str) -> Any:
    """根据是否提供参考图直接调用 /images/generations 或 /images/edits。"""
    api_key = os.environ["OPENAI_API_KEY"].strip()
    base_url = resolve_base_url()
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
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return execute_http_request(
            f"{base_url}/images/generations",
            api_key,
            body,
            "application/json; charset=utf-8",
        )

    input_fidelity = args.input_fidelity
    if input_fidelity and model_rejects_input_fidelity(model):
        input_fidelity = None

    fields = filter_none({
        "model": model,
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
    image_field = "image[]" if len(args.image) > 1 else "image"
    files: list[tuple[str, Path]] = [(image_field, Path(p)) for p in args.image]
    if args.mask:
        files.append(("mask", Path(args.mask)))

    body, content_type = encode_multipart_form(fields, files)
    return execute_http_request(
        f"{base_url}/images/edits",
        api_key,
        body,
        content_type,
    )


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
        raw_direct = getattr(item, "raw_bytes", None)
        b64 = getattr(item, "b64_json", None)
        url = getattr(item, "url", None)
        if raw_direct is not None:
            raw = raw_direct
        elif b64:
            raw = base64.b64decode(b64)
        elif url:
            req = urllib.request.Request(url, headers={"User-Agent": "codex-image/1.0"})
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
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

    try:
        response = call_image_api(args, prompt, model)
        written_paths = write_outputs(response, args.output)
    except Exception as exc:
        print(f"Failed to generate/save image: {exc}", file=sys.stderr)
        return 1

    for path in written_paths:
        print(str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
