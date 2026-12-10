# author: sawyer-shi

"""Shared helpers for Wan3.0 (wan3.0-video / wan3.0-video-prime) video generation tools."""

import json
import re
from typing import Any

WAN3_MODEL_PREFIX = "wan3.0"

WAN3_REGION_HOSTS = {
    "cn-beijing": "cn-beijing.maas.aliyuncs.com",
    "cn-hongkong": "cn-hongkong.maas.aliyuncs.com",
    "ap-southeast-1": "ap-southeast-1.maas.aliyuncs.com",
    "ap-northeast-1": "ap-northeast-1.maas.aliyuncs.com",
    "eu-central-1": "eu-central-1.maas.aliyuncs.com",
    "us-east-1": "us-east-1.maas.aliyuncs.com",
}

WAN3_DEFAULT_REGION = "cn-beijing"

WORKSPACE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

WAN3_PROMPT_LIMIT = 20000
WAN3_RESOLUTIONS = {"480P", "720P", "1080P"}
WAN3_RATIOS = {"adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"}

WAN3_MEDIA_LIMITS = {
    "first_frame": 1,
    "last_frame": 1,
    "reference_image": 10,
    "reference_video": 5,
    "reference_audio": 5,
    "file": 1,
    "link": 1,
}

WAN3_REFERENCE_TYPES = {
    "reference_image",
    "reference_video",
    "reference_audio",
    "file",
    "link",
}


def is_wan3_model(model: Any) -> bool:
    return str(model or "").strip().startswith(WAN3_MODEL_PREFIX)


def resolve_wan3_region(credentials: dict[str, Any]) -> str:
    region = str(credentials.get("region") or "").strip()
    return region if region in WAN3_REGION_HOSTS else WAN3_DEFAULT_REGION


def validate_wan3_region(credentials: dict[str, Any]) -> str:
    """Reject unsupported non-empty region values instead of silently falling back."""
    region = str(credentials.get("region") or "").strip()
    if not region or region in WAN3_REGION_HOSTS:
        return ""
    return (
        f"❌ region 取值不正确: {region}。支持的地域: "
        "cn-beijing、cn-hongkong、ap-southeast-1、ap-northeast-1、"
        "eu-central-1、us-east-1；留空默认使用 cn-beijing"
    )


def validate_workspace_id_format(workspace_id: Any) -> str:
    """Return an error message when the workspace ID looks malformed (blank is valid)."""
    value = str(workspace_id or "").strip()
    if not value:
        return ""
    if "://" in value or value.lower().startswith(("http://", "https://")):
        return (
            "❌ workspace_id 格式不正确：检测到URL。请填写纯业务空间ID"
            "（仅字母、数字、下划线或连字符），可在百炼控制台-业务空间列表页查看"
        )
    if not WORKSPACE_ID_PATTERN.match(value):
        return (
            "❌ workspace_id 格式不正确：包含非法字符。请填写纯业务空间ID"
            "（仅字母、数字、下划线或连字符），可在百炼控制台-业务空间列表页查看"
        )
    return ""


def explain_maas_error(status_code: int, response_text: str, api_url: str = "") -> str:
    """Translate workspace-bound MaaS endpoint errors into actionable guidance.

    Returns an empty string when the call was not made against a
    *.maas.aliyuncs.com host, so regular DashScope errors keep their
    generic handling.
    """
    if api_url and ".maas.aliyuncs.com" not in api_url:
        return ""

    code = ""
    message = ""
    text = str(response_text or "")
    if text:
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                code = str(data.get("code") or "")
                message = str(data.get("message") or "")
        except (json.JSONDecodeError, ValueError):
            pass

    if status_code == 403 or code in ("Endpoint.AccessDenied", "AccessDenied", "Forbidden"):
        return (
            "❌ 访问被拒绝(403 Endpoint.AccessDenied)：通常是 API Key 与业务空间ID(workspace_id) 不匹配，或地域不对。请依次检查：\n"
            "   1. workspace_id 与 API Key 是否属于同一个阿里云账号\n"
            "   2. 使用主账号 API Key 时，workspace_id 应填写默认业务空间ID\n"
            "   3. 凭据中的 region 是否与业务空间所在地域一致"
            "（可选：cn-beijing、cn-hongkong、ap-southeast-1、ap-northeast-1、eu-central-1、us-east-1）\n"
            "   4. API Key 是否已开通对应模型的调用权限"
        )
    if status_code == 401 or code in ("InvalidApiKey", "Unauthorized"):
        return "❌ API Key 无效或已过期，请检查凭据中的 api_key"
    if status_code == 404 or code in ("NotFound", "Endpoint.NotFound"):
        return (
            "❌ 端点或任务不存在(404)：请检查 workspace_id 是否正确，"
            "以及任务是否属于该业务空间"
        )
    if code:
        return f"❌ 阿里云API错误 ({code}): {message}"
    return ""


def explain_maas_connection_error(api_url: str) -> str:
    """Hint at workspace_id / region problems when the MaaS host is unreachable."""
    if ".maas.aliyuncs.com" not in str(api_url or ""):
        return ""
    return (
        "❌ 无法连接业务空间专属域名，请检查 workspace_id 是否正确、"
        "网络是否能访问该地域（端点形如 https://{workspace_id}.{region}.maas.aliyuncs.com）"
    )


def build_wan3_api_url(
    credentials: dict[str, Any], task_id: str = ""
) -> tuple[str, str]:
    workspace_id = str(credentials.get("workspace_id") or "").strip()
    if not workspace_id:
        return "", (
            "❌ 使用 wan3.0 模型需要先在插件凭据中配置业务空间ID（workspace_id）"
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


def normalize_wan3_resolution(resolution: Any) -> str:
    value = str(resolution or "").strip().upper()
    return value if value in WAN3_RESOLUTIONS else "1080P"


def normalize_wan3_ratio(ratio: Any) -> str:
    value = str(ratio or "").strip().lower()
    return value if value in WAN3_RATIOS else "adaptive"


def normalize_wan3_duration(duration: Any, default: int = 5) -> int:
    if duration is None or str(duration).strip() == "":
        return default
    try:
        value = int(str(duration).strip())
    except (TypeError, ValueError):
        return default
    if value == -1:
        return -1
    return max(2, min(30, value))


def normalize_wan3_seed(seed: Any) -> int | None:
    if seed is None or str(seed).strip() == "":
        return None
    try:
        value = int(str(seed).strip())
    except (TypeError, ValueError):
        return None
    if value == -1 or 0 <= value <= 2147483647:
        return value
    return None


def build_wan3_parameters(
    tool_parameters: dict[str, Any], force_prompt_extend: bool = False
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "resolution": normalize_wan3_resolution(tool_parameters.get("resolution")),
        "ratio": normalize_wan3_ratio(tool_parameters.get("ratio")),
        "duration": normalize_wan3_duration(tool_parameters.get("duration")),
    }

    audio = tool_parameters.get("audio")
    if audio is not None:
        params["audio"] = bool(audio)

    seed = normalize_wan3_seed(tool_parameters.get("seed"))
    if seed is not None:
        params["seed"] = seed

    prompt_extend = tool_parameters.get("prompt_extend")
    params["prompt_extend"] = True if prompt_extend is None else bool(prompt_extend)
    if force_prompt_extend:
        params["prompt_extend"] = True

    watermark = tool_parameters.get("watermark")
    params["watermark"] = False if watermark is None else bool(watermark)

    return params


def infer_wan3_media_type(media_url: str) -> str:
    lower = str(media_url or "").lower()
    if lower.startswith("data:video/"):
        return "reference_video"
    if lower.startswith("data:image/"):
        return "reference_image"
    if lower.startswith("data:audio/"):
        return "reference_audio"
    path = lower.split("?")[0]
    if path.endswith((".mp4", ".mov", ".m4v", ".webm")):
        return "reference_video"
    if path.endswith((".mp3", ".wav")):
        return "reference_audio"
    return "reference_image"


def validate_wan3_media(media: list[dict[str, str]]) -> str:
    counts: dict[str, int] = {}
    for item in media:
        media_type = item.get("type", "")
        counts[media_type] = counts.get(media_type, 0) + 1

    for media_type, limit in WAN3_MEDIA_LIMITS.items():
        if counts.get(media_type, 0) > limit:
            label = {
                "first_frame": "首帧图像最多1张",
                "last_frame": "尾帧图像最多1张",
                "reference_image": "参考图像最多10张",
                "reference_video": "参考视频最多5段",
                "reference_audio": "参考音频最多5段",
                "file": "文件最多1个",
                "link": "网页链接最多1个",
            }[media_type]
            return f"❌ {label}"

    has_frame_types = counts.get("first_frame", 0) + counts.get("last_frame", 0) > 0
    has_reference_types = any(
        counts.get(media_type, 0) > 0 for media_type in WAN3_REFERENCE_TYPES
    )
    if has_frame_types and has_reference_types:
        return (
            "❌ wan3.0 的 first_frame/last_frame 与 reference_image/reference_video/"
            "reference_audio/file/link 不能同时传入"
        )
    if counts.get("file", 0) > 0 and counts.get("link", 0) > 0:
        return "❌ file 与 link 不能同时传入"
    return ""


def mask_wan3_media_for_debug(media: list[dict[str, str]]) -> list[dict[str, str]]:
    masked: list[dict[str, str]] = []
    for item in media:
        url = item.get("url", "")
        if isinstance(url, str) and len(url) > 200:
            media_type = item.get("type", "media")
            item = dict(item)
            if media_type in {"first_frame", "last_frame", "reference_image", "file"}:
                item["url"] = "data:media/...[Base64 Hidden]"
            elif media_type == "reference_audio":
                item["url"] = "data:audio/...[Base64 Hidden]"
            else:
                item["url"] = "https://.../[URL Hidden]"
        masked.append(item)
    return masked
