# author: sawyer-shi

import logging
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools._happywan import (
    HAPPYWAN_DEFAULT_MODEL,
    HAPPYWAN_PROMPT_LIMIT,
    HAPPYWAN_TASK_TYPES,
    HappyWanMixin,
    build_happywan_parameters,
    process_happywan_audio,
    split_happywan_urls,
    validate_happywan_media,
)

logger = logging.getLogger(__name__)


class HappyWanReferenceVideoTool(HappyWanMixin, Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        """
        HappyWan all-in-one reference-to-video tool (images / videos / audios).
        """
        logger.info("Starting HappyWan reference-to-video task")

        try:
            api_key = self.runtime.credentials.get("api_key")
            if not api_key:
                msg = "❌ API密钥未配置"
                logger.error(msg)
                yield self.create_text_message(msg)
                return

            model = str(tool_parameters.get("model") or HAPPYWAN_DEFAULT_MODEL).strip()

            task_type = str(
                tool_parameters.get("reference_task_type") or "auto"
            ).strip().lower()
            if task_type not in HAPPYWAN_TASK_TYPES:
                task_type = "auto"
            if task_type in ("edit", "extend"):
                msg = "ℹ️ 视频编辑/延长请使用对应的专用工具，已自动回退为 auto。"
                yield self.create_text_message(msg)
                task_type = "auto"

            media: list[dict[str, str]] = []
            for media_type, param_name in (
                ("reference_image", "reference_image_urls"),
                ("reference_video", "reference_video_urls"),
                ("reference_audio", "reference_audio_urls"),
            ):
                for url in split_happywan_urls(tool_parameters.get(param_name)):
                    processed = (
                        process_happywan_audio(url)
                        if media_type == "reference_audio"
                        else url.strip()
                    )
                    if not processed:
                        yield self.create_text_message(f"❌ 无效的{param_name}: {url}")
                        return
                    media.append({"type": media_type, "url": processed})

            if not media:
                msg = (
                    "❌ 请提供参考素材URL（图片/视频/音频至少一项）："
                    "reference_image_urls / reference_video_urls / reference_audio_urls"
                )
                logger.warning(msg)
                yield self.create_text_message(msg)
                return

            validation_error = validate_happywan_media(media, task_type=task_type)
            if validation_error:
                yield self.create_text_message(validation_error)
                return

            prompt = str(tool_parameters.get("prompt") or "").strip()
            if prompt:
                prompt = prompt[:HAPPYWAN_PROMPT_LIMIT]

            payload: dict[str, Any] = {
                "model": model,
                "input": {"media": media},
                "parameters": build_happywan_parameters(
                    tool_parameters, task_type=task_type
                ),
            }
            if prompt:
                payload["input"]["prompt"] = prompt

            yield self.create_text_message("🚀 HappyWan参考生视频任务启动中...")
            yield self.create_text_message(f"🤖 使用模型: {model}")
            yield self.create_text_message(f"🧩 任务类型: {task_type}")
            yield self.create_text_message(f"📎 参考素材数量: {len(media)}")
            if prompt:
                yield self.create_text_message(
                    f"📝 提示词: {prompt[:100]}{'...' if len(prompt) > 100 else ''}"
                )
            yield self.create_text_message("⏳ 正在连接通义API...")

            yield from self._happywan_submit(payload, api_key, model)

        except Exception as err:
            error_msg = f"❌ 生成视频时出现未预期错误: {str(err)}"
            logger.exception(error_msg)
            yield self.create_text_message(error_msg)
