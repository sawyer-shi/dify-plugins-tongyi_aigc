# author: sawyer-shi

"""Shared helpers for HappyWan (all-in-one) video generation tools."""

import base64
import json
import logging
from collections.abc import Generator
from io import BytesIO
from typing import Any

import requests
from dify_plugin.entities.tool import ToolInvokeMessage
from PIL import Image

from tools._wan3 import (
    WAN3_REGION_HOSTS,
    explain_maas_connection_error,
    explain_maas_error,
    resolve_wan3_region,
    validate_wan3_region,
    validate_workspace_id_format,
)

logger = logging.getLogger(__name__)

HAPPYWAN_MODELS = {
    "happywan",
    "happywan-prime",
    "happywan-prime-us",
}

HAPPYWAN_DEFAULT_MODEL = "happywan-prime"

HAPPYWAN_RESOLUTIONS = {"480P", "720P", "1080P"}
HAPPYWAN_RATIOS = {"adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"}
HAPPYWAN_OUTPUT_FORMATS = {"mp4", "mov"}
HAPPYWAN_TASK_TYPES = {"auto", "reference", "edit", "extend"}

HAPPYWAN_PROMPT_LIMIT = 25000
HAPPYWAN_MAX_DURATION = 45

HAPPYWAN_MEDIA_LIMITS = {
    "first_frame": 1,
    "last_frame": 1,
    "reference_image": 50,
    "reference_video": 10,
    "reference_audio": 10,
}

HAPPYWAN_MEDIA_LABELS = {
    "first_frame": "首帧图像最多1张",
    "last_frame": "尾帧图像最多1张",
    "reference_image": "参考图像最多50张",
    "reference_video": "参考视频最多10段",
    "reference_audio": "参考音频最多10段",
}


def is_happywan_model(model: Any) -> bool:
    return str(model or "").strip() in HAPPYWAN_MODELS


def build_happywan_api_url(
    credentials: dict[str, Any], task_id: str = ""
) -> tuple[str, str]:
    """HappyWan only works on the workspace-bound MaaS endpoint."""
    workspace_id = str(credentials.get("workspace_id") or "").strip()
    if not workspace_id:
        return "", (
            "❌ HappyWan 模型仅支持业务空间专属域名调用，"
            "请先在插件凭据中配置业务空间ID（workspace_id）"
        )
    format_error = validate_workspace_id_format(workspace_id)
    if format_error:
        return "", format_error
    region_error = validate_wan3_region(credentials)
    if region_error:
        return "", region_error
    host = WAN3_REGION_HOSTS[resolve_wan3_region(credentials)]
    if task_id:
        path = f"/api/v1/tasks/{task_id}"
    else:
        path = "/api/v1/services/aigc/video-generation/video-synthesis"
    return f"https://{workspace_id}.{host}{path}", ""


def normalize_happywan_resolution(resolution: Any) -> str:
    value = str(resolution or "").strip().upper()
    return value if value in HAPPYWAN_RESOLUTIONS else "1080P"


def normalize_happywan_ratio(ratio: Any) -> str:
    value = str(ratio or "").strip().lower()
    return value if value in HAPPYWAN_RATIOS else "adaptive"


def normalize_happywan_duration(duration: Any) -> int:
    """-1 = smart duration, otherwise an integer within [2, 45]."""
    if duration is None or str(duration).strip() == "":
        return -1
    try:
        value = int(str(duration).strip())
    except (TypeError, ValueError):
        return -1
    if value == -1:
        return -1
    return max(2, min(HAPPYWAN_MAX_DURATION, value))


def normalize_happywan_seed(seed: Any) -> int | None:
    if seed is None or str(seed).strip() == "":
        return None
    try:
        value = int(str(seed).strip())
    except (TypeError, ValueError):
        return None
    if value == -1 or 0 <= value <= 2147483647:
        return value
    return None


def build_happywan_parameters(
    tool_parameters: dict[str, Any],
    task_type: str = "auto",
    force_adaptive_ratio: bool = False,
    force_smart_duration: bool = False,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "reference_task_type": task_type if task_type in HAPPYWAN_TASK_TYPES else "auto"
    }

    params["resolution"] = normalize_happywan_resolution(
        tool_parameters.get("resolution")
    )
    params["ratio"] = (
        "adaptive" if force_adaptive_ratio else normalize_happywan_ratio(tool_parameters.get("ratio"))
    )
    params["duration"] = (
        -1 if force_smart_duration else normalize_happywan_duration(tool_parameters.get("duration"))
    )

    audio = tool_parameters.get("audio")
    params["audio"] = True if audio is None else bool(audio)

    watermark = tool_parameters.get("watermark")
    params["watermark"] = False if watermark is None else bool(watermark)

    seed = normalize_happywan_seed(tool_parameters.get("seed"))
    if seed is not None:
        params["seed"] = seed

    output_format = str(tool_parameters.get("output_format") or "mp4").strip().lower()
    params["output_format"] = (
        output_format if output_format in HAPPYWAN_OUTPUT_FORMATS else "mp4"
    )

    return_last_frame = tool_parameters.get("return_last_frame")
    params["return_last_frame"] = (
        False if return_last_frame is None else bool(return_last_frame)
    )

    return params


def validate_happywan_media(
    media: list[dict[str, str]], task_type: str = "auto"
) -> str:
    counts: dict[str, int] = {}
    for item in media:
        media_type = item.get("type", "")
        counts[media_type] = counts.get(media_type, 0) + 1

    for media_type, limit in HAPPYWAN_MEDIA_LIMITS.items():
        if counts.get(media_type, 0) > limit:
            return f"❌ {HAPPYWAN_MEDIA_LABELS[media_type]}"

    has_frame_types = counts.get("first_frame", 0) + counts.get("last_frame", 0) > 0
    has_reference_types = any(
        counts.get(media_type, 0) > 0
        for media_type in ("reference_image", "reference_video", "reference_audio")
    )
    if has_frame_types and has_reference_types:
        return (
            "❌ first_frame/last_frame 与 reference_image/reference_video/"
            "reference_audio 不能同时传入"
        )

    if task_type == "extend":
        if counts.get("reference_video", 0) == 0:
            return "❌ 视频延长任务必须提供至少1段参考视频（reference_video）"
        if has_frame_types or counts.get("reference_image", 0) or counts.get(
            "reference_audio", 0
        ):
            return "❌ 视频延长任务的素材类型必须为 reference_video，不支持图片或音频素材"

    return ""


def mask_happywan_media_for_debug(
    media: list[dict[str, str]]
) -> list[dict[str, str]]:
    masked: list[dict[str, str]] = []
    for item in media:
        url = item.get("url", "")
        if isinstance(url, str) and len(url) > 200:
            media_type = item.get("type", "media")
            item = dict(item)
            if media_type in {"first_frame", "last_frame", "reference_image"}:
                item["url"] = "data:image/...[Base64 Hidden]"
            elif media_type == "reference_audio":
                item["url"] = "data:audio/...[Base64 Hidden]"
            else:
                item["url"] = "https://.../[URL Hidden]"
        masked.append(item)
    return masked


def split_happywan_urls(value: Any) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    return [url.strip() for url in text.split(";") if url.strip()]


def process_happywan_image(image_data: Any) -> str:
    """Pass through URLs, convert uploaded image files to base64 data URIs."""
    if not image_data:
        return ""

    if isinstance(image_data, str):
        normalized = image_data.strip()
        if normalized.startswith(("http://", "https://", "oss://", "data:")):
            return normalized

    image_bytes: bytes | None = None
    if hasattr(image_data, "blob"):
        image_bytes = image_data.blob
    elif hasattr(image_data, "read") and callable(getattr(image_data, "read")):
        image_bytes = image_data.read()
        if isinstance(image_bytes, str):
            image_bytes = image_bytes.encode("utf-8")
    elif isinstance(image_data, (bytes, bytearray)):
        image_bytes = bytes(image_data)
    elif isinstance(image_data, str):
        try:
            _, payload = image_data.split(",", 1)
            image_bytes = base64.b64decode(payload)
        except Exception:
            return ""

    if not image_bytes or len(image_bytes) == 0:
        return ""
    if len(image_bytes) > 30 * 1024 * 1024:
        logger.error("Image size exceeds 30MB limit")
        return ""

    try:
        img = Image.open(BytesIO(image_bytes))
        if img.width < 240 or img.height < 240:
            return ""
        if img.width > 8000 or img.height > 8000:
            return ""
        ratio = img.width / img.height
        if ratio < 1 / 8 or ratio > 8:
            return ""

        if img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        ):
            background = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode != "RGBA":
                img = img.convert("RGBA")
            background.paste(img, mask=img.split()[3])
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")

        buffer = BytesIO()
        img.save(buffer, format="JPEG", quality=95)
        encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/jpeg;base64,{encoded}"
    except Exception as err:
        logger.error("Image processing failed: %s", str(err))
        return ""


def process_happywan_audio(audio_data: Any) -> str:
    """Pass through URLs, convert uploaded audio files to base64 data URIs."""
    if not audio_data:
        return ""

    if isinstance(audio_data, str):
        normalized = audio_data.strip()
        if normalized.startswith(("http://", "https://", "oss://", "data:")):
            return normalized

    audio_bytes: bytes | None = None
    if hasattr(audio_data, "blob"):
        audio_bytes = audio_data.blob
    elif hasattr(audio_data, "read") and callable(getattr(audio_data, "read")):
        audio_bytes = audio_data.read()
        if isinstance(audio_bytes, str):
            audio_bytes = audio_bytes.encode("utf-8")
    elif isinstance(audio_data, (bytes, bytearray)):
        audio_bytes = bytes(audio_data)
    elif isinstance(audio_data, str):
        try:
            _, payload = audio_data.split(",", 1)
            audio_bytes = base64.b64decode(payload)
        except Exception:
            return ""

    if not audio_bytes or len(audio_bytes) == 0:
        return ""
    if len(audio_bytes) > 15 * 1024 * 1024:
        logger.error("Audio size exceeds 15MB limit")
        return ""

    try:
        audio_format = "wav" if audio_bytes.startswith(b"RIFF") else "mp3"
        encoded = base64.b64encode(audio_bytes).decode("utf-8")
        return f"data:audio/{audio_format};base64,{encoded}"
    except Exception as err:
        logger.error("Audio processing failed: %s", str(err))
        return ""


class HappyWanMixin:
    """Reusable submit/response flow for HappyWan tool implementations."""

    def _happywan_submit(
        self,
        payload: dict[str, Any],
        api_key: str,
        model: str,
        timeout: int = 60,
    ) -> Generator[ToolInvokeMessage]:
        api_url, url_error = build_happywan_api_url(self.runtime.credentials)
        if url_error:
            yield self.create_text_message(url_error)
            return
        yield self.create_text_message(
            f"🌐 业务空间地域: {resolve_wan3_region(self.runtime.credentials)}"
        )

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",
        }

        debug_payload = json.loads(json.dumps(payload))
        if "media" in debug_payload.get("input", {}):
            debug_payload["input"]["media"] = mask_happywan_media_for_debug(
                debug_payload["input"]["media"]
            )
        logger.info(
            "HappyWan request payload: %s", json.dumps(debug_payload, ensure_ascii=False)
        )

        try:
            response = requests.post(
                api_url, headers=headers, json=payload, timeout=timeout
            )
        except requests.exceptions.Timeout:
            msg = "❌ 请求超时，请稍后重试"
            logger.error(msg)
            yield self.create_text_message(msg)
            return
        except requests.exceptions.RequestException as err:
            msg = f"❌ 请求失败: {str(err)}"
            logger.error(msg)
            yield self.create_text_message(msg)
            hint = explain_maas_connection_error(api_url)
            if hint:
                yield self.create_text_message(hint)
            return

        if response.status_code != 200:
            logger.error(
                "API status %s: %s", response.status_code, response.text[:300]
            )
            explanation = explain_maas_error(
                response.status_code, response.text, api_url
            )
            if explanation:
                yield self.create_text_message(explanation)
            else:
                yield self.create_text_message(f"❌ API 响应状态码: {response.status_code}")
            if response.text:
                yield self.create_text_message(f"🔧 响应内容: {response.text[:500]}")
            return

        try:
            result_data = response.json()
        except json.JSONDecodeError:
            yield self.create_text_message("❌ API 响应解析失败（非JSON）")
            return

        if "code" in result_data:
            error_code = result_data.get("code", "Unknown")
            error_message = result_data.get("message", "Unknown error")
            request_id = result_data.get("request_id", "unknown")
            yield self.create_text_message(f"❌ API错误 ({error_code}): {error_message}")
            yield self.create_text_message(f"Request ID: {request_id}")
            yield self.create_json_message(result_data)
            return

        yield self.create_text_message(
            self._happywan_format_success(result_data, model, payload)
        )
        yield self.create_json_message(result_data)

    @staticmethod
    def _happywan_format_success(
        result_data: dict[str, Any], model: str, payload: dict[str, Any]
    ) -> str:
        output = result_data.get("output", {})
        task_id = output.get("task_id", "unknown")
        task_status = output.get("task_status", "PENDING")
        request_id = result_data.get("request_id", "unknown")
        params = payload.get("parameters", {})
        input_params = payload.get("input", {})
        prompt = str(input_params.get("prompt", ""))

        prompt_preview = prompt[:100]
        if len(prompt) > 100:
            prompt_preview += "..."

        details = [
            "🎬 HappyWan视频生成任务已提交！",
            "",
            "📋 任务详情:",
            f"   • Request ID: {request_id}",
            f"   • Task ID: {task_id}",
            f"   • Status: {task_status}",
            f"   • Model: {model}",
            f"   • Task Type: {params.get('reference_task_type', 'auto')}",
            f"   • Resolution: {params.get('resolution', '1080P')}",
            f"   • Ratio: {params.get('ratio', 'adaptive')}",
            f"   • Duration: {params.get('duration', -1)}s",
            f"   • Audio: {params.get('audio', True)}",
            f"   • Output Format: {params.get('output_format', 'mp4')}",
            f"   • Watermark: {params.get('watermark', False)}",
        ]
        if prompt_preview:
            details.append(f"📝 Prompt Preview: {prompt_preview}")

        details.extend(
            [
                "",
                "💡 Next Steps:",
                "   • Use the Video Query tool to check progress",
                f"   • Task ID: {task_id}",
                "   • Status will update from 'PENDING' -> 'RUNNING' -> 'SUCCEEDED'/'FAILED'",
            ]
        )
        return "\n".join(details)
